import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from unittest.mock import patch

from typer.testing import CliRunner

from careerkit.applications import draft, review
from careerkit.cli import app
from careerkit.models import Fact, Job, Profile
from careerkit.storage import Store

root = tempfile.mkdtemp(prefix="careerkit-fictional-approval-race-")
os.environ["CAREERKIT_HOME"] = root
s = Store()
p = s.save_profile(
    Profile(
        name="Fictional Candidate",
        facts=[
            Fact(id="py", category="skill", text="Python", approved=True),
            Fact(id="rust", category="skill", text="Rust", approved=True),
        ],
    )
)
j, _ = s.save_job(Job(title="Engineer", description="Fictional"))
a = s.save_package(j.id, draft(p, j))
s.save_review(j.id, a["version"], review(a, p, j))
created = {}


def concurrent_draft_then_confirm(*args, **kwargs):
    b = s.save_package(j.id, draft(p, j, ["py"]))
    s.save_review(j.id, b["version"], review(b, p, j))
    created.update(b)
    return True


with patch("careerkit.cli.typer.confirm", side_effect=concurrent_draft_then_confirm):
    r = CliRunner().invoke(app, ["applications", "approve", j.id])
print(
    json.dumps(
        {
            "exit_code": r.exit_code,
            "displayed_old_rust_claim": "Rust" in r.output,
            "approved_new_package_without_rust": any(
                x["kind"] == "human" for x in s.reviews(j.id, created["version"])
            ),
            "old_version": a["version"],
            "new_version": created["version"],
            "new_resume": created["resume"],
        },
        indent=2,
    )
)
