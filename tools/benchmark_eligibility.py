"""Candidate-free public posting benchmark; collection and offline scoring are separate.

Labels must be frozen independently before scoring. Network collection is explicit.
Saved descriptions remain outside the source checkout. This is a routing benchmark,
not candidate matching, legal work-authorization verification, or a token-cost claim.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from careerkit.models import Job
from careerkit.storage import private_dir, validate_storage_root, write_private

DEFAULT_LABELS = Path(__file__).parent / "benchmarks" / "eligibility-labels.json"


def dump(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def collect(labels: dict, destination: Path, raw_directory: Path | None = None) -> None:
    from careerkit.jobs import _board, _greenhouse_job
    from careerkit.security import BOARD_RATE_GATE, safe_fetch

    destination = validate_storage_root(destination)
    if destination.exists():
        raise ValueError("Use a new snapshot directory")
    private_dir(destination)
    rows = []
    for board in sorted({r["board"] for r in labels["jobs"]}):
        board = _board(board)
        if raw_directory is None:
            BOARD_RATE_GATE.wait()
            raw_text = safe_fetch(
                f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"
            ).text
        else:
            raw_text = (raw_directory / f"raw-{board}.json").read_text()
        write_private(destination / f"raw-{board}.json", raw_text)
        jobs = [_greenhouse_job(row, board) for row in json.loads(raw_text)["jobs"]]
        by_id = {j.source_url.rstrip("/").split("/")[-1]: j for j in jobs if j.source_url}
        for label in [r for r in labels["jobs"] if r["board"] == board]:
            if label["source_id"] not in by_id:
                raise ValueError(
                    f"Posting {label['source_id']} no longer present; relabel a new corpus"
                )
            job = by_id[label["source_id"]]
            serialized = dump(job.model_dump())
            write_private(destination / label["path"], serialized)
            rows.append(
                {**label, "snapshot_sha256": hashlib.sha256(serialized.encode()).hexdigest()}
            )
    write_private(destination / "manifest.json", json.dumps({**labels, "jobs": rows}, indent=2))


def score(directory: Path) -> dict:
    from careerkit.eligibility import india_route

    labels = json.loads((directory / "manifest.json").read_text())
    results, full_bytes, compact_bytes, payloads = [], 0, 0, []
    for row in labels["jobs"]:
        path = directory / row["path"]
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != row["snapshot_sha256"]:
            raise ValueError(
                f"Changed snapshot for {row['source_id']}; review labels before scoring"
            )
        job = Job.model_validate_json(raw)
        route = india_route(job)
        compact = {
            "source_url": job.source_url,
            "title": job.title,
            "location": job.location,
            "eligibility": route,
        }
        payloads.append([dump(job.model_dump()), dump(compact)])
        full_bytes += len(dump(job.model_dump()).encode())
        compact_bytes += len(dump(compact).encode())
        results.append(
            {
                "url": job.source_url,
                "title": job.title,
                "expected": row["expected"],
                "actual": route["status"],
                "route": route,
                "rationale": row["rationale"],
            }
        )

    write_private(directory / "payloads.json", json.dumps(payloads))

    def metrics(predictions):
        tp = sum(
            p == "eligible" and r["expected"] == "eligible" for p, r in zip(predictions, results)
        )
        returned = sum(p == "eligible" for p in predictions)
        positives = sum(r["expected"] == "eligible" for r in results)
        return {
            "binary_shortlist_accuracy": sum(
                (p == "eligible") == (r["expected"] == "eligible")
                for p, r in zip(predictions, results)
            )
            / len(results),
            "true_eligible": tp,
            "missed_eligible": positives - tp,
            "eligible_precision": tp / returned if returned else None,
            "eligible_recall": tp / positives if positives else None,
            "false_eligible": sum(
                p == "eligible" and r["expected"] != "eligible"
                for p, r in zip(predictions, results)
            ),
            "exact_status_agreement": sum(p == r["expected"] for p, r in zip(predictions, results))
            / len(results),
            "unknown_count": predictions.count("unknown"),
            "eligible_count": returned,
            "ineligible_count": predictions.count("ineligible"),
        }

    return {
        "label_policy": labels["label_policy"],
        "postings": len(results),
        "baseline": {
            "definition": "Gate off: every fetched posting passes geographic screening as eligible; not the previous fit scorer",
            **metrics(["eligible"] * len(results)),
        },
        "gate": metrics([r["actual"] for r in results]),
        "output_size_proxy": {
            "full_posting_json_utf8_bytes": full_bytes,
            "compact_route_json_utf8_bytes": compact_bytes,
            "reduction_fraction": 1 - compact_bytes / full_bytes,
            "definition": "All postings included in both representations; JSON bytes, not measured model tokens or runtime savings",
        },
        "results": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    collection = commands.add_parser("collect")
    collection.add_argument("destination", type=Path)
    collection.add_argument("--labels", type=Path, default=DEFAULT_LABELS)
    replay = commands.add_parser("replay")
    replay.add_argument("snapshots", type=Path)
    replay.add_argument("destination", type=Path)
    scoring = commands.add_parser("score")
    scoring.add_argument("snapshots", type=Path)
    scoring.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "collect":
        collect(json.loads(args.labels.read_text()), args.destination)
    elif args.command == "replay":
        collect(
            json.loads((args.snapshots / "manifest.json").read_text()),
            args.destination,
            args.snapshots,
        )
    else:
        result = score(args.snapshots)
        write_private(args.output.absolute(), json.dumps(result, indent=2))
        print(json.dumps({k: v for k, v in result.items() if k != "results"}, indent=2))


if __name__ == "__main__":
    main()
