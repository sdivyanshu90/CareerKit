"""Collect current Greenhouse posting snapshots for the offline benchmark harness.

Only public board names and requisition IDs go over the network. A fresh output
directory holds the normalized postings, retrieval times and failed reads. A
missing target count is a failed collection even when some posts were saved.
"""

import argparse
import json
import re
from pathlib import Path

from careerkit.jobs import BOARD_RATE_GATE, import_url
from careerkit.models import now
from careerkit.security import FetchError, safe_fetch
from careerkit.storage import validate_storage_root, write_private

ROLE = re.compile(
    r"\b(?:software(?: development| test)?|back[ -]?end|full[ -]?stack|forward[ -]deployed|"
    r"machine learning|AI|application|python) (?:engineer|developer)\b|"
    r"\bengineer\b.{0,40}\b(?:back[ -]?end|full[ -]?stack|AI)\b|\b(?:SDE|FDE)\b",
    re.I,
)
EARLY = re.compile(r"\b(junior|associate|graduate|fresher|early career|[i1])\b", re.I)
SENIOR = re.compile(r"\b(senior|sr|principal|staff|lead|manager|director|iii|iv)\b", re.I)


def collect(boards: list[str], places: list[str], count: int, destination: Path) -> dict:
    if count <= 0 or not places or not boards:
        raise ValueError("Provide boards, locations and a positive target count")
    if any(not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", board) for board in boards):
        raise ValueError("Invalid Greenhouse board token")
    root = validate_storage_root(destination)
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    report = {
        "started": now(),
        "boards": list(dict.fromkeys(boards)),
        "locations": places,
        "target": count,
        "normalization": "current-provider",
        "jobs": [],
        "errors": [],
        "complete": False,
    }

    def checkpoint():
        write_private(root / "manifest.json", json.dumps(report, indent=2))

    checkpoint()
    pool = []
    for board in report["boards"]:
        try:
            BOARD_RATE_GATE.wait()
            index = json.loads(
                safe_fetch(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs").text
            )
            candidates = []
            for item in index["jobs"]:
                title = str(item["title"])
                location = str((item.get("location") or {}).get("name") or "")
                if not ROLE.search(title) or not any(
                    place.casefold() in location.casefold() for place in places
                ):
                    continue
                if not str(item["id"]).isdigit():
                    continue
                level = 2 if SENIOR.search(title) else 0 if EARLY.search(title) else 1
                candidates.append((level, title, str(item["id"])))
            for sequence, (level, title, job_id) in enumerate(sorted(set(candidates))):
                pool.append((level, sequence, board, title, job_id))
        except (FetchError, ValueError, KeyError, TypeError) as exc:
            report["errors"].append({"board": board, "stage": "index", "reason": str(exc)})
            checkpoint()

    seen_urls = set()
    for _, _, board, _, job_id in sorted(pool):
        url = f"https://job-boards.greenhouse.io/{board}/jobs/{job_id}"
        if url in seen_urls:
            continue
        seen_urls.add(url)
        try:
            BOARD_RATE_GATE.wait()
            job = import_url(url)
            if not job.description.strip():
                raise ValueError("Empty posting description")
            path = root / f"{board}-{job_id}.json"
            write_private(path, job.model_dump_json())
            report["jobs"].append(
                {"board": board, "url": url, "path": str(path), "retrieved_at": job.retrieved_at}
            )
        except (FetchError, ValueError) as exc:
            report["errors"].append({"url": url, "stage": "detail", "reason": str(exc)})
        checkpoint()
        if len(report["jobs"]) >= count:
            break
    report["finished"] = now()
    report["complete"] = len(report["jobs"]) == count
    checkpoint()
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board", action="append", required=True)
    parser.add_argument("--location", action="append", required=True)
    parser.add_argument("--count", type=int, default=25)
    parser.add_argument("destination", type=Path, help="New private directory outside Git")
    args = parser.parse_args()
    result = collect(args.board, args.location, args.count, args.destination)
    print(f"Collected {len(result['jobs'])}/{args.count} postings, {len(result['errors'])} errors")
    raise SystemExit(0 if result["complete"] else 1)
