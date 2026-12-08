"""Inspect a legacy private draft on screen for review."""

import argparse
import json
from pathlib import Path

from careerkit.storage import validate_storage_root


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--slug", required=True, help="File stem of an existing answer sheet")
    parser.add_argument("--packages", required=True, type=Path, help="Private legacy kit directory")
    args = parser.parse_args()
    if not args.slug or Path(args.slug).name != args.slug or "\\" in args.slug:
        parser.error("Use a single kit slug")
    try:
        path = validate_storage_root(args.packages) / f"{args.slug}-answer-sheet.json"
        if path.is_symlink() or not path.is_file():
            raise ValueError("Unknown kit or unsupported file")
        sheet = json.loads(path.read_text(encoding="utf-8"))
        print(
            json.dumps(
                {key: sheet[key] for key in ("company", "role", "resume", "cover_letter")},
                ensure_ascii=True,
                indent=2,
            )
        )
    except (KeyError, OSError, ValueError, TypeError) as exc:
        parser.exit(2, f"Cannot read legacy kit: {exc}\n")
    print(
        "Legacy draft for comparison. Use $career-apply in the current store for review and export."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
