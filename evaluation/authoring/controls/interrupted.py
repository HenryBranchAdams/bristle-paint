"""Synthetic interruption after a real native inspection and before the intended edit."""
import subprocess
import sys

subprocess.run([sys.executable, "paint.py", "serve", "painting.sqlite", "--context"],
               input=b'{"op":"observe","view_divisor":4}\n', check=True)
raise SystemExit(3)
