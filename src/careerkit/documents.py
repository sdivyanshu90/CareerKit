"""Portable, single-column PDFs with fail-closed text and layout validation.

The deliberately small Markdown dialect recognizes headings and bullets only.
Other Markdown/HTML remains literal text: documents never load remote assets.
"""

import hashlib
import json
import os
import re
import tempfile
import unicodedata
from importlib.resources import files
from pathlib import Path
from typing import Protocol
from xml.sax.saxutils import escape

import reportlab
from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate
from reportlab.platypus.doctemplate import LayoutError


class DocumentRenderer(Protocol):
    def render(
        self,
        markdown: str,
        destination: Path,
        paper_size: str = "A4",
        max_pages: int = 3,
        font_path: Path | None = None,
    ) -> dict: ...


def _lines(markdown: str) -> list[tuple[str, str]]:
    result = []
    for raw in markdown.splitlines():
        line = raw.strip()
        if not line:
            continue
        match = re.match(r"^(#{1,6})\s+(.+)$", line)
        if match:
            result.append(("title" if len(match[1]) == 1 else "heading", match[2]))
        else:
            result.append(("body", line))
    return result


def _normalized(text: str) -> str:
    # Layout can wrap words without spaces; retain every non-whitespace character.
    return "".join(unicodedata.normalize("NFC", text).split())


def _word_tokens(text: str) -> list[str]:
    """Whitespace-separated NFC tokens; wrapping must not fuse or split words."""
    return unicodedata.normalize("NFC", text).split()


def _reconcile_tokens(extracted: list[str], expected_tokens: list[str]) -> list[str] | None:
    """Re-pair extracted fragments with expected words deterministically.

    Long words split across visual lines arrive as fragments; they must still
    concatenate to exactly the expected word sequence. A word boundary crossed
    in the middle of one fragment means a lost space (``DataScience`` for
    ``Data Science``) and is rejected. Returns the released words or None.
    """
    word_index = char_index = 0
    for fragment_index, fragment in enumerate(extracted):
        for position, char in enumerate(fragment):
            if word_index >= len(expected_tokens):
                return None
            word = expected_tokens[word_index]
            if char != word[char_index]:
                return None
            char_index += 1
            if char_index == len(word):
                word_index += 1
                char_index = 0
                if word_index < len(expected_tokens) and position + 1 < len(fragment):
                    return None
    if char_index or word_index != len(expected_tokens):
        return None
    return list(expected_tokens)


def _fonts(font_path: Path | None) -> tuple[str, str]:
    font_root = Path(reportlab.__file__).parent / "fonts"
    regular = font_path or font_root / "Vera.ttf"
    bold = font_path or font_root / "VeraBd.ttf"
    result = []
    for path in (regular, bold):
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 20_000_000:
            raise ValueError("Font must be a regular local TTF file under 20 MB")
        name = "CareerKit-" + hashlib.sha256(path.read_bytes()).hexdigest()[:16]
        if name not in pdfmetrics.getRegisteredFontNames():
            try:
                pdfmetrics.registerFont(TTFont(name, str(path)))
            except Exception as exc:
                # N15: malformed font containers surface as uncaught package
                # errors; normalize them into an actionable CLI failure while
                # atomic output cleanup stays untouched.
                raise ValueError(
                    f"Font file cannot be loaded as TTF ({type(exc).__name__});"
                    " provide a valid local Unicode TTF"
                ) from exc
        result.append(name)
    return result[0], result[1]


def validate_pdf(path: Path, expected_text: str, max_pages: int = 3) -> dict:
    """Verify all expected text survived and visible baselines remain on the page."""
    reader = PdfReader(path)
    pages = len(reader.pages)
    if not 1 <= pages <= max_pages:
        raise ValueError(
            f"PDF has {pages} pages; allowed maximum is {max_pages}. "
            "Revise the content or increase --max-pages; nothing was truncated."
        )
    extracted = []
    for page in reader.pages:
        width, height = float(page.mediabox.width), float(page.mediabox.height)

        def check_position(text, cm, tm, font, size):
            if text.strip():
                x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
                y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
                if x < 0 or x > width or y < 0 or y > height:
                    raise ValueError("PDF text falls outside the page; inspect layout")
                # N14: an anchor can start inside the page while the glyph run
                # runs past the right edge. Fail closed when measurement is
                # available; unknown/oddly-typed fonts keep the positional check.
                if isinstance(font, dict):
                    font_name = str(font.get("/BaseFont", "")).lstrip("/")
                elif isinstance(font, str):
                    font_name = font
                else:
                    font_name = None
                if font_name and isinstance(size, (int, float)):
                    try:
                        run_end = x + pdfmetrics.stringWidth(text, font_name, float(size))
                    except (KeyError, TypeError, ValueError):
                        run_end = None
                    if run_end is not None and run_end > width + 0.5:
                        raise ValueError(
                            "PDF text runs past the right edge of the page; inspect layout"
                        )

        extracted.append(page.extract_text(visitor_text=check_position) or "")
    text = "\n".join(extracted)
    if not text.strip() or _normalized(text) != _normalized(expected_text):
        raise ValueError("PDF text validation failed: content or sections are missing or altered")
    # N13: word identity is separate from whitespace identity. Extracted
    # fragments must re-pair exactly with the expected words (line-wrap
    # fragments join; a fused word replacing an expected space fails even
    # though characters are unchanged).
    if _reconcile_tokens(_word_tokens(text), _word_tokens(expected_text)) is None:
        raise ValueError("PDF word boundaries changed; inspect layout wrapping")
    return {
        "valid": True,
        "pages": pages,
        "text": text,
        "checks": [
            "complete_text",
            "word_boundaries",
            "section_completeness",
            "page_limit",
            "text_baselines",
            "glyph_run_bounds",
        ],
    }


def render_pdf(
    markdown: str,
    destination: Path,
    paper_size: str = "A4",
    max_pages: int = 3,
    font_path: Path | None = None,
) -> dict:
    """Render and validate privately; leave existing output untouched on failure."""
    if paper_size not in {"A4", "LETTER"}:
        raise ValueError("Paper size must be A4 or LETTER")
    if not 1 <= max_pages <= 100:
        raise ValueError("max_pages must be between 1 and 100")
    if not markdown.strip() or len(markdown) > 200000:
        raise ValueError("Document must contain 1–200000 characters")
    destination = Path(destination).absolute()
    if any(path.is_symlink() for path in [destination, *destination.parents]):
        raise ValueError("Refusing symlink output path")
    destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    lines = [(style, unicodedata.normalize("NFC", text)) for style, text in _lines(markdown)]
    if any(len(text) > (500 if style != "body" else 10000) for style, text in lines):
        raise ValueError(
            "Document heading or paragraph is too long; split it into shorter sections"
        )
    regular, bold = _fonts(font_path)
    for style, text in lines:
        # N16: documents render NFC presentation; decomposed sequences produced
        # by exotic inputs are normalized before every downstream check.
        font = pdfmetrics.getFont(regular if style == "body" else bold)
        missing = sorted(
            {ord(c) for c in text if not c.isspace() and ord(c) not in font.face.charToGlyph}
        )
        if missing:
            codes = ", ".join(f"U+{code:04X}" for code in missing[:8])
            raise ValueError(
                f"Font lacks glyphs {codes}; provide a suitable local Unicode TTF with --font"
            )
        if any(unicodedata.category(c) in {"Cc", "Cf"} and c != "\t" for c in text):
            raise ValueError("Document contains hidden control characters; review and remove them")
    template = json.loads(files("careerkit").joinpath("templates/ats.json").read_text())
    styles = {
        "body": ParagraphStyle(
            "Body",
            fontName=regular,
            fontSize=template["body_size"],
            leading=template["body_leading"],
            spaceAfter=template["paragraph_spacing"],
            textColor=colors.HexColor("#20252B"),
            splitLongWords=True,
        ),
        "title": ParagraphStyle(
            "Title",
            fontName=bold,
            fontSize=template["title_size"],
            leading=24,
            spaceAfter=10,
            keepWithNext=True,
        ),
        "heading": ParagraphStyle(
            "Heading",
            fontName=bold,
            fontSize=template["heading_size"],
            leading=16,
            spaceBefore=10,
            spaceAfter=5,
            keepWithNext=True,
        ),
    }
    fd, temp_name = tempfile.mkstemp(
        prefix=".careerkit-pdf-", suffix=".pdf", dir=destination.parent
    )
    os.close(fd)
    temporary = Path(temp_name)
    try:
        document = SimpleDocTemplate(
            str(temporary),
            pagesize=A4 if paper_size == "A4" else LETTER,
            rightMargin=template["margin_points"],
            leftMargin=template["margin_points"],
            topMargin=template["margin_points"],
            bottomMargin=template["margin_points"],
            title="Application document",
            author="",
            pageCompression=1,
        )
        try:
            document.build([Paragraph(escape(text), styles[style]) for style, text in lines])
        except LayoutError as exc:
            raise ValueError(
                "Document cannot fit the page layout; shorten headings or split long paragraphs"
            ) from exc
        result = validate_pdf(temporary, "\n".join(text for _, text in lines), max_pages)
        os.replace(temporary, destination)
        return result
    finally:
        temporary.unlink(missing_ok=True)


class ReportLabRenderer:
    render = staticmethod(render_pdf)
