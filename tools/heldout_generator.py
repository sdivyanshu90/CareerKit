"""Generate the frozen held-out posting/profile set for independent rater labeling.

All content is fictional. The manifest is written once; labels come from the
independent rater later, never from the scoring engine. Posting rows are written
explicitly (no modulo branching) so the rater sees exactly the frozen set.
"""

import json
import sys
from pathlib import Path

PROFILES = [
    {
        "id": "P0",
        "facts": [
            "Python and Go",
            "Engineer at Fictional Labs, 2020-2024",
            "Built SQL pipelines handling 12k events daily and cut alert noise by a documented 40 percent.",
        ],
    },
    {
        "id": "P1",
        "facts": [
            "Go and SQL",
            "Engineer at Fictional Labs, 2020-2024",
            "Built Kafka pipelines handling 12k events daily and cut alert noise by a documented 40 percent.",
        ],
    },
    {
        "id": "P2",
        "facts": [
            "SQL and Kubernetes",
            "Engineer at Fictional Labs, 2020-2024",
            "Built Kafka pipelines handling 12k events daily and cut alert noise by a documented 40 percent.",
        ],
    },
]

POSTINGS = [
    {
        "id": "H00",
        "title": "Engineer Python 00",
        "required": ["Python", "Experience building Python services"],
        "location": "Bengaluru, India",
        "seniority": "mid",
    },
    {
        "id": "H01",
        "title": "Engineer Go 01",
        "required": ["Go", "Terraform", "Kafka", "Experience building Python services"],
        "location": "Remote",
        "seniority": "senior",
    },
    {
        "id": "H02",
        "title": "Engineer SQL 02",
        "required": ["SQL", "Kubernetes"],
        "location": "New York, NY",
        "seniority": "mid",
    },
    {
        "id": "H03",
        "title": "Engineer Kubernetes 03",
        "required": ["Kubernetes", "Rust"],
        "location": "New York, NY",
        "seniority": "senior",
    },
    {
        "id": "H04",
        "title": "Engineer Terraform 04",
        "required": ["Terraform", "React"],
        "location": "Bengaluru, India",
        "seniority": "senior",
    },
    {
        "id": "H05",
        "title": "Engineer Rust 05",
        "required": ["Rust", "Kafka"],
        "location": "Remote",
        "seniority": "mid",
    },
    {
        "id": "H06",
        "title": "Engineer React 06",
        "required": ["React", "Digital marketing campaign ownership"],
        "location": "New York, NY",
        "seniority": "senior",
    },
    {
        "id": "H07",
        "title": "Engineer Kafka 07",
        "required": ["Kafka", "Manual payroll processing experience"],
        "location": "New York, NY",
        "seniority": "mid",
    },
    {
        "id": "H08",
        "title": "Engineer Python 08",
        "required": ["Python", "Digital marketing campaign ownership"],
        "location": "Bengaluru, India",
        "seniority": "mid",
    },
    {
        "id": "H09",
        "title": "Engineer Go 09",
        "required": ["Go", "Manual payroll processing experience"],
        "location": "Remote",
        "seniority": "mid",
    },
    {
        "id": "H10",
        "title": "Engineer SQL 10",
        "required": ["SQL", "Digital marketing campaign ownership"],
        "location": "New York, NY",
        "seniority": "mid",
    },
    {
        "id": "H11",
        "title": "Engineer Kubernetes 11",
        "required": ["Kubernetes", "Kafka"],
        "location": "Remote",
        "seniority": "senior",
    },
]


def main() -> int:
    root = Path(
        sys.argv[1]
        if len(sys.argv) > 1
        else Path.home() / ".local/share/careerkit-benchmarks/heldout-2026-11-09"
    )
    root.mkdir(parents=True, exist_ok=True)
    manifest = {
        "note": "All fictional. Rater labels come from the independent rater; the"
        " scoring engine must not generate them. Posting rows are frozen text.",
        "profiles": PROFILES,
        "postings": POSTINGS,
    }
    (root / "heldout.json").write_text(json.dumps(manifest, indent=2))
    print(
        "held-out set written:",
        root / "heldout.json",
        "| per-label pairs:",
        len(POSTINGS) * len(PROFILES),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
