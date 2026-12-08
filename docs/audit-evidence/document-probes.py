import json
from pathlib import Path

from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from reportlab.pdfgen import canvas

from careerkit.documents import render_pdf, validate_pdf
from careerkit.profile import parse_resume, read_resume

root = Path("/tmp/careerkit-deep-experience")
root.mkdir(parents=True, exist_ok=True)
doc = Document()
doc.add_paragraph("Fictional Candidate")
doc.add_paragraph("Experience")
table = doc.add_table(rows=1, cols=1)
table.cell(0, 0).text = "Fictional employer: Built Python APIs"
doc.add_paragraph("Education")
doc.add_paragraph("Fictional University")
p = doc.add_paragraph("Portfolio: ")
link = OxmlElement("w:hyperlink")
link.set(
    qn("r:id"),
    p.part.relate_to(
        "https://example.invalid/portfolio", RELATIONSHIP_TYPE.HYPERLINK, is_external=True
    ),
)
run = OxmlElement("w:r")
t = OxmlElement("w:t")
t.text = "Repository"
run.append(t)
link.append(run)
p._p.append(link)
f = root / "table.docx"
doc.save(f)
text = read_resume(f)
prof = parse_resume(text)
render_pdf("# Example\n## Skills\nDataScience", root / "joined.pdf")
joined = validate_pdf(root / "joined.pdf", "Example Skills Data Science")["valid"]
c = canvas.Canvas(str(root / "clipped.pdf"), pagesize=(200, 200))
c.drawString(199, 100, "Fictional long statement")
c.save()
clip = validate_pdf(root / "clipped.pdf", "Fictional long statement")["valid"]
blank = parse_resume("Fictional Candidate\n\nExperience\n\nFictional employer\n\n- Built systems")
results = {
    "docx_text": text,
    "docx_categories": [(f.text, f.category) for f in prof.facts],
    "lost_link": "https://example.invalid/portfolio" not in text,
    "word_boundary_loss_accepted": joined,
    "clipped_text_accepted": clip,
    "source_references": [(f.text, f.source_ref) for f in blank.facts],
}
(root / "results.json").write_text(json.dumps(results, indent=2))
print(json.dumps(results, indent=2))
