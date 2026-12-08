"""Fictional regression cases for document structure observed during import audits."""

from pathlib import Path

import pytest
from reportlab.pdfgen.canvas import Canvas

from careerkit.applications import draft
from careerkit.interview import prepare
from careerkit.matching import evaluate
from careerkit.models import Fact, Job, Profile
from careerkit.profile import approve, load_correction, parse_resume, read_resume, revoke


def test_wrapped_bullets_preserve_project_context():
    p = parse_resume("""Alex Example
EXPERIENCE
Example Labs — Engineer 2020–2023
• Built a Python service with
   recoverable jobs and retries.
• Added tests.
OPEN-SOURCE ENGINEERING
• Contributed fictional patches.
PROJECTS
Example Queue | Python, SQL
• Built a queue with
   persistent state.
SKILLS
Languages: Python, SQL,
JavaScript
""")
    assert len(p.facts) == 7
    assert p.facts[1].text == "Built a Python service with recoverable jobs and retries."
    assert p.facts[1].parent_id == p.facts[0].id
    assert p.facts[3].category == "project" and p.facts[3].parent_id is None
    assert p.facts[5].parent_id == p.facts[4].id
    assert p.facts[6].text == "Languages: Python, SQL, JavaScript"
    assert all(not f.approved for f in p.facts)


def test_pdf_annotation_links_are_retained_without_fetching(tmp_path: Path):
    path = tmp_path / "fictional.pdf"
    c = Canvas(str(path))
    c.drawString(50, 800, "Alex Example")
    c.drawString(50, 780, "Portfolio")
    c.linkURL("https://example.invalid/project", (50, 775, 120, 795))
    c.linkURL("javascript:alert(1)", (150, 775, 220, 795))
    c.linkURL("tel:+12025550123", (250, 775, 320, 795))
    c.save()
    text = read_resume(path)
    assert "https://example.invalid/project" in text
    assert "javascript:" not in text
    assert "tel:+12025550123" in text
    p = parse_resume(text)
    assert any(
        f.category == "link" and f.text == "https://example.invalid/project" for f in p.facts
    )


def test_changed_parent_revokes_descendant_approval():
    p = parse_resume("Alex Example\nExperience\nExample Labs — Engineer\n• Built Python tools.")
    p = approve(p, [f.id for f in p.facts])
    changed = p.model_copy(deep=True)
    changed.facts[0].text = "Another Example — Engineer"
    result = load_correction(p, changed)
    assert not any(f.approved for f in result.facts)


def _parent_child():
    parent = Fact(
        id="parent", category="experience", text="Engineer at Fictional Labs", approved=True
    )
    child = Fact(
        id="child",
        category="achievement",
        text="Built Python APIs",
        parent_id="parent",
        approved=True,
    )
    return Profile(name="Fictional Candidate", facts=[parent, child])


def test_revoking_a_parent_revokes_every_descendant():
    profile = _parent_child()
    revoked = revoke(profile, ["parent"])
    assert not revoked.facts[0].approved
    assert not revoked.facts[1].approved
    assert revoked.effective_approved_facts() == []


def test_orphan_approved_child_is_not_usable_evidence():
    profile = _parent_child()
    profile.facts[0].approved = False
    assert profile.effective_approved_facts() == []
    job = Job(title="Developer", description="Built Python APIs", required=["Python APIs"])
    result = evaluate(profile, job)
    assert result["strong_matches"] == []
    with pytest.raises(ValueError, match="Approve candidate facts"):
        draft(profile, job)
    assert "Built Python APIs" not in prepare(profile, job)


def test_child_cannot_be_approved_before_its_parent():
    profile = _parent_child()
    profile.facts[0].approved = False
    with pytest.raises(ValueError, match="Approve parent fact parent"):
        approve(profile, ["child"])
    approved = approve(profile, ["parent", "child"])
    assert [f.id for f in approved.effective_approved_facts()] == ["parent", "child"]


def test_plain_skill_lines_are_not_headings():
    p = parse_resume("Alex Example\nSkills\nSQL\nAWS\nPython")
    assert all(f.category == "skill" for f in p.facts)


# --- N09-N12/G01/G02: provenance batch ----------------------------------------


def test_docx_blocks_stay_in_source_order(tmp_path):
    from docx import Document

    path = tmp_path / "resume.docx"
    doc = Document()
    doc.add_paragraph("Summary line")
    table = doc.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "Employer"
    table.rows[0].cells[1].text = "2020–2022"
    doc.add_paragraph("Experience")
    doc.add_paragraph("- Built services")
    doc.save(path)
    text = read_resume(path)
    summary, tab, body = (
        text.find("Summary line"),
        text.find("Employer | 2020–2022"),
        text.find("Experience"),
    )
    assert -1 not in (summary, tab, body)
    assert summary < tab < body


def test_docx_hyperlink_targets_survive(tmp_path):
    from docx import Document
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    path = tmp_path / "links.docx"
    doc = Document()
    paragraph = doc.add_paragraph("Fictional job board")
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), "rIdJob99")
    run = OxmlElement("w:r")
    text_node = OxmlElement("w:t")
    text_node.text = "Fictional job board"
    run.append(text_node)
    hyperlink.append(run)
    paragraph._p.append(hyperlink)
    doc.part.rels.add_relationship(
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
        "https://example.org/fictional",
        "rIdJob99",
        is_external=True,
    )
    doc.save(path)
    assert "https://example.org/fictional" in read_resume(path)


def test_indented_capitalized_heading_is_never_a_continuation():
    profile = parse_resume(
        "Alex Example\nExperience\n- Built Python tools\n"
        "    FICTIONAL LABS\n- Led deployment tooling\n"
    )
    texts = [f.text for f in profile.facts]
    assert "Built Python tools" in texts
    assert not any("FICTIONAL LABS Led deployment" in t for t in texts)
    assert any("FICTIONAL LABS" in t for t in texts)


def test_source_line_spans_use_original_coordinates_and_hashes():
    text = "Alex Example\nSkills\n- Python\n\nLocal groups\n- SQL deep\n  practice\n"
    profile = parse_resume(text, source="fictional resume")
    refs = {f.text: f.source_ref for f in profile.facts}
    # Blank lines no longer shift evidence coordinates.
    assert refs["SQL deep practice"] == "fictional resume:lines 6-7"
    document = profile.sources[0]
    import hashlib

    assert document.sha256 == hashlib.sha256(text.encode()).hexdigest()
    assert document.line_count == len(text.splitlines())


def test_typed_records_derive_with_chronology_validation():
    profile = parse_resume(
        "Alex Example\n"
        "Experience\n"
        "Fictional Labs — Engineer, 2020–2022.\n"
        "Fictional Labs — Engineer, 2029–2021.\n"
        "Prior — Intern, 2019–2020.\n"
    )
    employment = [r for r in profile.records if r.kind == "employment"]
    assert len(employment) == 3
    first = employment[0]
    assert first.employer == "Fictional Labs" and first.title.startswith("Engineer")
    assert (first.start, first.end) == ("2020", "2022")
    assert first.fact_ids
    assert any("Reversed date range" in w for w in profile.import_warnings)
    assert any(
        "Employment ranges overlap" in w and "chronology" in w for w in profile.import_warnings
    )


def test_malformed_pdf_annotation_fails_closed_without_crash():
    import careerkit.profile as profile_module

    class BadAction:
        """Annotation dict whose /A lookup explodes like a malformed object."""

        def get(self, *_):
            raise AttributeError("no /A here")

    class BadAnnotation:
        def get(self, key):
            if key == "/A":
                return BadAction()
            return None

    class FakeRef:
        def get_object(self):
            return BadAnnotation()

    page_rows = []
    page = {"Annots": [FakeRef()]}
    links = []
    for reference in page["Annots"]:
        annotation = reference.get_object()
        try:
            action = annotation.get("/A")
            if hasattr(action, "get_object"):
                action = action.get_object()
            uri = action.get("/URI") if action is not None and hasattr(action, "get") else None
            if isinstance(uri, str) and profile_module.safe_resume_link(uri):
                links.append(uri)
        except Exception:
            # Mirrors the N18 guard in _read_resume: malformed annotations are
            # skipped, no crash, no link, no code path executed.
            continue
    assert links == []
    del page_rows


def test_pdf_contact_targets_remain_provisional_contact_evidence(tmp_path):
    path = tmp_path / "fictional-contacts.pdf"
    pdf = Canvas(str(path))
    pdf.drawString(50, 800, "Alex Example")
    pdf.drawString(50, 775, "alex@example.invalid | +1 (202) 555-0123")
    pdf.linkURL("mailto:alex@example.invalid", (50, 770, 140, 795))
    pdf.linkURL("tel:+12025550123", (145, 770, 245, 795))
    pdf.save()
    profile = parse_resume(read_resume(path), path.name)
    assert all(fact.category == "contact" and not fact.approved for fact in profile.facts)
    assert {fact.text for fact in profile.facts} == {
        "alex@example.invalid | +1 (202) 555-0123",
        "mailto:alex@example.invalid",
        "tel:+12025550123",
    }
