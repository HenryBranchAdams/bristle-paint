"""Reject generated painting outputs and process core dumps in the Git index."""
import os
import re
import signal
import subprocess

GENERATED_SUFFIXES = (".sqlite", ".sqlite-wal", ".sqlite-shm", ".sqlite.checkpoint",
                      ".db.checkpoint", ".brsl")


def is_core_dump(object_id):
    with subprocess.Popen(["git", "cat-file", "blob", object_id], stdout=subprocess.PIPE) as blob:
        assert blob.stdout is not None
        header = blob.stdout.read(18)
        blob.stdout.close()
        if blob.wait() not in (0, -signal.SIGPIPE):
            raise RuntimeError(f"Could not inspect Git blob {object_id!r}")
    if len(header) < 18 or header[:4] != b"\x7fELF" or header[4] not in (1, 2):
        return False
    return (header[5], header[16:18]) in ((1, b"\x04\x00"), (2, b"\x00\x04"))


def main():
    tracked = subprocess.check_output(["git", "ls-files", "--stage", "-z"])
    failed = False
    for entry in tracked.split(b"\0"):
        if not entry:
            continue
        metadata, raw_path = entry.split(b"\t", 1)
        mode, object_id, _stage = metadata.split()
        path = os.fsdecode(raw_path)
        if path.startswith("work/") or path.endswith(GENERATED_SUFFIXES):
            print(f"Keep generated painting output under ignored work/: {path}")
            failed = True
        elif (mode in (b"100644", b"100755")
              and re.fullmatch(r"core(?:\.[0-9]+)?", os.path.basename(path))
              and is_core_dump(object_id)):
            print(f"Remove process core dump from the Git index: {path}")
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
