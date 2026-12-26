"""Provider-independent posting normalization and a public Greenhouse connector."""

from __future__ import annotations

import hashlib
import html
import json
import logging
import math
import re
from collections.abc import Callable
from typing import Protocol
from urllib.parse import parse_qs, unquote, urlencode, urlsplit, urlunsplit

from bs4 import BeautifulSoup, Comment, Tag

from careerkit.freehire_links import LISTING_PREFIX, listing_url, posting_links
from careerkit.models import Job
from careerkit.security import (
    BOARD_RATE_GATE,
    FetchError,
    clean_text,
    content_warnings,
    safe_fetch,
)


class JobProvider(Protocol):
    def search(self, board: str) -> list[Job]: ...


def _board_rows(rows: object, normalize: Callable[[dict], Job | None], source: str) -> list[Job]:
    if not isinstance(rows, list):
        raise FetchError(f"Invalid {source} posting list; use manual import")
    valid = []
    for row in rows:
        try:
            job = normalize(row) if isinstance(row, dict) else None
        except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
            job = None
        if job is not None:
            valid.append(job)
    skipped = len(rows) - len(valid)
    if skipped:
        message = f"{source} skipped {skipped} of {len(rows)} malformed postings"
        if not valid:
            raise FetchError(f"{message}; use manual import")
        logging.getLogger(__name__).warning(message)
    return valid


_HIDDEN_STYLE = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden", re.I)
_HIDDEN_CLASS = re.compile(
    r"(?:^|\s)(?:sr-only|visually-hidden|visuallyhidden|screen-reader-only|offscreen)(?:\s|$)",
    re.I,
)
_HTML_MARKUP = re.compile(
    r"</?(?:html|body|h[1-6]|p|div|ul|ol|li|br|span|strong|script|style|iframe|table)\b",
    re.I,
)
_MAX_POSTING_CHARS = 200_000


def _hidden_node(node) -> bool:
    """Text hidden from a human reader is never trusted posting content."""
    if node.has_attr("hidden"):
        return True
    if str(node.get("aria-hidden", "")).strip().casefold() == "true":
        return True
    if _HIDDEN_STYLE.search(str(node.get("style", ""))):
        return True
    classes = node.get("class", [])
    if isinstance(classes, str):
        classes = [classes]
    return bool(_HIDDEN_CLASS.search(" ".join(classes)))


def _posting_markup(value: str) -> str:
    # Greenhouse can encode the complete HTML fragment in the JSON string.
    # Literal HTML may contain escaped examples; leave their interpretation to the parser.
    if "&" in value and not _HTML_MARKUP.search(value):
        decoded = html.unescape(value)
        if _HTML_MARKUP.search(decoded):
            return decoded
    return value


def _visible_soup(markup: str) -> BeautifulSoup:
    soup = BeautifulSoup(markup, "html.parser")
    # Descendants first: decompose() clears the attributes of an entire subtree.
    for node in reversed(soup.find_all(True)):
        if node.name in {"script", "style", "iframe", "object", "noscript"} or _hidden_node(node):
            node.decompose()
    return soup


def plain_text(value: str) -> str:
    soup = _visible_soup(_posting_markup(value))
    # Keep inline spans in their sentence; mark structural boundaries explicitly.
    for node in soup.find_all("li"):
        node.insert_before("\n- ")
        node.insert_after("\n")
    for node in soup.find_all(["p", "div", "h1", "h2", "h3", "h4", "br", "ul", "ol"]):
        node.insert_before("\n")
        node.insert_after("\n")
    return clean_text(soup.get_text()).strip()


def _items(value: str) -> list[str]:
    # Compact manual keyword lists are supported; prose qualifiers/alternatives
    # must stay together rather than becoming invented independent requirements.
    if re.search(
        r"\b(?:required|preferred|experience|years?|with|or|and|not|must|ability)\b", value, re.I
    ):
        return [value.strip(" -*\t")] if value.strip(" -*\t") else []
    return [part.strip(" -*\t") for part in re.split(r"[,;\n]", value) if part.strip(" -*\t")]


# --- Structural helpers (F04/F12/F13/F05) ---

_HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}

_POLICY_RE = re.compile(
    r"^\s*(?:"
    r"we are an? equal[- ]opportunity|"
    r".{1,60} (?:is|are) an? equal[- ]opportunity|"
    r"equal[- ]opportunity|"
    r"equal[- ]employment|"
    r"\beeo\b|"
    r"privacy (?:policy|notice)|"
    r"recruitment fraud|"
    r"please (?:note|review).{0,80}privacy|"
    r"we (?:do not|don't) discriminate|"
    r"work (?:from|in) (?:the )?office policy|"
    r"all (?:qualified )?(?:applicants|applications).{0,80}(?:regard|consideration)|"
    r"all hiring decisions.{0,80}without regard|"
    r"we (?:are|remain) committed to.{0,80}(?:diversity|inclusion|equit)|"
    r"we (?:value|strive for|promote).{0,40}(?:diversity|inclusion)|"
    r"diversity[, ]*(?:equity|and inclusion)|"
    r"affirmative action|"
    r"we (?:offer|provide) (?:a )?(?:competitive )?benefits|"
    r"benefits (?:include|we offer)"
    r")",
    re.I,
)

_DUTY_RE = re.compile(
    r"^\s*(?:you will\b|you'll\b|in this role,?\s+you will\b"
    r"|in this position,?\s+you will\b|responsible for\b"
    r"|your responsibilities\b)",
    re.I,
)

_OTHER_HEADINGS = {
    "benefits",
    "benefits and perks",
    "perks",
    "what we offer",
    "about us",
    "about the company",
    "company",
    "our company",
    "team",
    "our team",
    "about the team",
    "team culture",
    "culture",
    "values",
    "our values",
    "pay transparency",
    "compensation",
    "salary",
    "compensation and benefits",
    "why join us",
    "why work with us",
    "about",
    "who we are",
    "what we do",
    "life at",
    "environment",
}

_TECH_SUBSECTIONS = {
    "languages and frameworks",
    "datastores",
    "messaging and api contracts",
    "identity and access",
    "infrastructure and delivery",
    "observability",
}

_LOCATION_PATTERNS = [
    re.compile(r"\blocation\s*:\s*([^\n]+)", re.I),
    re.compile(r"\bremote\s+within\s+(?:the\s+)?([A-Z][A-Za-z][A-Za-z .,&-]{0,40})"),
    re.compile(r"\bremote\s+in\s+(?:the\s+)?([A-Z][A-Za-z][A-Za-z .,&-]{0,40})"),
    re.compile(r"\bmust\s+be\s+(?:based|located)\s+in\s+([A-Z][A-Za-z][A-Za-z .,&-]{0,40})", re.I),
    re.compile(r"\bmust\s+reside\s+in\s+([A-Z][A-Za-z][A-Za-z .,&-]{0,40})"),
    re.compile(r"\bmust\s+be\s+located\s+in\s+([A-Z][A-Za-z][A-Za-z .,&-]{0,40})", re.I),
    re.compile(r"\bbased\s+in\s+(?:the\s+)?([A-Z][A-Za-z][A-Za-z .,&-]{0,40})", re.I),
    re.compile(r"\blocated\s+in\s+(?:the\s+)?([A-Z][A-Za-z][A-Za-z .,&-]{0,40})", re.I),
    re.compile(r"\breside\s+in\s+([A-Za-z][A-Za-z .,&-]{0,40})", re.I),
    re.compile(
        r"\bauthorized\s+to\s+work\s+in\s+(?:the\s+)?([A-Z][A-Za-z][A-Za-z .,&-]{0,40})", re.I
    ),
    re.compile(
        r"\beligible\s+to\s+work\s+in\s+(?:the\s+)?([A-Z][A-Za-z][A-Za-z .,&-]{0,40})", re.I
    ),
    re.compile(
        r"\bwork\s+authorization\s+(?:in|for)\s+(?:the\s+)?([A-Z][A-Za-z][A-Za-z .,&-]{0,40})",
        re.I,
    ),
]


def _is_policy(text: str) -> bool:
    return bool(_POLICY_RE.search(text.lstrip("-* ")))


def _normalize_heading(text: str) -> str:
    return text.lower().replace("’", "'").rstrip(":?.… ")


def _is_other_heading(text: str) -> bool:
    return _normalize_heading(text) in _OTHER_HEADINGS


def _looks_like_heading(text: str) -> bool:
    t = text.strip()
    if not t or len(t) > 60:
        return False
    if t.endswith((".", "!", "?", ",", ";")):
        return False
    words = t.split()
    if len(words) > 6:
        return False
    titled = sum(1 for w in words if w[:1].isupper() or w.isupper())
    return titled >= max(1, len(words) // 2)


def _is_candidate_unknown_heading(text: str) -> bool:
    t = text.strip()
    if not t or len(t) > 60:
        return False
    if t.endswith((".", "!", "?", ",", ";", ":")):
        return False
    words = t.split()
    if len(words) < 2 or len(words) > 6:
        return False
    titled = sum(1 for w in words if w[:1].isupper() or w.isupper())
    if titled < len(words) // 2 + 1:
        return False
    return True


def _html_blocks(value: str) -> list[tuple[str, str]]:
    soup = _visible_soup(value)
    blocks: list[tuple[str, str]] = []
    tags = list(_HEADING_TAGS | {"p", "li", "div"})
    for node in soup.find_all(tags):
        if node.name == "div" and node.find(list(_HEADING_TAGS | {"p", "li"})):
            continue
        raw_text = node.get_text(" ", strip=True)
        text = clean_text(raw_text).strip()
        if not text:
            continue
        if node.name in _HEADING_TAGS:
            blocks.append(("heading", text))
        elif node.name == "li":
            blocks.append(("bullet", text))
        else:
            blocks.append(("paragraph", text))
    return blocks


_BULLET_CONNECTORS = (" and", " or", " with", " of", " to", " for", " as", " in", " on", " at", ",")


def _merge_bullet_continuations(
    pairs: list[tuple[str, bool]],
) -> list[str]:
    merged: list[str] = []
    for line, indented in pairs:
        if line.startswith(("- ", "* ")):
            content = line[2:].strip()
            prev = merged[-1] if merged else ""
            # A wrap pasted across viewers can restart the list marker. When the
            # previous bullet still ends in a connector (e.g. "and"), it is an
            # incomplete qualification, so the content continues it. Real new
            # bullets do not dangle after "and", "with" or a trailing comma.
            if (
                prev.startswith(("- ", "* "))
                and prev.rstrip().lower().endswith(_BULLET_CONNECTORS)
                and content
                and not _is_other_heading(content)
                and not _is_policy(content)
                and not (_looks_like_heading(content) and not content.endswith("."))
            ):
                merged[-1] = prev + " " + content
                continue
            merged.append(line)
            continue
        if merged and merged[-1].startswith(("- ", "* ")):
            prev = merged[-1]
            is_continuation = False
            if indented:
                is_continuation = True
            elif (
                prev.rstrip()
                .lower()
                .endswith(
                    (
                        " and",
                        " or",
                        ",",
                        " with",
                        " in",
                        " of",
                        " to",
                        " for",
                        " as",
                        " on",
                        " at",
                        " the",
                        " a",
                    )
                )
            ):
                is_continuation = True
            elif line and line[0].islower():
                is_continuation = True
            # Guard: headings should not be merged into bullets.
            if is_continuation and _is_other_heading(line):
                is_continuation = False
            if is_continuation and _is_policy(line):
                is_continuation = False
            if is_continuation and _looks_like_heading(line) and not line.endswith("."):
                # A title line is a new (unknown) heading, not a wrap.
                if _is_candidate_unknown_heading(line):
                    is_continuation = False
            if is_continuation:
                merged[-1] = prev + " " + line
                continue
        merged.append(line)
    return merged


def _clean_place(place: str) -> str:
    p = place.strip(" .,:;")
    p = re.sub(r"\s+only$", "", p, flags=re.I)
    p = p.strip(" .,:;")
    return p


def _body_location_claims(text: str) -> list[tuple[str, str]]:
    claims: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        for pattern in _LOCATION_PATTERNS:
            for match in pattern.finditer(stripped):
                place = _clean_place(match.group(1))
                if not place or len(place) < 2:
                    continue
                # Skip vague places starting with lowercase 'a ' etc already filtered by [A-Z].
                key = (stripped, place)
                if key not in seen:
                    seen.add(key)
                    claims.append((stripped, place))
    return claims


def _is_bare_remote(value: str) -> bool:
    return value.casefold().strip() == "remote"


def _is_global_location(value: str) -> bool:
    v = re.sub(r"\s+", " ", value.strip().casefold())
    if v in {"global remote", "global - remote", "global-remote", "worldwide", "global"}:
        return True
    return "global" in v or "worldwide" in v


def _locations_conflict(metadata: str, place: str) -> bool:
    m = re.sub(r"\s+", " ", metadata.strip().casefold())
    p = _clean_place(place).casefold()
    p = re.sub(r"\s+", " ", p)
    if not m or not p:
        return False
    if _is_bare_remote(metadata):
        return False
    if _is_global_location(metadata) and re.fullmatch(
        r"(?:we have )?remote [a-z -]{0,80}roles in every time zone", p
    ):
        return False
    if m in p or p in m:
        return False
    # An optional administrative region can sit between identical city and country.
    m_parts = [part.strip() for part in m.split(",")]
    p_parts = [part.strip() for part in p.split(",")]
    shorter, longer = sorted((m_parts, p_parts), key=len)
    if len(shorter) == 2 and len(longer) == 3 and shorter == [longer[0], longer[-1]]:
        return False
    if _is_global_location(metadata) and p not in m and m not in p:
        return True
    return True


def parse_job(text: str, title: str | None = None, company: str = "Unknown") -> Job:
    """Conservative structured labels; no inferred qualifications or salary figures."""
    if len(text) > _MAX_POSTING_CHARS:
        raise ValueError("Posting exceeds 200,000 characters")
    text = _posting_markup(text)
    original = text
    is_html = bool(_HTML_MARKUP.search(text))
    plain = plain_text(text) if is_html else clean_text(text)
    lines = [line.strip().lstrip("# ") for line in plain.splitlines() if line.strip()]
    if not lines:
        raise ValueError("Posting is empty")
    data: dict = {
        "title": title or lines[0][:500],
        "company": company,
        "description": plain,
        "warnings": content_warnings(original),
    }
    aliases = {
        "required": "required",
        "required skills": "required",
        "requirements": "required",
        "preferred": "preferred",
        "preferred skills": "preferred",
        "responsibilities": "responsibilities",
    }
    aliases.update(
        {
            "qualifications": "required",
            "minimum qualifications": "required",
            "required technical skills": "required",
            "mandatory skills": "required",
            "mandatory technical skills": "required",
            "must have technical requirements": "required",
            "experience & qualifications": "required",
            "experience and qualifications": "required",
            "nice to have skills": "preferred",
            "preferred qualifications & certifications": "preferred",
            "key requirements": "required",
            "key skill requirements": "required",
            "eligibility and required skills": "required",
            "must-haves": "required",
            "who you are": "required",
            "what you bring": "required",
            "what you'll bring": "required",
            "core skills needed": "required",
            "knowledge, skills, and/or abilities required": "required",
            "what we're looking for": "required",
            "what we're looking for (minimum qualifications)": "required",
            "education & experience": "required",
            "preferred qualifications": "preferred",
            "highly desired": "preferred",
            "desired qualifications": "preferred",
            "nice to have": "preferred",
            "nice to haves": "preferred",
            "good to have": "preferred",
            "helpful experience": "preferred",
            "added advantage": "preferred",
            "even better": "preferred",
            "bonus points": "preferred",
            "top-tier candidates will have": "preferred",
            "what will make you stand out (preferred qualifications)": "preferred",
            "key responsibilities": "responsibilities",
            "essential duties & responsibilities": "responsibilities",
            "key responsibilities and deliverables": "responsibilities",
            "what you'll do": "responsibilities",
            "what you will do": "responsibilities",
            "what you will be doing": "responsibilities",
            "what you'll be doing": "responsibilities",
            "what you'll own": "responsibilities",
            "what you will own": "responsibilities",
            "what you will be responsible for": "responsibilities",
            "your responsibilities": "responsibilities",
            "role responsibilities": "responsibilities",
            "job duties": "responsibilities",
            "duties and responsibilities": "responsibilities",
            "key duties": "responsibilities",
            "in this role you will": "responsibilities",
            "what you'll do (role expectations)": "responsibilities",
        }
    )

    def add_item(section: str, value: str):
        if not value:
            return
        normalized = value.lower().replace("’", "'")
        # Recognize explicit optional wording only. Mixed clauses are not safe
        # to promote or split automatically; preserve the original for review.
        if section in {"required", "preferred"}:
            if _DUTY_RE.search(value):
                data["warnings"].append(
                    "Duty language under requirements needs review; review source: " + value
                )
                return
            positive = re.sub(r"\bnot\s+(?:strictly\s+)?required\b", "", normalized)
            optional = bool(
                re.search(
                    r"\b(?:preferred|preferable|desirable|desired)\b|nice[- ]to[- ]have|a plus\b",
                    normalized,
                )
            )
            negated_optional = bool(
                re.search(r"\bnot\s+(?:preferred|preferable|desirable|desired)\b", normalized)
            )
            mandatory = bool(re.search(r"\brequired\b|\bmust\b|\bmandatory\b", positive))
            scoped_optional = bool(
                re.search(
                    r"\([^)]*\b(?:preferred|preferable|desirable|desired)\b[^)]*\)", normalized
                )
            )
            if (optional and mandatory) or negated_optional or scoped_optional:
                data["warnings"].append("Mixed qualification modality needs review: " + value)
                return
            if optional:
                section = "preferred"
            elif re.search(r"\bnot\s+(?:strictly\s+)?required\b", normalized):
                data["warnings"].append("Nonmandatory qualification needs review: " + value)
                return
        data.setdefault(section, []).append(value)

    def _join_paragraph_requirement(section: str, line: str) -> bool:
        """Retain a plain paragraph line in a requirements section, never drop it.

        A previous item lacking sentence-final punctuation is an incomplete
        qualification, so the line continues it. Otherwise a short heading-free
        line becomes its own requirement item (unbulleted lists are common in
        raw postings). Anything else becomes an explicit unresolved warning.
        """
        items = data.get(section)
        stripped = line.strip()
        if not stripped:
            return False
        if _looks_like_heading(line) or _is_other_heading(line):
            return False
        if items:
            prev = items[-1].rstrip()
            incomplete = prev.lower().endswith(_BULLET_CONNECTORS) or (
                len(prev) > 40 and not prev.endswith((".", "!", "?"))
            )
            if incomplete:
                data[section][-1] = prev + " " + stripped
                return True
        if len(stripped) <= 60:
            data.setdefault(section, []).append(stripped)
            return True
        data["warnings"].append(
            "Unclassified paragraph after requirements; review source: " + stripped
        )
        return True

    def handle_colon_block(
        block_text: str, section: str | None, allow_intro: bool
    ) -> tuple[str | None, bool, bool]:
        """Handle a 'Key: value' block. Returns (new_section, allow_intro, consumed)."""
        match = re.match(r"^([A-Za-z &()/-]+):\s*(.*)$", block_text)
        if not match:
            return section, allow_intro, False
        key, value = match.group(1).lower().strip(), match.group(2).strip()
        previous_section = section
        colon_section = aliases.get(key)
        # Mimic original that section is overwritten by alias lookup.
        if colon_section:
            for item in _items(value):
                add_item(colon_section, item)
            return colon_section, (not bool(value)), True
        if key in ("title", "company", "location", "seniority", "industry") and value:
            # A hostile or malformed posting can carry an absurdly long
            # metadata line; it must be ignored, never crash the import.
            cleaned = " ".join(str(value).split())
            limit = {"title": 200, "company": 120, "location": 120, "seniority": 60}.get(key, 80)
            if len(cleaned) > limit:
                data["warnings"].append(
                    f"Ignored an over-long '{key}' metadata line in the posting source"
                )
            elif key != "title" or title is None:
                data[key] = cleaned
            # Metadata line should terminate detail section unless it was a
            # long labeled paragraph (handled below via restoration).
        elif key in ("arrangement", "work arrangement", "remote"):
            low = value.lower()
            if low in ("remote", "hybrid", "onsite"):
                data["arrangement"] = low
        elif key == "salary":
            salary = re.fullmatch(
                r"([A-Z]{3})\s+(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)/(year|month|hour)",
                value,
            )
            if salary:
                data.update(
                    currency=salary[1],
                    salary_min=float(salary[2]),
                    salary_max=float(salary[3]),
                    salary_period=salary[4],
                )
        if previous_section:
            if (
                value
                and len(block_text) > 100
                and key
                not in (
                    "title",
                    "company",
                    "location",
                    "seniority",
                    "industry",
                    "salary",
                    "arrangement",
                    "work arrangement",
                    "remote",
                )
            ):
                add_item(previous_section, block_text)
                return previous_section, False, True
            if key in _TECH_SUBSECTIONS:
                return previous_section, allow_intro, True
        # Colon label with no section terminates.
        return None, False, True

    # --- HTML structure-aware path ---
    html_blocks = _html_blocks(text) if is_html else None
    if html_blocks:
        section = None
        allow_intro = False
        seen_bullet = False
        unknown_heading = None
        for kind, block_text in html_blocks:
            if _is_policy(block_text):
                section = None
                allow_intro = False
                unknown_heading = "Policy section"
                continue
            if kind == "heading":
                heading = _normalize_heading(block_text)
                heading_section = aliases.get(heading)
                if not heading_section and re.fullmatch(r"our [a-z /&-]+ typically have", heading):
                    heading_section = "required"
                if heading_section:
                    section = heading_section
                    allow_intro = True
                    seen_bullet = False
                    unknown_heading = None
                elif _is_other_heading(block_text):
                    section = None
                    allow_intro = False
                    seen_bullet = False
                    unknown_heading = None
                else:
                    section = None
                    allow_intro = False
                    seen_bullet = False
                    unknown_heading = block_text
                continue
            if kind == "bullet":
                if section:
                    add_item(section, block_text)
                    allow_intro = False
                    seen_bullet = True
                elif unknown_heading:
                    data["warnings"].append(
                        f"Unclassified section '{unknown_heading}' needs review; "
                        f"items not treated as requirements: {block_text}"
                    )
                continue
            # Paragraph blocks from HTML preserve structure; segment first.
            heading = _normalize_heading(block_text)
            heading_section = aliases.get(heading)
            if heading_section:
                section = heading_section
                allow_intro = True
                seen_bullet = False
                unknown_heading = None
                continue
            if _is_other_heading(block_text):
                section = None
                allow_intro = False
                seen_bullet = False
                unknown_heading = None
                continue
            # Colon labels inside paragraphs (e.g. "Required: Python, SQL").
            colon_section, colon_allow, consumed = handle_colon_block(
                block_text, section, allow_intro
            )
            if consumed:
                # Distinguish true label from a long duty/qualification
                # sentence ending with ':' handled inside restored path.
                # If handle returned previous_section with a long line it
                # already added the item.
                if colon_section != section:
                    seen_bullet = False
                section = colon_section
                allow_intro = colon_allow
                continue
            if section:
                # HTML paragraphs before first bullet are explicit members,
                # including short skill paragraphs. After a bullet list,
                # only responsibilities prose and strong qualification
                # intros remain in-section; other prose stays unknown.
                if not seen_bullet:
                    add_item(section, block_text)
                    allow_intro = False
                elif section == "responsibilities":
                    add_item(section, block_text)
                    allow_intro = False
                elif re.match(
                    r"^(?:Possess |[0-9]+[-–+]|Experience |Hands-on |Strong |Excellent |"
                    r"Ability |Familiarity |Prior experience |Good understanding )",
                    block_text,
                ):
                    add_item(section, block_text)
                    allow_intro = False
                else:
                    data["warnings"].append(
                        "Unclassified paragraph after requirements; review source: " + block_text
                    )
                    section = None
                    allow_intro = False
                    seen_bullet = False
            elif unknown_heading:
                data["warnings"].append(
                    f"Unclassified section '{unknown_heading}' needs review; "
                    f"paragraph not treated as requirement: {block_text}"
                )
            continue
    else:
        # Plain-text path: rejoin wrapped bullet continuations first.
        raw_pairs: list[tuple[str, bool]] = []
        for raw_line in plain.splitlines():
            if not raw_line.strip():
                continue
            raw_pairs.append((raw_line.strip().lstrip("# "), raw_line.startswith((" ", "\t"))))
        merged_lines = _merge_bullet_continuations(raw_pairs)
        section = None
        allow_intro = False
        unknown_heading = None
        for idx, line in enumerate(merged_lines):
            if _is_policy(line):
                section = None
                allow_intro = False
                unknown_heading = "Policy section"
                continue
            heading = line.lower().replace("’", "'").rstrip(":?.… ")
            heading_section = aliases.get(heading)
            if re.fullmatch(r"our [a-z /&-]+ typically have", heading):
                heading_section = "required"
            if heading_section:
                section = heading_section
                allow_intro = True
                unknown_heading = None
                continue
            if _is_other_heading(line):
                section = None
                allow_intro = False
                unknown_heading = None
                continue
            # Bullet structure wins over a colon inside its content.
            if section and line.startswith(("- ", "* ")):
                add_item(section, line[2:].strip())
                allow_intro = False
                continue
            if not section and line.startswith(("- ", "* ")):
                if unknown_heading:
                    data["warnings"].append(
                        f"Unclassified section '{unknown_heading}' needs review; "
                        f"items not treated as requirements: {line[2:].strip()}"
                    )
                continue
            # Candidate unknown heading before colon/paragraph handling.
            if _is_candidate_unknown_heading(line):
                nxt = merged_lines[idx + 1] if idx + 1 < len(merged_lines) else ""
                if nxt.startswith(("- ", "* ")):
                    section = None
                    allow_intro = False
                    unknown_heading = line
                    continue
            match = re.match(r"^([A-Za-z &()/-]+):\s*(.*)$", line)
            if match:
                consumed_section, consumed_allow, _ = handle_colon_block(line, section, allow_intro)
                section = consumed_section
                allow_intro = consumed_allow
                continue
            # Responsibilities paragraphs: short sentence paragraphs count.
            if section == "responsibilities":
                if _is_candidate_unknown_heading(line):
                    nxt = merged_lines[idx + 1] if idx + 1 < len(merged_lines) else ""
                    if nxt.startswith(("- ", "* ")):
                        section = None
                        allow_intro = False
                        unknown_heading = line
                        continue
                if line.endswith((".", "!", "?", ";", ",")) or len(line) > 20:
                    if not _looks_like_heading(line) or line.endswith((".", "!", "?")):
                        add_item(section, line)
                        allow_intro = False
                        continue
                if len(line) > 100 and line.endswith((".", ":")):
                    add_item(section, line)
                    allow_intro = False
                    continue
            if section and (
                (
                    (allow_intro or section == "responsibilities")
                    and len(line) > 100
                    and line.endswith((".", ":"))
                )
                or (
                    allow_intro
                    and re.search(
                        r"\b(?:preferred|preferable|desirable|desired|required)\b", line, re.I
                    )
                )
                or re.match(
                    r"^(?:Possess |[0-9]+[-–+]|Experience |Hands-on |Strong |Excellent |"
                    r"Ability |Familiarity |Prior experience |Good understanding )",
                    line,
                )
            ):
                add_item(section, line)
                allow_intro = False
            else:
                if _is_candidate_unknown_heading(line):
                    section = None
                    allow_intro = False
                    unknown_heading = line
                    continue
                if section:
                    if _join_paragraph_requirement(section, line):
                        continue
                    data["warnings"].append(
                        "Unclassified paragraph after requirements; review source: " + line
                    )
                    # Keep the section open: the next line may wrap the same
                    # requirement. Nothing is silently dropped, and
                    # heading/policy lines still terminate the section above.
                    continue
                section = None
                allow_intro = False
    # Preserve metadata vs body geography claims for manual posts.
    if data.get("location"):
        meta = str(data["location"])
        for claim_line, place in _body_location_claims(plain):
            if _locations_conflict(meta, place):
                data["warnings"].append(
                    f"Location conflict: metadata location '{meta}' differs from body "
                    f"location claim '{claim_line}'; eligibility unknown until resolved. "
                    "Source claims retained separately for review. Remote arrangement does "
                    "not establish eligible countries or work authorization."
                )
                data["warnings"].append(
                    f"Location claims retained for review: metadata '{meta}'; body '{claim_line}'."
                )
                data["location"] = None
                data["arrangement"] = "unknown"
                break
    if not data.get("required"):
        data["warnings"].append(
            "Requirements need review: add explicit required/preferred fields before ranking."
        )
    return Job(**data)


_LISTING_PAGES = {
    "",
    "career",
    "careers",
    "job",
    "jobs",
    "join-us",
    "join-our-team",
    "openings",
    "job-openings",
    "open-positions",
    "opportunities",
    "positions",
    "recruitment",
    "roles",
    "vacancies",
    "work-with-us",
}
_SECTION_LINKS = {
    "about",
    "apply",
    "application",
    "application-form",
    "apply-now",
    "apply_form",
    "benefits",
    "careers",
    "contact",
    "description",
    "details",
    "job-application",
    "jobs",
    "locations",
    "openings",
    "open-positions",
    "open-roles",
    "opportunities",
    "overview",
    "positions",
    "requirements",
    "responsibilities",
    "roles",
    "top",
}


def _listing_path(path: str) -> bool:
    leaf = path.rstrip("/").rsplit("/", 1)[-1].casefold()
    return re.sub(r"\.(?:html?|aspx?|php)$", "", leaf) in _LISTING_PAGES


def _clean_query(query: str) -> str:
    return urlencode(
        [
            (key, value)
            for key, values in sorted(parse_qs(query, keep_blank_values=True).items())
            if not key.startswith("utm_") and key != "gh_src"
            for value in sorted(values)
        ]
    )


def canonical_url(url: str) -> str:
    parts = urlsplit(url)
    host = (parts.hostname or "").lower().rstrip(".")
    if host in {"boards.greenhouse.io", "job-boards.greenhouse.io"}:
        match = re.fullmatch(r"/([A-Za-z0-9_-]+)/jobs/(\d+)/?", parts.path)
        if match:
            return f"https://boards.greenhouse.io/{match[1]}/jobs/{match[2]}"
    query = _clean_query(parts.query)
    # Hash-routed ATS sites and role anchors on a careers page can identify
    # different openings even though the server receives the same HTTP path.
    fragment = parts.fragment.partition(":~:")[0]
    if fragment.startswith(("/", "!/")):
        route, _, parameters = fragment.partition("?")
        parameters = _clean_query(parameters)
        fragment = route + ("?" + parameters if parameters else "")
    elif unquote(fragment).casefold() in _SECTION_LINKS or (
        not _listing_path(parts.path)
        and re.search(r"/(?:jobs?|positions?|postings?|openings?)/[^/]+/?$", parts.path, re.I)
    ):
        fragment = ""
    return urlunsplit(
        (parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), query, fragment)
    )


def posting_key(url: str, company: str | None, title: str | None) -> str:
    """Keep a shared careers page distinct by employer and role when it lacks a posting ID."""
    canonical = canonical_url(url)
    parts = urlsplit(canonical)
    if parts.fragment or parts.query or not _listing_path(parts.path) or not isinstance(title, str):
        return canonical
    employer = " ".join(company.casefold().split()) if isinstance(company, str) else ""
    return json.dumps(
        [canonical, employer, " ".join(title.casefold().split())], separators=(",", ":")
    )


def fingerprint(job: Job, *, legacy_url: bool = False) -> str:
    if job.source_url:
        value = (
            canonical_url(job.source_url).partition("#")[0]
            if legacy_url
            else posting_key(job.source_url, job.company, job.title)
        )
        if legacy_url and job.source.startswith("freehire:"):
            slug = job.source_url.removeprefix(LISTING_PREFIX)
            if listing_url(slug) == job.source_url:
                value = slug  # Previous FreeHire records indexed bare public slugs.
    else:
        value = "|".join(
            re.sub(r"\s+", " ", s).strip().casefold()
            for s in (job.title, job.company, job.location or "", job.description)
        )
    return hashlib.sha256(value.encode()).hexdigest()


def _board(board: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", board):
        raise ValueError("Use a Greenhouse board token (letters, digits, underscore, hyphen)")
    return board


def _greenhouse_job(raw: dict, board: str) -> Job:
    if (
        not isinstance(raw, dict)
        or not isinstance(raw.get("content"), str)
        or not isinstance(raw.get("title"), str)
    ):
        raise FetchError("Invalid posting fields; use manual import")
    # Preserve HTML heading/list structure for segmentation; description stays plain.
    raw_content = raw.get("content", "")
    description = plain_text(raw_content)
    if not description:
        raise FetchError("Source has no description; paste it manually")
    job = parse_job(
        raw_content,
        title=" ".join(plain_text(raw["title"]).split()),
        company=" ".join(plain_text(raw.get("company_name") or board).split()),
    )
    job.source = f"greenhouse:{board}"
    job.source_url = (
        raw.get("absolute_url") or f"https://boards.greenhouse.io/{board}/jobs/{raw['id']}"
    )
    location = (raw.get("location") or {}).get("name")
    metadata = plain_text(location) if location else None
    body_claims = _body_location_claims(job.description)
    # Parsed body label location (before overwrite) is also a body claim.
    if job.location and all(job.location != line for line, _ in body_claims):
        body_claims.append((str(job.location), str(job.location)))
    if metadata:
        conflict_line: str | None = None
        for line_claim, place in body_claims:
            if _locations_conflict(metadata, place):
                conflict_line = line_claim
                break
        if conflict_line is not None:
            job.warnings.append(
                f"Location conflict: metadata location '{metadata}' differs from body "
                f"location claim '{conflict_line}'; eligibility unknown until resolved. "
                "Source claims retained separately for review. Remote arrangement does "
                "not establish eligible countries or work authorization."
            )
            job.warnings.append(
                f"Location claims retained for review: metadata '{metadata}'; "
                f"body '{conflict_line}'."
            )
            job.location = None
            job.arrangement = "unknown"
        else:
            job.location = metadata
            # A location field explicitly 'Remote' supports arrangement; other wording is ambiguous.
            if job.location and job.location.casefold() == "remote":
                job.arrangement = "remote"
            if body_claims and _is_bare_remote(metadata):
                place_claim = body_claims[0][0]
                place = _clean_place(body_claims[0][1])
                if place and place.casefold() != "remote":
                    job.warnings.append(
                        f"Location claims retained separately: metadata '{metadata}' "
                        f"(arrangement) and body claim '{place_claim}' (eligible country/"
                        "location). Remote arrangement does not establish eligible countries "
                        "or work authorization; confirm separately."
                    )
        # Keep parse_job's intra-text conflict state: if it nulled location
        # above but we have no new conflict, restore metadata handling as above.
        if (
            job.location is None
            and conflict_line is None
            and "Location conflict" in " ".join(job.warnings)
        ):
            # parse_job nulled on intra-text conflict; keep unknown rather than
            # silently re-verifying metadata.
            job.location = None
            job.arrangement = "unknown"
    else:
        # No metadata: keep any parsed body label rather than erasing it.
        if job.location and job.location.casefold() == "remote":
            job.arrangement = "remote"
        if not job.location and body_claims:
            job.warnings.append(
                f"Body location claim needs review: {body_claims[0][0]}; eligibility "
                "unknown until resolved. Remote arrangement does not establish eligible "
                "countries or work authorization."
            )
    ranges = raw.get("pay_input_ranges") or []
    if len(ranges) == 1 and isinstance(ranges[0], dict) and ranges[0].get("currency_type"):
        # Greenhouse ranges may describe annual/hourly rates in text; don't assume a period.
        job.warnings.append(
            "Source includes compensation; confirm period and currency before recording salary."
        )
    job.warnings.extend(content_warnings(raw.get("content", ""))[1:])
    return job


class GreenhouseProvider:
    """Public GET endpoints only. Board token supplied by the user; no submissions."""

    def search_index(self, board: str, role: str, limit: int) -> list[Job]:
        """Read a lightweight board index and hydrate only title matches within budget."""
        board = _board(board)
        if not role.strip() or not 1 <= limit <= 20:
            raise ValueError("Index search requires a role and a detail budget from 1 to 20")
        base = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs"
        BOARD_RATE_GATE.wait()
        try:
            rows = json.loads(safe_fetch(base).text)["jobs"]
        except (TypeError, KeyError, json.JSONDecodeError) as exc:
            raise FetchError("Invalid Greenhouse job index") from exc
        if not isinstance(rows, list):
            raise FetchError("Invalid Greenhouse job index")
        selected = []
        for row in rows:
            if (
                not isinstance(row, dict)
                or role.casefold() not in str(row.get("title", "")).casefold()
            ):
                continue
            identifier = str(row.get("id", ""))
            if identifier.isascii() and identifier.isdecimal() and identifier not in selected:
                selected.append(identifier)
            if len(selected) == limit:
                break
        jobs = []
        for identifier in selected:
            BOARD_RATE_GATE.wait()
            try:
                detail = json.loads(safe_fetch(f"{base}/{identifier}").text)
                if not isinstance(detail, dict) or str(detail.get("id")) != identifier:
                    raise ValueError("Job index and detail IDs differ")
                jobs.append(_greenhouse_job(detail, board))
            except FetchError as exc:
                # One closed requisition must not interrupt the remaining public reads.
                if "HTTP 404" not in str(exc) and "HTTP 410" not in str(exc):
                    raise
                logging.getLogger(__name__).warning(
                    "Greenhouse requisition %s closed during discovery", identifier
                )
            except (ValueError, TypeError, KeyError, AttributeError) as exc:
                raise FetchError("Invalid Greenhouse requisition detail") from exc
        return jobs

    def search(self, board: str) -> list[Job]:
        board = _board(board)
        BOARD_RATE_GATE.wait()
        response = safe_fetch(
            f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"
        )
        try:
            payload = json.loads(response.text)
            rows = payload["jobs"]
        except (KeyError, TypeError, ValueError) as exc:
            raise FetchError("Invalid job-board response; use manual import") from exc
        return _board_rows(rows, lambda row: _greenhouse_job(row, board), "Greenhouse")


def _lever_job(raw: dict, board: str, jobs_host: str = "jobs.lever.co") -> Job:
    """Normalize the combined description, named lists, and closing from Lever."""
    title = raw.get("text") or raw.get("title")
    if not isinstance(title, str) or not title.strip():
        raise FetchError("Lever posting has no title; paste it manually")

    def body(field: str) -> str:
        rich = raw.get(field)
        if rich:
            return _posting_markup(rich)
        plain = raw.get(field + "Plain") or ""
        if _HTML_MARKUP.search(plain):
            return plain
        return "".join(f"<p>{html.escape(line)}</p>" for line in plain.splitlines() if line.strip())

    sections = [body("description")]
    for section in raw.get("lists") or []:
        label = html.escape(section["text"])
        content = _posting_markup(section["content"])
        sections.append(f"<h2>{label}</h2><ul>{content}</ul>")
    closing = body("additional")
    if closing:
        sections.extend(["<h2>Additional information</h2>", closing])
    description = "\n".join(sections).strip()
    if not description:
        raise FetchError("Lever posting has no extractable description")
    job = parse_job(description, title=title, company=board)
    posting_id = raw.get("id") or raw.get("lever_id")
    source_url = raw.get("hostedUrl")
    if not source_url and not posting_id:
        raise FetchError("Lever posting has no source identifier; use manual import")
    job.source_url = source_url or f"https://{jobs_host}/{board}/{posting_id}"
    # Lever returns a separate hosted form. Preserve the requisition and region
    # when choosing it, even when a feed row contains an unrelated link.
    apply_url = raw.get("applyUrl")
    if isinstance(apply_url, str):
        form = urlsplit(apply_url)
        if (
            form.scheme == "https"
            and form.netloc == jobs_host
            and form.path.rstrip("/") == f"/{board}/{posting_id}/apply"
            and posting_id
        ):
            job.apply_url = apply_url
    job.source = "lever"
    job.location = (raw.get("categories") or {}).get("location") or job.location
    arrangement = {"remote": "remote", "hybrid": "hybrid", "on-site": "onsite"}
    if raw.get("workplaceType") in arrangement:
        job.arrangement = arrangement[raw["workplaceType"]]
    return job


FREEHIRE_BASE = "https://freehire.me/api/v1"


class FreehireProvider:
    """Public freehire.me catalogue reads: GET only, no account, no applying.

    The service publishes an unauthenticated JSON catalogue and asks agents to
    (a) use canonical filter values taken from ``/jobs/facets``, (b) fail loudly
    on ignored parameters instead of silently receiving the whole catalogue, and
    (c) pace themselves from the ``X-RateLimit-*`` headers. All three are
    implemented here. Personal features (saving, applying, inbox) need an
    account token and are never used by CareerKit.
    """

    _cached_facets: dict | None = None
    raw_page_size: int = 0

    def facets(self) -> dict:
        if self._cached_facets is not None:
            return self._cached_facets
        response = safe_fetch(f"{FREEHIRE_BASE}/jobs/facets")
        self._check_rate_budget(response.headers)
        try:
            payload = json.loads(response.text)
        except ValueError as exc:
            raise FetchError("Invalid freehire facets response; use manual import") from exc
        data = payload.get("data") if isinstance(payload, dict) else None
        facets = data.get("facets") if isinstance(data, dict) else None
        if not isinstance(facets, dict):
            raise FetchError("Invalid freehire facets response; use manual import")
        self._cached_facets = facets
        return facets

    def search(
        self,
        query: str = "",
        *,
        countries: list[str] | None = None,
        seniority: list[str] | None = None,
        work_mode: list[str] | None = None,
        skills: list[str] | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Job]:
        if not 1 <= limit <= 200:
            raise ValueError("limit must be between 1 and 200")
        facets = self.facets()
        params: dict[str, str] = {}
        if query:
            params["q"] = query
        for name, values, facet_key in (
            ("countries", countries, "countries"),
            ("seniority", seniority, "seniority"),
            ("work_mode", work_mode, "work_mode"),
            ("skills", skills, "skills"),
        ):
            if not values:
                continue
            canonical = set((facets.get(facet_key) or {}).keys())
            values = [values] if isinstance(values, str) else list(values)
            if name == "countries":
                by_case = {value.casefold(): value for value in canonical}
                values = [by_case.get(value.strip().casefold(), value) for value in values]
            unknown = [value for value in values if value not in canonical]
            if unknown:
                raise ValueError(
                    f"Unknown {name} value(s) {unknown}; use canonical values from "
                    "freehire /jobs/facets"
                )
            params[name] = ",".join(values)
        params["limit"] = str(limit)
        params["offset"] = str(offset)
        BOARD_RATE_GATE.wait()
        response = safe_fetch(f"{FREEHIRE_BASE}/agent/jobs/search?{urlencode(params)}")
        self._check_rate_budget(response.headers)
        try:
            payload = json.loads(response.text)
        except ValueError as exc:
            raise FetchError("Invalid freehire response; use manual import") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("meta", {}), dict):
            raise FetchError("Invalid freehire response; use manual import")
        meta = payload.get("meta") or {}
        ignored = meta.get("ignored_params") or []
        if ignored:
            # The API ignores unknown filters instead of refusing them, which
            # would silently return the whole catalogue as if it were a result.
            raise FetchError(
                f"freehire ignored filter(s) {ignored}; check parameter names and retry"
            )
        rows = payload.get("data")
        jobs = _board_rows(rows, _freehire_job, "freehire")
        self.raw_page_size = len(rows)
        return jobs

    @staticmethod
    def _check_rate_budget(headers: dict[str, str]) -> None:
        remaining = None
        for key, value in headers.items():
            if key.casefold() == "x-ratelimit-remaining":
                remaining = value
                break
        if remaining is None:
            return
        try:
            left = int(remaining)
        except ValueError:
            return
        if left <= 1:
            reset = next(
                (value for key, value in headers.items() if key.casefold() == "x-ratelimit-reset"),
                "unknown",
            )
            raise FetchError(
                f"freehire rate budget nearly exhausted (remaining {left}, reset {reset}); "
                "retry later instead of hammering the catalogue"
            )


def _clean_catalogue_text(value: str) -> str:
    """Repair mojibake and strip control characters from catalogue text.

    Aggregated catalogues sometimes carry text that was decoded as Latin-1
    (an en dash arrives as "a\\x80\\x93"). Repairing it when the round trip
    works keeps titles readable; control characters are removed so documents
    never carry them.
    """
    import unicodedata

    if not value:
        return ""
    text = str(value)
    if any("\x80" <= char <= "\x9f" for char in text):
        try:
            repaired = text.encode("latin-1").decode("utf-8")
        except (UnicodeDecodeError, UnicodeEncodeError):
            repaired = text
        text = repaired
    text = "".join(" " if unicodedata.category(char) in {"Cc", "Cf"} else char for char in text)
    return " ".join(text.split())


def _freehire_job(row: dict) -> Job | None:
    """Normalize one freehire posting into a CareerKit job (fictional or live)."""
    title = _clean_catalogue_text(row.get("title") or "")
    company = _clean_catalogue_text(row.get("company") or "")
    if not title or not company:
        return None
    # Catalogue rows are sometimes scraped sentences rather than metadata; a
    # blob-length title or company means the record is malformed, not a role.
    if len(title) > 120 or len(company) > 80:
        return None
    raw_description = row.get("description") or ""
    if not isinstance(raw_description, str):
        return None
    # Preserve prose headings and list boundaries when the catalogue has no
    # structured enrichment. Metadata still uses single-line normalization.
    description = "\n".join(
        _clean_catalogue_text(line) for line in raw_description[:20000].splitlines()
    )
    job = parse_job(description, title=title, company=company) if description.strip() else None
    enrichment = row.get("enrichment") or {}
    required: list[str] = []
    preferred: list[str] = []
    for requirement in enrichment.get("requirements") or []:
        text = str(requirement.get("text") or "").strip()
        if not text:
            continue
        if requirement.get("priority") == "preferred":
            preferred.append(text)
        else:
            required.append(text)
    location = row.get("location")
    if isinstance(location, list):
        location = ", ".join(str(part) for part in location)
    location = _clean_catalogue_text(str(location)) if location else None
    url, apply_url = posting_links(row)
    if not url:
        return None
    source = f"freehire:{row.get('source') or 'catalogue'}"
    reality = row.get("reality") or {}
    warnings = []
    if url == listing_url(row.get("public_slug")) and not row.get("direct_apply"):
        warnings.append(
            "FreeHire supplied a catalogue listing. Verify the employer and the application "
            "destination before sharing materials."
        )
    mass_count = reality.get("mass_posting_count") or 0
    if isinstance(mass_count, (int, float)) and mass_count >= 5:
        warnings.append(
            f"freehire marks this posting as a mass posting (repeated {int(mass_count)} times"
            " across many roles); confirm the role is distinct before applying"
        )
    if reality.get("repost_count", 0) > 3:
        warnings.append("freehire marks this posting as reposted several times; review freshness")
    years = enrichment.get("experience_years_min")
    if isinstance(years, (int, float)) and years:
        warnings.append(f"Posting states a minimum experience of {int(years)} years")
    base = job or Job(title=title, description=description or title, company=company)
    return base.model_copy(
        update={
            "title": title,
            "company": company,
            "source_url": url,
            "apply_url": apply_url,
            "source": source,
            "location": str(location) if location else base.location,
            "seniority": str(enrichment.get("seniority"))
            if enrichment.get("seniority")
            else base.seniority,
            "required": required or base.required,
            "preferred": preferred or base.preferred,
            "warnings": list(base.warnings) + warnings,
        }
    )


class AshbyProvider:
    """Read publicly listed openings from one employer's Ashby board."""

    def search(self, board: str) -> list[Job]:
        board = _board(board)
        BOARD_RATE_GATE.wait()
        response = safe_fetch(f"https://api.ashbyhq.com/posting-api/job-board/{board}")
        try:
            rows = json.loads(response.text)["jobs"]
        except (ValueError, KeyError, TypeError) as exc:
            raise FetchError("Invalid Ashby posting list; use manual import") from exc
        if not isinstance(rows, list):
            raise FetchError("Invalid Ashby posting list; use manual import")
        listed = [row for row in rows if isinstance(row, dict) and row.get("isListed") is True]

        def normalize(row):
            title, url = row["title"], row["jobUrl"]
            content = row.get("descriptionHtml") or row.get("descriptionPlain")
            if not all(isinstance(v, str) and v.strip() for v in (title, url, content)):
                raise ValueError("Incomplete Ashby posting")
            if urlsplit(url).scheme != "https":
                raise ValueError("Missing HTTPS posting URL")
            job = parse_job(content, title=title, company=board)
            job.source = f"ashby:{board}"
            job.source_url = url
            job.apply_url = row.get("applyUrl")
            locations = [row.get("location")] + [
                place.get("location")
                for place in row.get("secondaryLocations") or []
                if isinstance(place, dict)
            ]
            job.location = (
                ", ".join(dict.fromkeys(v for v in locations if isinstance(v, str) and v))
                or job.location
            )
            arrangement = str(row.get("workplaceType", "")).casefold()
            if arrangement in {"remote", "hybrid", "onsite"}:
                job.arrangement = arrangement
            return job

        return _board_rows(listed, normalize, "Ashby")


class LeverProvider:
    """Public Lever postings, including EU-hosted employer boards."""

    def __init__(self, *, europe: bool = False):
        self.host = "api.eu.lever.co" if europe else "api.lever.co"
        self.jobs_host = "jobs.eu.lever.co" if europe else "jobs.lever.co"

    def search(self, board: str) -> list[Job]:
        board = _board(board)
        BOARD_RATE_GATE.wait()
        response = safe_fetch(f"https://{self.host}/v0/postings/{board}?mode=json")
        try:
            payload = json.loads(response.text)
        except ValueError as exc:
            raise FetchError("Invalid job-board response; use manual import") from exc
        return _board_rows(payload, lambda row: _lever_job(row, board, self.jobs_host), "Lever")


def anchored_posting(markup: str, url: str) -> tuple[str, str] | None:
    """Extract the addressed role, including sibling content below a heading anchor."""
    fragment = urlsplit(canonical_url(url)).fragment
    if not fragment:
        return None
    soup = _visible_soup(markup)
    target = unquote(fragment)
    markers = soup.find_all(
        lambda node: node.get("id") == target or (node.name == "a" and node.get("name") == target),
        limit=2,
    )
    headings = re.compile(r"^h[1-6]$")
    if len(markers) != 1:
        raise FetchError("The requested role section is unavailable. Paste the role description.")
    marker = markers[0]
    heading = marker if headings.fullmatch(marker.name) else marker.find(headings)
    if heading is None and marker.name in ("a", "span"):
        heading = marker.find_parent(headings)
        if heading is None:
            sibling = marker.find_next_sibling()
            heading = sibling if sibling and headings.fullmatch(sibling.name) else None
        marker = heading
    if heading is None:
        raise FetchError("The requested role section has no heading. Paste the role description.")
    title = heading.get_text(" ", strip=True)
    if marker is heading:
        pieces = [str(heading)]
        for sibling in heading.next_siblings:
            if isinstance(sibling, Tag):
                next_heading = (
                    sibling if headings.fullmatch(sibling.name) else sibling.find(headings)
                )
                if next_heading and int(next_heading.name[1]) <= int(heading.name[1]):
                    break
            pieces.append(str(sibling))
        section = "".join(pieces)
    else:
        if any(int(peer.name[1]) <= int(heading.name[1]) for peer in marker.find_all(headings)[1:]):
            raise FetchError(
                "The requested role section contains multiple postings. Paste one role."
            )
        section = str(marker)
    if not title or plain_text(section).strip() == title:
        raise FetchError(
            "The requested role section has no description. Paste the role description."
        )
    return section, title


def import_url(url: str) -> Job:
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.username is not None or parts.password is not None:
        raise FetchError("Only public HTTPS posting URLs without credentials are supported")
    if parts.port not in (None, 443):
        raise FetchError("Nonstandard ports are unsupported")
    if parts.hostname in ("boards.greenhouse.io", "job-boards.greenhouse.io"):
        match = re.fullmatch(r"/([A-Za-z0-9_-]+)/jobs/(\d+)/?", parts.path)
        if match:
            board, job_id = match.groups()
            response = safe_fetch(
                f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{job_id}"
            )
            try:
                return _greenhouse_job(json.loads(response.text), board)
            except (KeyError, TypeError, ValueError, AttributeError) as exc:
                raise FetchError("Invalid posting response; paste it manually") from exc
    if parts.hostname and (
        parts.hostname == "linkedin.com" or parts.hostname.endswith(".linkedin.com")
    ):
        raise FetchError("LinkedIn fetching is unsupported; paste a posting you may use")
    response = safe_fetch(url, respect_robots=True)
    final = urlsplit(response.url)
    # A fragment is interpreted by the client and may be absent from the
    # resolved HTTP response. Retain it only after verifying the role section.
    source = final._replace(fragment=final.fragment or parts.fragment).geturl()
    section = anchored_posting(response.text, source)
    large_html = (
        response.content_type in {"text/html", "application/xhtml+xml"}
        and len(response.text) > _MAX_POSTING_CHARS
    )
    markup, title = section or (response.text, None)
    if large_html and len(markup) > _MAX_POSTING_CHARS:
        # Scope anchors and remove hidden content before discarding attributes.
        # Retain complete visible text and structural tags for the bounded parser.
        soup = _visible_soup(markup)
        for node in soup.find_all(True):
            node.attrs.clear()
        for comment in soup.find_all(string=lambda text: isinstance(text, Comment)):
            comment.extract()
        markup = str(soup)
    if not section:
        soup = BeautifulSoup(markup, "html.parser")
        title_node = soup.find("h1") or soup.find("title")
        title = title_node.get_text(" ", strip=True) if title_node else None
    # Pass raw HTML to preserve heading/list structure; parse_job keeps plain description.
    job = parse_job(markup, title=title)
    if large_html:
        job.warnings = list(dict.fromkeys(content_warnings(response.text) + job.warnings))
    job.source = "url"
    job.source_url = source
    job.warnings.append(
        "Generic page extraction: confirm title, company and requirements manually."
    )
    return job


def filter_jobs(
    jobs: list[Job],
    role: str = "",
    location: str = "",
    remote: str | None = None,
    seniority: str = "",
    salary_min: float | None = None,
    currency: str | None = None,
) -> list[Job]:
    if remote not in {None, "any", "remote", "hybrid", "onsite"}:
        raise ValueError("Work arrangement must be any, remote, hybrid or onsite")
    if salary_min is not None and (not math.isfinite(salary_min) or salary_min < 0):
        raise ValueError("Salary filter must be finite and nonnegative")
    if salary_min is not None and not currency:
        raise ValueError("Salary filtering requires --currency")
    result = []
    for job in jobs:
        if role and role.casefold() not in job.title.casefold():
            continue
        if location and location.casefold() not in (job.location or "").casefold():
            continue
        if remote and remote != "any" and job.arrangement != remote:
            continue
        if seniority and seniority.casefold() != (job.seniority or "").casefold():
            continue
        if salary_min is not None:
            if (
                not currency
                or (job.currency or "").casefold() != currency.casefold()
                or job.salary_period != "year"
            ):
                continue
            if job.salary_max is None or job.salary_max < salary_min:
                continue
        result.append(job)
    return result
