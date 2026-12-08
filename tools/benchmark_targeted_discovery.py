"""Replay fit screening on a public catalogue snapshot. Profile reads stay local."""

import argparse
import json
import sqlite3
from collections import Counter
from pathlib import Path

from careerkit.batches import _listing_restriction, screening_reason
from careerkit.eligibility import india_route
from careerkit.jobs import FreehireProvider, parse_job, posting_key
from careerkit.matching import evaluate
from careerkit.models import Job, Profile
from careerkit.storage import validate_storage_root, write_private


def metrics(rows, profile, reparse):
    seen = set()
    reasons = Counter()
    routes = Counter()
    passed = Counter()
    for job in rows:
        if _listing_restriction(job.source, job.source_url):
            reasons["Excluded source"] += 1
            continue
        key = posting_key(job.source_url, job.company, job.title)
        if key in seen:
            reasons["Duplicate"] += 1
            continue
        seen.add(key)
        if reparse and not job.required:
            parsed = parse_job(job.description, title=job.title, company=job.company)
            job = job.model_copy(
                update={"required": parsed.required, "preferred": job.preferred or parsed.preferred}
            )
        status = india_route(job)["status"]
        routes[status] += 1
        reason = screening_reason(job, evaluate(profile, job), 0.6)
        reasons[reason or "Passed professional screen"] += 1
        if not reason:
            passed[status] += 1
    return {
        "rows": len(rows),
        "reasons": reasons,
        "routes": routes,
        "routes_among_fit_passes": passed,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    collect = sub.add_parser("collect")
    collect.add_argument("new_snapshot", type=Path)
    replay = sub.add_parser("replay")
    replay.add_argument("snapshot", type=Path)
    replay.add_argument("profile_database", type=Path)
    args = parser.parse_args()
    if args.mode == "collect":
        validate_storage_root(args.new_snapshot.absolute().parent)
        client = FreehireProvider()
        jobs = []
        for term in ("AI Engineer", "Forward Deployed Engineer"):
            for offset in (0, 10):
                page = client.search(term, limit=10, offset=offset)
                jobs.extend(job.model_dump() for job in page)
                if client.raw_page_size < 10:
                    break
        write_private(args.new_snapshot.absolute(), json.dumps(jobs), replace=False)
        print(f"Collected {len(jobs)} public rows.")
        return
    with sqlite3.connect(args.profile_database.resolve().as_uri() + "?mode=ro", uri=True) as db:
        record = db.execute("SELECT data FROM profiles ORDER BY revision DESC LIMIT 1").fetchone()
    if record is None:
        parser.error("Choose an existing database containing a reviewed profile")
    profile = Profile.model_validate_json(record[0])
    rows = [Job.model_validate(row) for row in json.loads(args.snapshot.read_text())]
    print(
        json.dumps(
            {"saved": metrics(rows, profile, False), "reparsed": metrics(rows, profile, True)},
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
