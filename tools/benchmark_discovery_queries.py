"""Compare live catalogue query strategies at equal request budgets; retain public snapshots."""

import argparse
import json
from pathlib import Path

from careerkit.batches import _listing_restriction
from careerkit.discovery import senior_title, signals
from careerkit.eligibility import india_route
from careerkit.jobs import FreehireProvider, canonical_url
from careerkit.models import Job
from careerkit.storage import validate_storage_root, write_private

QUERIES = {
    "titles": ["AI Engineer", "Forward Deployed Engineer"],
    "projects": ["LLM gateway", "inference API"],
}


def compare(data):
    sets = {}
    stats = {}
    for label, queries in data.items():
        raw = [Job.model_validate(row) for rows in queries.values() for row in rows]
        allowed = {
            canonical_url(j.source_url): j
            for j in raw
            if not _listing_restriction(j.source, j.source_url)
        }
        sets[label] = set(allowed)
        stats[label] = {
            "returned": len(raw),
            "distinct_permitted": len(allowed),
            "junior_title_compatible_signal": sum(
                not senior_title(j.title) and any(signals(j).values()) for j in allowed.values()
            ),
            "explicit_access": sum(
                india_route(j)["status"] == "eligible" for j in allowed.values()
            ),
        }
    return {
        "methods": stats,
        "unique_combined": len(set.union(*sets.values())),
        "overlap": len(set.intersection(*sets.values())),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("snapshot", type=Path)
    p.add_argument("--collect", action="store_true")
    a = p.parse_args()
    if a.collect:
        validate_storage_root(a.snapshot.absolute().parent)
        if a.snapshot.exists():
            p.error("Use a new snapshot path")
        client = FreehireProvider()
        payload = {
            label: {q: [j.model_dump() for j in client.search(q, limit=20)] for q in queries}
            for label, queries in QUERIES.items()
        }
        write_private(a.snapshot.absolute(), json.dumps(payload), replace=False)
    print(json.dumps(compare(json.loads(a.snapshot.read_text())), indent=2))
