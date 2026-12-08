"""Count serialized benchmark payloads locally with optional tiktoken; no model call."""

import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("payloads", type=Path)
    args = parser.parse_args()
    try:
        import tiktoken
    except ImportError:
        parser.exit(2, "Install tiktoken in a benchmark environment.\n")
    tokenizer = tiktoken.get_encoding("o200k_base")
    pairs = json.loads(args.payloads.read_text(encoding="utf-8"))
    full = sum(len(tokenizer.encode_ordinary(left)) for left, _ in pairs)
    compact = sum(len(tokenizer.encode_ordinary(right)) for _, right in pairs)
    print(
        json.dumps(
            {
                "encoding": tokenizer.name,
                "postings": len(pairs),
                "full_tokens": full,
                "compact_tokens": compact,
                "reduction_percent": round(100 * (1 - compact / full), 2) if full else None,
            }
        )
    )


if __name__ == "__main__":
    main()
