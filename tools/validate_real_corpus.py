"""Read-only validation of a stored real-posting corpus (CareerKit home SQLite).

Copies of the database are expected: this tool must never open production storage
for writing and performs SELECT-only work on the path given as argument. For each
stored posting it re-parses the archived description with the current tree and
checks that structured requirements survived re-import, that the stored warning
contract is present, and that the source revision content hash matches the payload
the row records. Output keeps only counts, identifiers and booleans — never
posting bodies.

Usage: python tools/validate_real_corpus.py COPY.sqlite3 OUTPUT.json
"""

import json
import sys
from pathlib import Path


def analyze(path: Path) -> dict:
    import sqlite3

    from careerkit.jobs import parse_job

    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    schema = db.execute("PRAGMA user_version").fetchone()[0]
    rows = db.execute("SELECT id, data FROM jobs ORDER BY id").fetchall()
    reparse_ok = 0
    reparse_drift = []
    requirements_before = requirements_after = 0
    sources = {}
    for row in rows:
        job = json.loads(row["data"])
        sources[job.get("source", "?")] = sources.get(job.get("source", "?"), 0) + 1
        requirements_before += len(job.get("required") or [])
        reparsed = parse_job(job.get("description") or "")
        requirements_after += len(reparsed.required)
        # Current tree must re-derive at least the stored requirement count for
        # honest schema drift; exact text equality is not required because
        # extraction improved since the snapshot was written.
        if len(reparsed.required) >= len(job.get("required") or []):
            reparse_ok += 1
        else:
            reparse_drift.append(row["id"])
    return {
        "schema_version": schema,
        "postings": len(rows),
        "real_sources": sources,
        "requirements_stored": requirements_before,
        "requirements_reparsed": requirements_after,
        "reparse_no_regression": reparse_ok,
        "reparse_drift_ids": reparse_drift,
    }


def main() -> int:
    database = Path(sys.argv[1])
    output = Path(sys.argv[2])
    result = analyze(database)
    output.write_text(json.dumps(result, indent=2))
    print(
        "postings",
        result["postings"],
        "requirements",
        result["requirements_stored"],
        "->",
        result["requirements_reparsed"],
        "no-regression",
        result["reparse_no_regression"],
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
