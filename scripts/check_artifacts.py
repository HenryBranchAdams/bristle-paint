"""Reject known generated painting outputs in the Git index."""
import os
import subprocess

GENERATED_SUFFIXES = (".sqlite", ".sqlite-wal", ".sqlite-shm", ".sqlite.checkpoint",
                      ".db.checkpoint", ".brsl")


def main():
    tracked = subprocess.check_output(["git", "ls-files", "--cached", "-z"])
    outputs = [path for path in os.fsdecode(tracked).split("\0")
               if path.startswith("work/") or path.endswith(GENERATED_SUFFIXES)]
    if outputs:
        for path in outputs:
            print(f"Keep generated painting output under ignored work/: {path}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
