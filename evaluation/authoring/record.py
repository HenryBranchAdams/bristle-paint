"""Artist-side entry point. Preserve each public command and every protocol exchange."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid


def main():
    argv = sys.argv[1:]
    started = time.time_ns()
    directory = Path(os.environ["BRISTLE_LOG"]) / f"{started}-{uuid.uuid4().hex}"
    directory.mkdir()
    (directory / "argv.json").write_text(json.dumps(argv))
    command = [sys.executable, os.environ["BRISTLE_CLI"], *argv]
    with (directory / "stderr").open("wb") as err, (directory / "stdout").open("wb") as out:
        if argv[:1] == ["serve"]:
            with (directory / "stdin").open("wb") as history, (directory / "timing.jsonl").open("w") as timing, subprocess.Popen(
                command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err
            ) as proc:
                def response(start):
                    line = proc.stdout.readline()
                    print(json.dumps(dict(start_ns=start, end_ns=time.time_ns(), bytes_out=len(line))),
                          file=timing, flush=True)
                    out.write(line)
                    out.flush()
                    sys.stdout.buffer.write(line)
                    sys.stdout.buffer.flush()
                    return line

                if response(started):
                    for line in sys.stdin.buffer:
                        start = time.time_ns()
                        history.write(line)
                        history.flush()
                        proc.stdin.write(line)
                        proc.stdin.flush()
                        answer = response(start)
                        if not answer or json.loads(answer).get("closed"):
                            break
                proc.stdin.close()
                code = proc.wait()
        else:
            code = subprocess.run(command, stdout=out, stderr=err).returncode
            out.flush()
            sys.stdout.buffer.write((directory / "stdout").read_bytes())
    sys.stderr.buffer.write((directory / "stderr").read_bytes())
    (directory / "exit.json").write_text(json.dumps(code))
    return code


if __name__ == "__main__":
    sys.exit(main())
