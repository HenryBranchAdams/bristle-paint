"""A human or local agent can send public serve JSONL interactively on stdin."""
import os
import sys

os.execv(sys.executable, [sys.executable, "paint.py", "serve", "painting.sqlite", "--context"])
