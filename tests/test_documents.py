import os

import pytest
from pypdf import PdfReader

from careerkit.documents import render_pdf, validate_pdf


def test_pdf_complete_extractable_text(tmp_path):
    content = "# Fictional Alex Example\n\n## Experience\n- Built Python services & SQL tools.\n\n## Education\nExample University, BSc 2020"
    output = tmp_path / "resume.pdf"
    result = render_pdf(content, output)
    assert result["valid"] and result["pages"] == 1
    text = PdfReader(output).pages[0].extract_text()
    for expected in [
        "Fictional Alex Example",
        "Experience",
        "Python services & SQL tools",
        "Education",
        "BSc 2020",
    ]:
        assert expected in text
    if os.name == "posix":
        assert output.stat().st_mode & 0o077 == 0


def test_unicode_and_literal_markup(tmp_path):
    result = render_pdf("# Zoë García\nRésumé <b>literal</b> & café", tmp_path / "unicode.pdf")
    assert "Zoë García" in result["text"]
    assert "<b>literal</b> & café" in result["text"]


def test_missing_glyph_fails_without_output(tmp_path):
    path = tmp_path / "resume.pdf"
    with pytest.raises(ValueError, match="glyphs"):
        render_pdf("# Example\n你好", path)
    assert not path.exists()


def test_page_limit_never_truncates_or_overwrites(tmp_path):
    path = tmp_path / "resume.pdf"
    path.write_bytes(b"existing output")
    with pytest.raises(ValueError, match="pages"):
        render_pdf(
            "# Resume\n" + "Evidence line with substantial detail.\n" * 150, path, max_pages=1
        )
    assert path.read_bytes() == b"existing output"
    assert not list(tmp_path.glob(".careerkit-pdf-*"))
    result = render_pdf(
        "# Resume\n" + "Evidence line with substantial detail.\n" * 150, path, max_pages=10
    )
    assert result["pages"] > 1
    assert result["text"].count("Evidence line") == 150


def test_missing_section_detected(tmp_path):
    path = tmp_path / "resume.pdf"
    render_pdf("# Example\n## Skills\nPython", path)
    with pytest.raises(ValueError, match="missing or altered"):
        validate_pdf(path, "Example Skills Python Education Degree")


def test_long_lines_wrap_without_loss(tmp_path):
    token = "https://example.invalid/" + "portfolio" * 30
    result = render_pdf(f"# Example\n{token}", tmp_path / "resume.pdf")
    assert "".join(token.split()) in "".join(result["text"].split())


# --- N13-N18: document validation hardening ------------------------------------


def test_word_tokens_reject_fusion_but_rejoin_line_split_fragments():
    from careerkit.documents import _reconcile_tokens, _word_tokens

    # A long word legitimately split across visual lines re-joins.
    assert _reconcile_tokens(
        ["https://ex", "ample.invalid/fictional"],
        _word_tokens("https://example.invalid/fictional"),
    ) == _word_tokens("https://example.invalid/fictional")
    # A lost space inside a fragment is a word-boundary change, not a wrap.
    assert _reconcile_tokens(["DataScience"], _word_tokens("Data Science")) is None
    assert _reconcile_tokens(["systemsDeploy"], _word_tokens("systems Deployed")) is None


def test_validate_pdf_rejects_fused_text_and_right_edge_runs(tmp_path):
    from reportlab.pdfgen.canvas import Canvas

    divorced = tmp_path / "fused.pdf"
    canvas = Canvas(str(divorced), pagesize=(300, 120))
    canvas.setFont("Helvetica", 10)
    canvas.drawString(20, 100, "DataScience")
    canvas.save()
    with pytest.raises(ValueError, match="word boundaries"):
        validate_pdf(divorced, "Data Science")

    clipped = tmp_path / "clipped.pdf"
    canvas = Canvas(str(clipped), pagesize=(200, 60))
    canvas.setFont("Helvetica", 10)
    canvas.drawString(150, 40, "right-edge-run" + " more" * 30)
    canvas.save()
    with pytest.raises(ValueError, match="runs past the right edge"):
        validate_pdf(clipped, "right-edge-run" + " more" * 30)


def test_malformed_font_fails_atomically(tmp_path):
    destination = tmp_path / "resume.pdf"
    broken = tmp_path / "broken.ttf"
    broken.write_bytes(b"not a font container" * 8)
    with pytest.raises(ValueError, match="cannot be loaded as TTF"):
        render_pdf("# Example\nBody", destination, font_path=broken)
    assert not destination.exists()
    assert list(tmp_path.glob(".careerkit-pdf-*")) == []


def test_decomposed_unicode_names_render_and_validate(tmp_path):
    import unicodedata

    destination = tmp_path / "resume.pdf"
    decomposed = "José García-Márquez"
    expected = "\n".join(["Name", unicodedata.normalize("NFD", decomposed), "Skills", "Python"])
    result = render_pdf(
        f"# Name\n{unicodedata.normalize('NFD', decomposed)}\nSkills\nPython", destination
    )
    assert "José García-Márquez" in unicodedata.normalize("NFC", result["text"])
    assert validate_pdf(destination, expected)["valid"]
    assert unicodedata.normalize("NFC", result["text"]).count(decomposed) >= 1


def test_symlink_destination_rejected(tmp_path):
    original = tmp_path / "original"
    original.write_text("untouched")
    link = tmp_path / "resume.pdf"
    link.symlink_to(original)
    with pytest.raises(ValueError, match="symlink"):
        render_pdf("# Example", link)
    assert original.read_text() == "untouched"


@pytest.mark.parametrize("size", ["A4", "LETTER"])
def test_supported_paper_size(tmp_path, size):
    assert render_pdf("# Example\n## Skills\nPython", tmp_path / "resume.pdf", paper_size=size)[
        "valid"
    ]


@pytest.mark.parametrize("text", ["", "  ", "# Name\nText\u202ehidden"])
def test_invalid_document(tmp_path, text):
    with pytest.raises(ValueError):
        render_pdf(text, tmp_path / "resume.pdf")
