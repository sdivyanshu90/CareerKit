"""Compare frozen contextual discovery with a title-only baseline on labeled snapshots."""

import argparse
import hashlib
import json
from pathlib import Path

from careerkit.models import Job
from careerkit.storage import private_dir, validate_storage_root, write_private


def collect(labels_path, destination):
    from careerkit.jobs import AshbyProvider

    destination = validate_storage_root(destination)
    if destination.exists():
        raise ValueError("Choose a new snapshot directory")
    private_dir(destination)
    labels = json.loads(labels_path.read_text())
    for board in sorted({r["board"] for r in labels["jobs"]}):
        jobs = AshbyProvider().search(board)
        indexed = {j.source_url: j for j in jobs}
        for row in [r for r in labels["jobs"] if r["board"] == board]:
            if row["url"] not in indexed:
                raise ValueError(f"Posting removed: {row['url']}; review labels")
            raw = indexed[row["url"]].model_dump_json()
            write_private(destination / row["path"], raw)
            row["snapshot_sha256"] = hashlib.sha256(raw.encode()).hexdigest()
    write_private(destination / "manifest.json", json.dumps(labels, indent=2))


def score(directory):
    from careerkit import discovery

    manifest = json.loads((directory / "manifest.json").read_text())
    rows = []
    for label in manifest["jobs"]:
        raw = (directory / label["path"]).read_bytes()
        if hashlib.sha256(raw).hexdigest() != label["snapshot_sha256"]:
            raise ValueError(f"Snapshot changed: {label['source_id']}")
        job = Job.model_validate_json(raw)
        rows.append(
            {
                **label,
                "selected": {
                    "title_early_career": discovery.signals(job)["title"]
                    and not discovery.senior_title(job.title),
                    "context": bool(discovery.context_match(job)),
                },
            }
        )

    def metrics(items, method):
        known = [r for r in items if r["target_relevant"] is not None]
        tp = sum(r["target_relevant"] and r["selected"][method] for r in known)
        fp = sum(not r["target_relevant"] and r["selected"][method] for r in known)
        fn = sum(r["target_relevant"] and not r["selected"][method] for r in known)
        return dict(
            scored=len(known),
            true_positives=tp,
            false_positives=fp,
            false_negatives=fn,
            precision=tp / (tp + fp) if tp + fp else None,
            recall=tp / (tp + fn) if tp + fn else None,
            f1=2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
            unknown_selected=sum(
                r["target_relevant"] is None and r["selected"][method] for r in items
            ),
        )

    methods = ["title_early_career", "context"]
    return dict(
        policy=manifest["policy"],
        postings=len(rows),
        implementation_sha256=hashlib.sha256(Path(discovery.__file__).read_bytes()).hexdigest(),
        metrics={m: metrics(rows, m) for m in methods},
        source_yield={
            b: {m: metrics([r for r in rows if r["board"] == b], m) for m in methods}
            for b in sorted({r["board"] for r in rows})
        },
        rows=rows,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["collect", "score"])
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    if args.operation == "collect":
        collect(args.source, args.destination)
    else:
        result = score(args.source)
        write_private(args.destination.absolute(), json.dumps(result, indent=2))
        print(json.dumps(result["metrics"], indent=2))


if __name__ == "__main__":
    main()
