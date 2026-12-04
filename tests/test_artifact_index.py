import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CHECK = Path(__file__).resolve().parents[1] / "scripts" / "check_artifacts.py"


class ArtifactIndexTest(unittest.TestCase):
    def test_generated_files_in_staged_content(self):
        with tempfile.TemporaryDirectory() as scratch:
            repo = Path(scratch)
            subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
            viewer = repo / "viewer"
            viewer.mkdir()
            elf = b"\x7fELF"
            # A large input also exercises closing the Git pipe after the header.
            large_core = elf + bytes([2, 1]) + bytes(10) + b"\x04\x00" + bytes(200_000)
            (viewer / "core.16").write_bytes(large_core)
            (repo / "core").write_bytes(elf + bytes([1, 2]) + bytes(10) + b"\x00\x04")
            (repo / "core.8").write_bytes(elf + bytes([2, 1]) + bytes(10) + b"\x03\x00")
            (viewer / "core").write_text("ordinary source\n")
            os.symlink("core", repo / "core.9")
            (repo / "painting.sqlite").touch()
            subprocess.run(["git", "add", "."], cwd=repo, check=True)
            (viewer / "core.16").write_text("clean working copy\n")
            (viewer / "core").write_bytes(large_core)

            def check():
                return subprocess.run([sys.executable, CHECK], cwd=repo, capture_output=True, text=True)

            result = check()
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertCountEqual(result.stdout.splitlines(), [
                "Remove process core dump from the Git index: core",
                "Remove process core dump from the Git index: viewer/core.16",
                "Keep generated painting output under ignored work/: painting.sqlite",
            ])
            subprocess.run(["git", "rm", "-qf", "--cached", "core", "viewer/core.16", "painting.sqlite"],
                           cwd=repo, check=True)
            result = check()
            self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
