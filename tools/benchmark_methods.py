"""Offline title/project discovery comparison against independently frozen public labels."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from careerkit.models import Job
from careerkit.storage import write_private


def benchmark(directory: Path) -> dict:
    from careerkit.discovery import senior_title, signals
    from careerkit.eligibility import india_route

    manifest = json.loads((directory / "manifest.json").read_text())
    rows = []
    for label in manifest["jobs"]:
        raw = (directory / label["path"]).read_bytes()
        if hashlib.sha256(raw).hexdigest() != label["snapshot_sha256"]:
            raise ValueError(f"Snapshot changed: {label['source_id']}; re-review labels")
        job = Job.model_validate_json(raw)
        channel = signals(job)
        title, project = bool(channel["title"]), bool(channel["project"])
        choices = {
            "title": title,
            "title_early_career": title and not senior_title(job.title),
            "project": project,
            "union": title or project,
            "intersection": title and project,
            "union_early_career": (title or project) and not senior_title(job.title),
        }
        route = india_route(job)
        rows.append(
            {
                **label,
                "signals": channel,
                "senior_title": senior_title(job.title),
                "geographic_route": route,
                "selected": choices,
            }
        )

    def metrics(items, method: str, geographic: bool = False, family_only: bool = False):
        truth = [r["family_relevant"] if family_only else r["target_relevant"] for r in items]
        if geographic:
            truth = [t and r["geography"] == "eligible" for t, r in zip(truth, items)]
        predictions = [
            r["selected"][method]
            and (not geographic or r["geographic_route"]["status"] == "eligible")
            for r in items
        ]
        tp = sum(t and p for t, p in zip(truth, predictions))
        fp = sum(not t and p for t, p in zip(truth, predictions))
        fn = sum(t and not p for t, p in zip(truth, predictions))
        precision = tp / (tp + fp) if tp + fp else None
        recall = tp / (tp + fn) if tp + fn else None
        f1 = 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None
        return {
            "corpus_rows": len(items),
            "labeled_positives": sum(truth),
            "selected": sum(predictions),
            "true_positives": tp,
            "false_positives": fp,
            "false_negatives": fn,
            "precision": precision,
            "recall": recall,
            "f1": f1,
        }

    methods = list(rows[0]["selected"])
    return {
        "implementation_sha256": {
            module: hashlib.sha256(
                Path(__import__(module, fromlist=["__file__"]).__file__).read_bytes()
            ).hexdigest()
            for module in ("careerkit.discovery", "careerkit.eligibility")
        },
        "policy": manifest["policy"],
        "postings": len(rows),
        "target_metrics": {m: metrics(rows, m) for m in methods},
        "family_only_metrics": {m: metrics(rows, m, family_only=True) for m in methods},
        "geographic_target_metrics": {m: metrics(rows, m, geographic=True) for m in methods},
        "source_yield": {
            b: {m: metrics([r for r in rows if r["board"] == b], m) for m in methods}
            for b in sorted({r["board"] for r in rows})
        },
        "rows": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshots", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = benchmark(args.snapshots)
    write_private(args.output.absolute(), json.dumps(result, indent=2))
    print(
        json.dumps({k: v for k, v in result.items() if k not in {"rows", "source_yield"}}, indent=2)
    )


if __name__ == "__main__":
    main()
