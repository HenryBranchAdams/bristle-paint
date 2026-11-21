"""Read individual members of the authors' 14 GB public ZIP with verified HTTP ranges."""
import argparse
import io
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tempfile
import zipfile

URL = "https://drive.usercontent.google.com/download?id=1lI4fgjCb7I2_HKqY6jzuolb4jTbVmwsE&export=download&confirm=t"
ARCHIVE_SIZE = 14015139022
DEST = Path(__file__).resolve().parents[3]/"work/paint-physics/delft-cards"


class RangeReader(io.BufferedIOBase):
    def __init__(self):
        self.position = 0
        self.block_start = -1
        self.block = b""

    def tell(self):
        return self.position

    def seekable(self):
        return True

    def seek(self, offset, whence=os.SEEK_SET):
        start = {os.SEEK_SET:0, os.SEEK_CUR:self.position, os.SEEK_END:ARCHIVE_SIZE}[whence]
        if start + offset < 0:
            raise OSError("negative offset in research archive")
        self.position = start + offset
        return self.position

    def read(self, size=-1):
        if self.position >= ARCHIVE_SIZE:
            return b""
        position = self.position
        size = min(size if size >= 0 else ARCHIVE_SIZE-position, ARCHIVE_SIZE-position)
        if not size:
            return b""
        if not (self.block_start <= position and position+size <= self.block_start+len(self.block)):
            length = min(ARCHIVE_SIZE-position, max(size, 4*1024*1024))
            end = position+length-1
            with tempfile.TemporaryDirectory() as tmp:
                headers = Path(tmp)/"response"
                command=["curl","--fail","--silent","--show-error","--location","--retry","2",
                    "--retry-all-errors","--max-time","150","--max-filesize",str(length),
                    "--range",f"{position}-{end}","-D",str(headers)]
                target=URL+f"&range_start={position}&range_end={end}"
                for attempt in range(3):
                    result=subprocess.run(command+[target+(f"&retry={attempt}" if attempt else "")],
                                          capture_output=True)
                    if result.returncode==0:
                        break
                if result.returncode:
                    raise OSError(result.stderr.decode(errors="replace")[-300:])
                ranges = re.findall(r"(?im)^content-range:\s*bytes (\d+)-(\d+)/(\d+)\s*$",headers.read_text())
            if not ranges or tuple(map(int,ranges[-1]))!=(position,end,ARCHIVE_SIZE) or len(result.stdout)!=length:
                raise OSError("archive server did not return the requested byte range")
            self.block_start, self.block = position, result.stdout
        relative = position-self.block_start
        self.position += size
        return self.block[relative:relative+size]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("members",nargs="*")
    args=parser.parse_args()
    with zipfile.ZipFile(RangeReader()) as archive:
        if not args.members:
            for item in archive.infolist():
                if item.filename.startswith("paintout_measurements/") and not item.is_dir():
                    print(item.filename,item.compress_size,item.file_size,format(item.CRC,"08x"))
            return
        for member in args.members:
            path=PurePosixPath(member)
            if path.parts[:1]!=("paintout_measurements",) or ".." in path.parts:
                raise ValueError("select a member of paintout_measurements")
            dest=DEST/path
            dest.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=dest.parent,delete=False) as out:
                temporary=Path(out.name)
                try:
                    with archive.open(member) as data:
                        shutil.copyfileobj(data,out,4*1024*1024)
                    out.close()
                    os.replace(temporary,dest)
                finally:
                    temporary.unlink(missing_ok=True)
            print(member,dest.stat().st_size,flush=True)


if __name__=="__main__":
    main()
