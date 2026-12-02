"""Choose bounded worker counts for local archive compression."""
from contextlib import suppress
import os


def compression_workers():
    count = getattr(os, "process_cpu_count", os.cpu_count)() or 1
    if hasattr(os, "sched_getaffinity"):
        with suppress(OSError):
            count = min(count, len(os.sched_getaffinity(0)))
    return min(3, count)
