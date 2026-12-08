"""Compatibility wrapper for career batch search and career batch resume."""

import sys

from careerkit.batches import batch_cli

if __name__ == "__main__":
    args = sys.argv[1:]
    if "--resume" in args:
        args.remove("--resume")
        batch_cli(args=["resume", *args])
    else:
        batch_cli(args=["search", *args])
