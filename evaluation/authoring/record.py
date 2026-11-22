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
    directory = Path(os.environ["BRISTLE_LOG"]) / f"{time.time_ns()}-{uuid.uuid4().hex}"
    directory.mkdir()
    (directory / "argv.json").write_text(json.dumps(argv))
    command = [sys.executable, os.environ["BRISTLE_CLI"], *argv]
    with (directory / "stderr").open("wb") as err, (directory / "stdout").open("wb") as out:
        if argv[:1] == ["serve"]:
            with (directory / "stdin").open("wb") as history, subprocess.Popen(
                command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err
            ) as proc:
                def response():
                    line = proc.stdout.readline()
                    out.write(line)
                    out.flush()
                    sys.stdout.buffer.write(line)
                    sys.stdout.buffer.flush()
                    return line

                if response():
                    for line in sys.stdin.buffer:
                        history.write(line)
                        history.flush()
                        proc.stdin.write(line)
                        proc.stdin.flush()
                        answer = response()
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
