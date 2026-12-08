"""Conservative resume extraction: preserve source lines; never infer verification."""

import hashlib
import logging
import re
import sys
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import unquote, urlsplit
from zipfile import BadZipFile, ZipFile

from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from lxml.etree import XMLSyntaxError
from pypdf import PdfReader
from pypdf.errors import PyPdfError

from careerkit.models import (
    ClaimParaphrase,
    EmploymentRecord,
    Fact,
    Profile,
    RequirementMapping,
    SourceDocument,
    now,
)

MAX_IMPORT_BYTES = 10 * 1024 * 1024
CATEGORIES = {
    "experience": "experience",
    "work history": "experience",
    "employment": "experience",
    "achievements": "achievement",
    "skills": "skill",
    "technical skills": "skill",
    "education": "education",
    "certifications": "certification",
    "projects": "project",
    "links": "link",
    "contact": "contact",
    "summary": "other",
    "professional summary": "other",
    "professional experience": "experience",
    "work experience": "experience",
    "open-source engineering": "project",
    "open source": "project",
    "open-source contributions": "project",
    "portfolio": "link",
    "education and certifications": "education",
}


@contextmanager
def quiet_pdf_parser():
    # Parser warnings can include source bytes. Suppress only pypdf loggers during import.
    names = {
        name
        for name in [*logging.Logger.manager.loggerDict, *sys.modules]
        if name.startswith("pypdf")
    }
    loggers = [logging.getLogger(name) for name in names]
    previous = [logger.disabled for logger in loggers]
    try:
        for logger in loggers:
            logger.disabled = True
        yield
    finally:
        for logger, disabled in zip(loggers, previous):
            logger.disabled = disabled


def read_resume(path: Path) -> str:
    try:
        with quiet_pdf_parser():
            return _read_resume(path)
    except (PyPdfError, BadZipFile, PackageNotFoundError, XMLSyntaxError, KeyError) as exc:
        raise ValueError(
            "Malformed or unsupported resume document; export plain text or paste manually"
        ) from exc


def _read_resume(path: Path) -> str:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Choose a regular local resume file, not a symlink")
    if path.stat().st_size > MAX_IMPORT_BYTES:
        raise ValueError("Resume exceeds 10 MiB limit")
    ext = path.suffix.lower()
    if ext == ".pdf":
        reader = PdfReader(path)
        if reader.is_encrypted:
            raise ValueError("Encrypted PDF: export an unlocked text PDF or paste Markdown")
        if len(reader.pages) > 50:
            raise ValueError("Resume exceeds 50 pages")
        pages, links = [], []
        for page in reader.pages:
            plain = page.extract_text() or ""
            layout = (
                page.extract_text(extraction_mode="layout", layout_mode_space_vertically=False)
                or ""
            )

            # Use geometric spacing only when no non-whitespace content disappears.
            def compact(value):
                return "".join(value.split())

            pages.append(layout if compact(layout) == compact(plain) else plain)
            for reference in page.get("/Annots", []):
                annotation = reference.get_object()
                try:
                    action = annotation.get("/A")
                    if hasattr(action, "get_object"):
                        action = action.get_object()
                    uri = (
                        action.get("/URI")
                        if action is not None and hasattr(action, "get")
                        else None
                    )
                    if isinstance(uri, str) and safe_resume_link(uri):
                        links.append(uri)
                except Exception:
                    # N18: malformed annotation dictionaries fail closed as no
                    # link; document text is unaffected and no code path runs.
                    continue
        text = "\n".join(pages)
        missing = list(dict.fromkeys(link for link in links if link not in text))
        if missing:
            text += "\n\nLinks\n" + "\n".join(missing)
    elif ext == ".docx":
        with ZipFile(path) as archive:
            if sum(i.file_size for i in archive.infolist()) > 30 * 1024 * 1024:
                raise ValueError("DOCX expanded size exceeds limit")
        doc = Document(path)
        blocks, links = _docx_blocks_links(doc)
        text = "\n".join(blocks)
        missing = list(dict.fromkeys(link for link in links if link not in text))
        if missing:
            text += "\n\nLinks\n" + "\n".join(missing)
    elif ext in {".md", ".txt"}:
        text = path.read_text(encoding="utf-8-sig")
    else:
        raise ValueError("Supported resume formats: PDF, DOCX, Markdown, TXT")
    if not text.strip():
        raise ValueError(
            "No extractable text. Scanned resumes require OCR elsewhere or manual paste."
        )
    if len(text) > 200000:
        raise ValueError("Extracted resume text exceeds limit")
    return text


def _docx_blocks_links(doc) -> tuple[list[str], list[str]]:
    """Body traversed in document order (N09); tables never move after paragraphs.

    Hyperlink labels are kept with their safe relationship targets (N11);
    destinations come from the package rels and are never fetched.
    """
    from docx.oxml.ns import qn
    from docx.table import Table as DocxTable
    from docx.text.paragraph import Paragraph as DocxParagraph

    blocks: list[str] = []
    links: list[str] = []
    for child in doc.element.body.iterchildren():
        if child.tag == qn("w:p"):
            paragraph = DocxParagraph(child, doc)
            blocks.append(paragraph.text)
            for hyperlink in paragraph._p.findall(qn("w:hyperlink")):
                relation_id = hyperlink.get(qn("r:id"))
                if not relation_id:
                    continue
                try:
                    target = doc.part.rels[relation_id].target_ref
                except (KeyError, AttributeError, ValueError):
                    continue
                if isinstance(target, str) and safe_resume_link(target):
                    links.append(target)
        elif child.tag == qn("w:tbl"):
            table = DocxTable(child, doc)
            for row in table.rows:
                blocks.append(" | ".join(cell.text for cell in row.cells))
    return blocks, links


def safe_resume_link(uri: str) -> bool:
    """Keep literal public-web/mail link evidence without fetching or executing it."""
    try:
        parts = urlsplit(uri)
        return (
            len(uri) <= 4000
            and not any(ord(c) < 32 for c in uri)
            and parts.scheme in {"http", "https", "mailto", "tel"}
            and not parts.username
            and not parts.password
            and bool(parts.hostname if parts.scheme not in {"mailto", "tel"} else parts.path)
        )
    except ValueError:
        return False


_RANGE_RE = re.compile(r"(19\d{2}|20\d{2})\s*(?:-|–|—)\s*(19\d{2}|20\d{2}|[Pp]resent|[Cc]urrent)")


_EMAIL = re.compile(r"[\w.!#$%&'*+/=?^_`{|}~-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE = re.compile(r"(?<!\w)\+?\(?\d[\d(). \-]{4,}\d(?!\w)")


def contact_uri_display(text: str) -> str | None:
    """Return the human-readable address for an annotated email or phone target."""
    scheme, sep, raw = text.partition(":")
    if not sep or scheme.casefold() not in {"mailto", "tel"}:
        return None
    address = raw.partition("?")[0]
    decoded = unquote(address)
    return decoded if decoded.isprintable() else address


def contact_keys(text: str) -> set[str]:
    """Recognize complete addresses and phone numbers without guessing a country code."""
    keys = {"email:" + m[0].casefold() for m in _EMAIL.finditer(text)}
    for m in _PHONE.finditer(text):
        digits = re.sub(r"\D", "", m[0])
        if 7 <= len(digits) <= 15 and not _RANGE_RE.fullmatch(m[0]):
            keys.add("phone:" + digits)
    return keys


def is_standalone_contact(text: str) -> bool:
    return bool(_EMAIL.fullmatch(text) or (_PHONE.fullmatch(text) and contact_keys(text)))


def parse_resume(text: str, source: str = "manual paste") -> Profile:
    if not text.strip() or len(text) > 200000:
        raise ValueError("Resume must contain 1–200000 characters")
    # N12: blank-line filtering used to renumber evidence. Original coordinates
    # are preserved here and joined spans extend the recorded range, so every
    # fact resolves against the archived source document.
    original = [(n, line) for n, line in enumerate(text.splitlines(), start=1) if line.strip()]
    spans: dict[int, list[int]] = {}
    raw_first = original[0][1]
    name = re.sub(r"^[\s#*]+", "", raw_first).strip()
    facts, warnings, records = [], [], []
    category, parent_id = "other", None
    previous_bullet = False
    for ordinal, (number, raw) in enumerate(original[1:]):
        bullet = bool(re.match(r"^\s*(?:[-*•] |•)", raw))
        line = re.sub(r"^\s*(?:#{1,6}\s+|[-*•]\s*)", "", raw).strip()
        line = re.sub(r"[ \t]+", " ", line)
        heading = line.casefold().rstrip(":")
        if heading in CATEGORIES:
            category, parent_id, previous_bullet = CATEGORIES[heading], None, False
            continue
        if (
            line.isupper()
            and " " in line
            and category != "skill"
            and len(line) < 65
            and not bullet
            and not line.startswith(("http", "mailto:"))
        ):
            warnings.append(f"Unrecognized section near source line {number}; check classification")
            category, parent_id, previous_bullet = "other", None, False
        # N10: an indented ALL-CAPS short line is an employer heading, never a
        # wrap; merging it changed the parent of the prior achievement.
        heading_like = line.isupper() and len(line) < 65
        # Indented continuation of a bullet, or a wrapped named skill group.
        continuation = (
            not bullet
            and facts
            and not heading_like
            and (
                (previous_bullet and raw[:1].isspace())
                or (category == "skill" and ":" not in line and ":" in facts[-1].text)
            )
        )
        if continuation:
            facts[-1].text += " " + line
            spans[len(facts) - 1].append(number)
            continue
        kind = category
        if contact_uri_display(line) is not None:
            kind = "contact"
        elif line.casefold().startswith(("https://", "http://")):
            kind = "link"
        elif category == "other" and ("@" in line or is_standalone_contact(line)):
            kind = "contact"
        fact = Fact(
            category=kind,
            text=line,
            source="resume-derived",
            source_ref=f"{source}:line {number}",
            parent_id=parent_id if bullet else None,
        )
        facts.append(fact)
        spans[len(facts) - 1] = [number]
        # G01: conservative typed records derived from dated employer headings.
        # They are review metadata with validation; facts remain the evidence.
        match = _RANGE_RE.search(line)
        if not bullet and kind in {"experience", "education"} and match:
            arch = line[: match.start()].strip(" ,;-–—|")
            employer = None
            title = arch
            for dash in (" — ", " – ", " | ", " - "):
                left, sep, right = arch.partition(dash)
                if sep and len(left.strip()) >= 2 and right.strip(" ,;-|"):
                    employer = left.strip()
                    title = right.strip(" ,;-|")
                    break
            raw_end = match.group(2)
            record = EmploymentRecord(
                kind="employment" if kind == "experience" else "education",
                title=title,
                employer=employer,
                start=match.group(1),
                end=raw_end,
                source_ref=f"{source}:line {number}",
                fact_ids=[fact.id],
            )
            if (
                match.group(1).isdigit()
                and raw_end.isdigit()
                and int(raw_end) < int(match.group(1))
            ):
                warnings.append(
                    f"Reversed date range at source line {number}: {match.group(1)}–{raw_end};"
                    " check chronology"
                )
            for prior in records:
                if prior.kind != record.kind:
                    continue
                if not all(
                    value and value.isdigit()
                    for value in (prior.start, prior.end, record.start, record.end)
                ):
                    continue
                prior_range = (int(prior.start), int(prior.end))
                current = (int(record.start), int(record.end))
                if prior_range == current:
                    warnings.append(
                        f"Dated record at source line {number} repeats "
                        f"{prior.start}–{prior.end}; check for duplicated entries"
                    )
                elif min(prior_range[1], current[1]) >= max(prior_range[0], current[0]):
                    warnings.append(
                        f"Employment ranges overlap at source line {number} "
                        f"({prior.start}–{prior.end} and {record.start}–{record.end});"
                        " check chronology"
                    )
            records.append(record)
        # A standalone heading followed by bullets supplies their context.
        if not bullet and category in {"experience", "project"}:
            parent_id = fact.id
        previous_bullet = bullet
    for index, fact in enumerate(facts):
        span = spans.get(index) or [None]
        if len(span) > 1:
            fact.source_ref = f"{source}:lines {span[0]}-{span[-1]}"
    document = SourceDocument(
        label=source,
        sha256=hashlib.sha256(text.encode()).hexdigest(),
        line_count=len(text.splitlines()),
    )
    return Profile(
        name=name, facts=facts, import_warnings=warnings, records=records, sources=[document]
    )


def approve(profile: Profile, ids: list[str]) -> Profile:
    known = {f.id for f in profile.facts}
    if set(ids) - known:
        raise ValueError("Unknown fact IDs; inspect profile show")
    copy = profile.model_copy(deep=True)
    for fact in copy.facts:
        if fact.id in ids:
            fact.approved = True
            fact.approved_at = now()
    by_id = {f.id: f for f in copy.facts}
    for fact in copy.facts:
        if fact.id not in ids:
            continue
        parent_id = fact.parent_id
        while parent_id is not None:
            parent = by_id[parent_id]
            if not parent.approved:
                raise ValueError(
                    f"Approve parent fact {parent.id} before approving its child {fact.id}"
                )
            parent_id = parent.parent_id
    return copy


def revoke(profile: Profile, ids: list[str]) -> Profile:
    """Revoke the selected facts and every descendant that depends on them."""
    known = {f.id for f in profile.facts}
    if set(ids) - known:
        raise ValueError("Unknown fact IDs; inspect profile show")
    copy = profile.model_copy(deep=True)
    children: dict[str | None, list[str]] = {}
    for fact in copy.facts:
        children.setdefault(fact.parent_id, []).append(fact.id)
    revoked = set(ids)
    pending = list(ids)
    while pending:
        for child_id in children.get(pending.pop(), []):
            if child_id not in revoked:
                revoked.add(child_id)
                pending.append(child_id)
    # Neutralize dependent approvals first: assignment-triggered
    # revalidation would reject transient states where an entry is approved
    # while its fact is already unapproved.
    for entry in copy.mappings:
        entry.approved = False
    for entry in copy.paraphrases:
        entry.approved = False
    for fact in copy.facts:
        if fact.id in revoked:
            fact.approved, fact.approved_at = False, None
    return copy


def _ancestor_fact_ids(profile: Profile, fact_id: str) -> list[str]:
    by_id = {f.id: f for f in profile.facts}
    chain: list[str] = []
    parent_id = by_id[fact_id].parent_id
    while parent_id is not None:
        chain.append(parent_id)
        parent_id = by_id[parent_id].parent_id
    return chain


def _validate_paraphrase(source_text: str, paraphrase: str) -> None:
    """Deterministic G07 guards; semantic soundness stays with human review."""
    import unicodedata

    paraphrase = unicodedata.normalize("NFC", paraphrase)
    if not paraphrase.strip() or len(paraphrase) > 4 * len(source_text) + 160:
        raise ValueError("Paraphrase must be a reasonable length")
    if any(unicodedata.category(char) in {"Cc", "Cf"} for char in paraphrase):
        raise ValueError("Paraphrase must not contain control characters")
    numeric = re.findall(r"\d+(?:\.\d+)?", source_text)
    numeric_paraphrase = re.findall(r"\d+(?:\.\d+)?", paraphrase)
    if sorted(numeric) != sorted(numeric_paraphrase):
        raise ValueError(
            "Paraphrase changes numbers; quote the source facts or update them via "
            "the correction flow instead"
        )


def load_correction(current: Profile | None, incoming: Profile) -> Profile:
    """Imported JSON cannot grant approval; changed facts lose earlier approvals."""
    previous = {f.id: f for f in current.facts} if current else {}
    # Neutralize dependency approvals first so each fact reassignment (which
    # revalidates the whole model) never observes an approved entry under an
    # unapproved fact.
    for entry in incoming.mappings:
        entry.approved = False
    for entry in incoming.paraphrases:
        entry.approved = False
    for fact in incoming.facts:
        old = previous.get(fact.id)
        unchanged = old and all(
            getattr(old, key) == getattr(fact, key)
            for key in ("text", "category", "source", "source_ref", "tags", "parent_id")
        )
        fact.approved = bool(unchanged and old.approved)
        fact.approved_at = old.approved_at if fact.approved else None
    by_id = {f.id: f for f in incoming.facts}
    for fact in incoming.facts:
        parent_id = fact.parent_id
        while parent_id:
            parent = by_id[parent_id]
            if not parent.approved:
                fact.approved, fact.approved_at = False, None
                break
            parent_id = parent.parent_id

    def paraphrase_state_holds(entry) -> bool:
        fact = by_id.get(entry.fact_id)
        if fact is None or not fact.approved:
            return False
        old = previous.get(entry.fact_id)
        if old is None or not old.approved or old.text != fact.text:
            return False
        _validate_paraphrase(fact.text, entry.text)
        return True

    def mapping_state_holds(entry) -> bool:
        fact = by_id.get(entry.fact_id)
        if fact is None or not fact.approved:
            return False
        old = previous.get(entry.fact_id)
        return old is not None and old.approved and old.text == fact.text

    merged = []
    for entry in incoming.paraphrases:
        old_entry = next(
            (p for p in (current.paraphrases if current else []) if p.id == entry.id), None
        )
        merged.append(
            entry.model_copy(
                update={
                    "approved": bool(
                        old_entry and old_entry.approved and paraphrase_state_holds(entry)
                    )
                }
            )
        )
    incoming.paraphrases = merged
    merged = []
    for entry in incoming.mappings:
        old_entry = next(
            (m for m in (current.mappings if current else []) if m.id == entry.id), None
        )
        merged.append(
            entry.model_copy(
                update={
                    "approved": bool(
                        old_entry and old_entry.approved and mapping_state_holds(entry)
                    )
                }
            )
        )
    incoming.mappings = merged
    return incoming


def add_mapping(
    profile: Profile,
    requirement: str,
    fact_id: str,
    support: str = "full",
    rationale: str = "",
) -> Profile:
    """Register an unapproved reviewed mapping to an approved fact."""
    known = {f.id: f for f in profile.facts}
    fact = known.get(fact_id)
    if fact is None:
        raise ValueError("Unknown fact ID; inspect profile show")
    if not fact.approved:
        raise ValueError("Approve the fact before reviewing mappings")
    if support not in {"full", "partial"}:
        raise ValueError("Mapping support must be full or partial")
    if not requirement.strip():
        raise ValueError("Mapped requirement must not be empty")
    if any(
        entry.requirement.casefold() == requirement.strip().casefold() and entry.fact_id == fact_id
        for entry in profile.mappings
    ):
        raise ValueError("An equivalent mapping already exists")
    copy = profile.model_copy(deep=True)
    copy.mappings.append(
        RequirementMapping(
            requirement=requirement.strip(),
            fact_id=fact_id,
            support=support,
            rationale=rationale,
            approved=False,
        )
    )
    return copy


def approve_mapping(profile: Profile, entry_id: str) -> Profile:
    copy = profile.model_copy(deep=True)
    entry = next((m for m in copy.mappings if m.id == entry_id), None)
    if entry is None:
        raise ValueError("Unknown mapping entry")
    fact = next(f for f in copy.facts if f.id == entry.fact_id)
    if not fact.approved:
        raise ValueError("Approval of a revoked fact cannot restore its mapping")
    entry.approved = True
    return copy


def add_paraphrase(profile: Profile, fact_id: str, paraphrase: str, rationale: str = "") -> Profile:
    """Register an unapproved, guard-checked paraphrase of an approved fact."""
    known = {f.id: f for f in profile.facts}
    fact = known.get(fact_id)
    if fact is None:
        raise ValueError("Unknown fact ID; inspect profile show")
    if not fact.approved:
        raise ValueError("Approve the fact before paraphrasing them")
    _validate_paraphrase(fact.text, paraphrase)
    copy = profile.model_copy(deep=True)
    copy.paraphrases.append(
        ClaimParaphrase(fact_id=fact_id, text=paraphrase.strip(), rationale=rationale)
    )
    return copy


def approve_paraphrase(profile: Profile, entry_id: str) -> Profile:
    copy = profile.model_copy(deep=True)
    entry = next((p for p in copy.paraphrases if p.id == entry_id), None)
    if entry is None:
        raise ValueError("Unknown paraphrase entry")
    fact = next(f for f in copy.facts if f.id == entry.fact_id)
    _validate_paraphrase(fact.text, entry.text)
    if not fact.approved:
        raise ValueError("Approval of a revoked fact cannot restore its paraphrase")
    entry.approved = True
    return copy
