"""Search the public catalogue through CareerKit's normal provider and SQLite tracker."""

import sys

from careerkit.cli import app

if __name__ == "__main__":
    app(args=["jobs", "search", "--provider", "freehire", *sys.argv[1:]])
