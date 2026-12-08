import json
import os
import sqlite3
import tempfile
from pathlib import Path

from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from typer.testing import CliRunner

from careerkit.cli import app
from careerkit.interview import prepare
from careerkit.matching import evaluate
from careerkit.models import Fact, Job, Profile
from careerkit.profile import approve, parse_resume, read_resume
from careerkit.storage import Store, restore_backup

root = Path(tempfile.mkdtemp(prefix="careerkit-deep-state-"))
results = {}
s = Store(root / "base")
s.save_profile(Profile(name="Fictional Candidate"))
job, _ = s.save_job(Job(title="Fictional Role", description="Python", required=["Python"]))
b = root / "v2.db"
s.backup(b)
with sqlite3.connect(b) as db:
    db.execute("DROP TABLE job_revisions")
    db.execute("PRAGMA user_version=2")
try:
    restore_backup(b, root / "v2restore")
    results["v2_restore"] = "accepted"
except Exception as e:
    results["v2_restore"] = f"{type(e).__name__}: {e}"
b3 = root / "bad-v3.db"
s.backup(b3)
with sqlite3.connect(b3) as db:
    db.execute("DROP TABLE job_revisions")
try:
    restored = restore_backup(b3, root / "v3restore")
    results["v3_missing_history_restore"] = "accepted"
    try:
        Store(restored).job_history(job.id)
    except Exception as e:
        results["v3_history_after_restore"] = f"{type(e).__name__}: {e}"
except Exception as e:
    results["v3_missing_history_restore"] = f"{type(e).__name__}: {e}"
p = Profile(
    name="Fictional",
    facts=[
        Fact(id="parent", category="experience", text="Engineer at Fictional Systems"),
        Fact(id="child", category="experience", text="Built Python APIs", parent_id="parent"),
    ],
)
p = approve(p, ["parent", "child"])
p.facts[0].approved = False
results["revoked_parent_child_matches"] = evaluate(p, job)["strong_matches"]
results["interview_uses_child_of_revoked_parent"] = "Built Python APIs" in prepare(p, job)
raw = "Fictional Candidate\n\nExperience\n\nEngineer at Fictional Systems\n- Built Python APIs\n  with tests.\n"
p = parse_resume(raw, "fiction.md")
results["source_refs"] = [(f.text, f.source_ref) for f in p.facts]
os.environ["CAREERKIT_HOME"] = str(s.root)
w = root / "weights.json"
w.write_text("5")
r = CliRunner().invoke(app, ["jobs", "rank", job.id, "--weights", str(w)])
results["invalid_weights_cli"] = {
    "exit": r.exit_code,
    "exception": type(r.exception).__name__,
    "output": r.output,
}
doc = Document()
doc.add_paragraph("Fictional Candidate")
p = doc.add_paragraph()
link = OxmlElement("w:hyperlink")
link.set(
    qn("r:id"),
    p.part.relate_to("https://example.invalid/portfolio", RT.HYPERLINK, is_external=True),
)
run = OxmlElement("w:r")
t = OxmlElement("w:t")
t.text = "Portfolio"
run.append(t)
link.append(run)
p._p.append(link)
d = root / "resume.docx"
doc.save(d)
text = read_resume(d)
results["docx_hyperlink"] = {
    "label_retained": "Portfolio" in text,
    "url_retained": "https://example.invalid/portfolio" in text,
}
print(json.dumps(results, indent=2))
(root / "results.json").write_text(json.dumps(results, indent=2))
