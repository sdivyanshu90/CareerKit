"""Inspectable lexical baseline. Unknown inputs earn no points, never invented matches.

Scoring is deterministic and lexical: exact whole-phrase support earns full
credit, while bounded partial credit (at most ``PARTIAL_CREDIT_CAP``) comes
only from shared distinctive evidence components. Generic words and common
verbs alone never establish partial relevance. Tenure, degree, domain and
credential qualifications are evaluated separately (met/unmet/unknown) and
never add weighted points.
"""

import hashlib
import json
import math
import re

from careerkit.models import Job, Profile

DEFAULT_WEIGHTS = {
    "required": 35,
    "preferred": 10,
    "experience": 15,
    "seniority": 10,
    "location": 10,
    "compensation": 10,
    "direction": 10,
}

# Bounded partial credit from evidence components (F01/F09). A partial row is
# worth at most this fraction of a full match, and only when at least half of
# the requirement's distinctive components are positively evidenced.
PARTIAL_CREDIT_CAP = 0.5
MIN_DISTINCTIVE_COVERAGE = 0.5

_DENIAL_CUE = re.compile(
    r"\b(?:no|not|never|without|lack|lacks|lacking|lacked|"
    r"haven['’]t|hasn['’]t|hadn['’]t|don['’]t|doesn['’]t|didn['’]t|"
    r"cannot|can['’]t|unable)\b",
    re.I,
)
_ASPIRATION = re.compile(
    r"\b(?:aspiring|seeking|want|wants|wanted|interested|plan|planning|"
    r"hope|hoping|try|trying)\b[^.;:]{0,25}$",
    re.I,
)
_LEARNING = re.compile(r"(?<!machine )(?<!deep )\blearning\b(?:\s+about)?\s*$", re.I)
_CONTRAST = re.compile(r"\b(?:but|however|yet|although|though)\b", re.I)
_POSTFIX_NEGATION = re.compile(
    r"\s*[,;:]?\s*(?:(?:is|are|was|were|be|been|being)\s+)?(?:not|never)\b|"
    r"\s*[,;:]?\s*no\s+"
    r"(?:experience|knowledge|familiarity|background|exposure|proficiency|training|skills?)\b",
    re.I,
)

_TOKEN_PATTERN = re.compile(r"[a-z0-9]+(?:[+#.][a-z0-9]+)*[+#]*")

_IRREGULAR_STEMS = {
    "built": "build",
    "building": "build",
    "builds": "build",
    "operated": "operate",
    "operating": "operate",
    "operates": "operate",
    "developed": "develop",
    "developing": "develop",
    "implemented": "implement",
    "implementing": "implement",
    "designed": "design",
    "designing": "design",
    "maintained": "maintain",
    "maintaining": "maintain",
    "created": "create",
    "creating": "create",
    "led": "lead",
    "leading": "lead",
    "managed": "manage",
    "managing": "manage",
    "supported": "support",
    "supporting": "support",
    "deployed": "deploy",
    "deploying": "deploy",
    "tested": "test",
    "testing": "test",
    "wrote": "write",
    "writing": "write",
    "ran": "run",
    "running": "run",
    "configured": "configure",
    "configuring": "configure",
    "automated": "automate",
    "automating": "automate",
    "optimized": "optimize",
    "optimizing": "optimize",
    "monitored": "monitor",
    "monitoring": "monitor",
    "troubleshot": "troubleshoot",
    "troubleshooting": "troubleshoot",
    "worked": "work",
    "working": "work",
    "used": "use",
    "using": "use",
    "uses": "use",
}


def _stem(token: str) -> str:
    """Crude deterministic suffix normalization for token comparison only."""
    token = _IRREGULAR_STEMS.get(token, token)
    if len(token) > 4 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 5 and token.endswith("ing"):
        base = token[:-3]
        if len(base) >= 2 and base[-1] == base[-2] and base[-1] not in "aeiou":
            base = base[:-1]
        return base
    if len(token) > 4 and token.endswith("ed"):
        base = token[:-2]
        if len(base) >= 2 and base[-1] == base[-2] and base[-1] not in "aeiou":
            base = base[:-1]
        return base
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def _tokenize(text: str) -> list[str]:
    # Drop possessives so "bachelor's" yields "bachelor", not a stray "s".
    without_possessives = re.sub(r"['’]s\b", " ", text.lower())
    return _TOKEN_PATTERN.findall(without_possessives)


_STOPWORDS = frozenset(
    _stem(word)
    for word in {
        "a",
        "an",
        "the",
        "and",
        "or",
        "of",
        "in",
        "on",
        "for",
        "to",
        "with",
        "at",
        "by",
        "from",
        "as",
        "is",
        "are",
        "be",
        "been",
        "being",
        "will",
        "would",
        "can",
        "should",
        "must",
        "may",
        "this",
        "that",
        "these",
        "those",
        "it",
        "its",
        "our",
        "your",
        "their",
        "we",
        "you",
        "they",
        "who",
        "which",
    }
)

# Role-generic words (F09): these never serve as evidence components, so a
# shared word like "experience" cannot create partial relevance.
_GENERIC_WORDS = frozenset(
    _stem(word)
    for word in {
        "experience",
        "experienced",
        "experiences",
        "ability",
        "abilities",
        "skill",
        "skills",
        "skilled",
        "knowledge",
        "knowledgeable",
        "familiar",
        "familiarity",
        "proficiency",
        "proficient",
        "required",
        "requirement",
        "requirements",
        "preferred",
        "preference",
        "strong",
        "good",
        "excellent",
        "background",
        "work",
        "working",
        "works",
        "worked",
        "role",
        "roles",
        "position",
        "positions",
        "candidate",
        "candidates",
        "team",
        "teams",
        "using",
        "use",
        "used",
        "uses",
        "tool",
        "tools",
        "environment",
        "environments",
        "production",
        "professional",
        "relevant",
        "similar",
        "related",
        "year",
        "years",
        "month",
        "months",
        "degree",
        "degrees",
        "level",
        "levels",
    }
)

# Common verbs (F09): a shared verb alone never establishes partial relevance;
# verbs only add half-weight coverage once distinctive components match.
_VERB_STEMS = frozenset(
    _stem(word)
    for word in {
        "build",
        "develop",
        "design",
        "implement",
        "operate",
        "maintain",
        "create",
        "lead",
        "manage",
        "support",
        "deploy",
        "test",
        "write",
        "run",
        "configure",
        "automate",
        "optimize",
        "monitor",
        "troubleshoot",
    }
)


def contains(text: str, phrase: str) -> bool:
    return bool(phrase.strip()) and bool(
        re.search(r"(?<!\w)" + re.escape(phrase.strip()) + r"(?!\w)", text, re.I)
    )


def _location_parts(value: str) -> list[str]:
    text = " ".join(value.casefold().split())
    return [part.strip() for part in re.split(r"[,/|;()\[\]]|\s+[-–—]\s+", text) if part.strip()]


def location_matches(location: str, preferences: list[str]) -> bool:
    """Match complete place components or word-prefixes, never arbitrary substrings.

    "York" matches "York, UK" but not "New York"; "New York" matches
    "New York City". Country/region qualifiers stay visible in the posting and
    are not inferred from a city alone.
    """
    job_parts = _location_parts(location)
    for preference in preferences:
        for preferred in _location_parts(preference):
            preferred_words = preferred.split()
            if any(part.split()[: len(preferred_words)] == preferred_words for part in job_parts):
                return True
    return False


def _clauses(text: str) -> list[str]:
    return re.split(r"[;\n]|\.(?=\s|$)", text)


def _prefix_negated(text: str, index: int) -> bool:
    """Polarity scoped to the phrase/token at ``index``, not the whole sentence."""
    window = text[max(0, index - 60) : index]
    denial = _DENIAL_CUE.search(window)
    if denial and not _CONTRAST.search(window[denial.end() :]):
        return True
    return bool(_LEARNING.search(window) or _ASPIRATION.search(window))


def _negated_at(text: str, start: int, end: int) -> bool:
    return _prefix_negated(text, start) or bool(_POSTFIX_NEGATION.match(text, end))


def _canonical_requirement(text: str) -> str:
    """Canonical identity for requirement dedupe; original text stays external."""
    folded = re.sub(r"\s+", " ", text.strip().casefold())
    return folded.strip(" .;:,")


def assessment_completeness(job, required_qualifications, prefs) -> dict:
    """How fully the assessment inputs were comparable; unknown stays unknown.

    Facets with no preference on the profile (or no comparable posting side,
    such as an optional salary range) are not applicable and are simply absent
    from both lists. A comparable pair that resolves counts as assessed; a
    preference the posting cannot answer, a requirements section the parser
    failed to recover, or an unverified required qualification is an explicit
    completeness gap. Purely lexical evidence is what limits this value.
    """
    gaps: list[str] = []
    assessed = 0
    if job.required:
        assessed += 1
    else:
        gaps.append("required requirements")
    if prefs.remote != "any":
        if job.arrangement == "unknown":
            gaps.append("work arrangement")
        else:
            assessed += 1
    if prefs.locations:
        if job.location:
            assessed += 1
        else:
            gaps.append("location")
    if prefs.seniority:
        if job.seniority:
            assessed += 1
        else:
            gaps.append("seniority")
    if prefs.salary_min is not None:
        if job.salary_max is not None and job.currency and prefs.currency:
            assessed += 1
        else:
            gaps.append("compensation")
    if prefs.roles:
        assessed += 1
    if prefs.industries:
        if job.industry:
            assessed += 1
        else:
            gaps.append("industry direction")
    for qualification in required_qualifications:
        if qualification["state"] == "unknown":
            gaps.append(f"qualification: {qualification['requirement']}")
        else:
            assessed += 1
    total = assessed + len(gaps)
    return {
        "value": round(assessed / total, 4) if total else 1.0,
        "gaps": gaps,
    }


def canonical_requirements(items: list[str]) -> list[tuple[str, int]]:
    """Unique requirements in first-seen order with original occurrence counts.

    Repeated identical clauses are one qualification with several source
    mentions; distinct clauses (different tenure, level or wording) stay
    distinct rather than being collapsed by keyword overlap alone.
    """
    text_by_key: dict[str, str] = {}
    counts: dict[str, int] = {}
    for item in items:
        key = _canonical_requirement(item)
        if not key:
            continue
        counts[key] = counts.get(key, 0) + 1
        text_by_key.setdefault(key, item)
    return [(text_by_key[key], counts[key]) for key in text_by_key]


def supports(text: str, phrase: str) -> bool:
    """Conservative positive phrase evidence; explicit denial/aspiration earns no credit.

    Polarity is scoped to the phrase. A denial elsewhere in the clause ("without
    downtime") does not reject an asserted skill, and "machine learning" is a
    domain phrase rather than an aspiration cue. This is still lexical evidence,
    not semantic entailment; ambiguous mappings need human review.
    """
    phrase = phrase.strip()
    if not phrase:
        return False
    pattern = re.compile(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", re.I)
    return any(
        not _negated_at(clause, match.start(), match.end())
        for clause in _clauses(text)
        for match in pattern.finditer(clause)
    )


def fact_supports(fact, requirement: str, aliases: list[str] | None = None) -> bool:
    if fact.category in {"contact", "link"}:
        return False
    if contains(fact.text, requirement):
        return supports(fact.text, requirement)
    # A reviewed mapping (G04) maps a synonym like a tag does: never appended
    # as synthetic positive text, and it cannot override denial or aspiration
    # in the fact's own text.
    candidates = list(fact.tags) + list(aliases or [])
    if not any(requirement.casefold() == t.casefold() for t in candidates):
        return False
    if any(_DENIAL_CUE.search(clause) for clause in _clauses(fact.text)):
        return False
    return bool(_positive_fact_tokens(fact.text))


def requirement_components(requirement: str) -> dict:
    """Distinctive components and common verbs of a requirement, in source order."""
    distinctive: list[str] = []
    verbs: list[str] = []
    for token in (_stem(t) for t in _tokenize(requirement)):
        if token in _STOPWORDS or token in _GENERIC_WORDS:
            continue
        # Purely numeric/punctuated tokens ("5+") are not evidence components;
        # exact versions ("3.11") still match through whole-phrase support.
        if not any(char.isalpha() for char in token):
            continue
        target = verbs if token in _VERB_STEMS else distinctive
        if token not in target:
            target.append(token)
    return {"distinctive": distinctive, "verbs": verbs}


def _positive_fact_tokens(text: str) -> set[str]:
    tokens = set()
    for clause in _clauses(text):
        # Match case-insensitively but keep clause offsets intact; lowercasing
        # the clause first would shift indices for some Unicode characters.
        for match in re.finditer(_TOKEN_PATTERN.pattern, clause, re.I):
            if _negated_at(clause, match.start(), match.end()):
                continue
            raw = match.group().lower()
            token = _stem(raw)
            if token in _STOPWORDS or token in _GENERIC_WORDS or _DENIAL_CUE.fullmatch(raw):
                continue
            tokens.add(token)
    return tokens


def _partial_detail(fact, requirement: str) -> tuple[float, list[str]]:
    """Bounded partial credit for one fact/requirement pair, with matched components."""
    if fact.category in {"contact", "link"}:
        return 0.0, []
    components = requirement_components(requirement)
    distinctive, verbs = components["distinctive"], components["verbs"]
    if not distinctive:
        return 0.0, []
    fact_tokens = _positive_fact_tokens(fact.text)
    matched = [token for token in distinctive if token in fact_tokens]
    if not matched or len(matched) / len(distinctive) < MIN_DISTINCTIVE_COVERAGE:
        return 0.0, []
    matched_verbs = [token for token in verbs if token in fact_tokens]
    weighted = (len(matched) + 0.5 * len(matched_verbs)) / (len(distinctive) + 0.5 * len(verbs))
    return round(PARTIAL_CREDIT_CAP * weighted, 4), matched


def partial_credit(fact, requirement: str) -> float:
    """Deterministic partial credit from evidence components; 0 unless justified."""
    credit, _ = _partial_detail(fact, requirement)
    return credit


# Negated or ambiguous mentions of an excluded phrase (F08) are not hard
# vetoes: explicit negation means the posting states the excluded thing is
# absent; ambiguous wording (questions, quotes, hedged mentions) is flagged
# as uncertainty instead of a false conflict.
_NEGATION_TOKENS = {"no", "none", "without", "never", "not", "avoid", "avoids", "avoiding"}
_AMBIGUOUS_TOKENS = {
    "whether",
    "asked",
    "ask",
    "asks",
    "quote",
    "quoted",
    "says",
    "said",
    "mention",
    "mentioned",
    "dislike",
    "dislikes",
    "prefer",
    "prefers",
    "reluctant",
    "reluctance",
    "uncomfortable",
}


def _excluded_mention_state(clause: str, phrase: str) -> str | None:
    match = re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", clause, re.I)
    if not match:
        return None
    tail = clause[match.start() :]
    if re.search(re.escape(phrase) + r"\s*-\s*free\b", tail, re.I):
        return "negated"
    before = _tokenize(clause[: match.start()])
    if any(token in _NEGATION_TOKENS for token in before[-4:]):
        return "negated"
    after = clause[match.end() : match.end() + 48]
    if re.search(
        r"^\W{0,3}(?:is\s+|are\s+|be\s+)?"
        r"(?:not\s+required|not\s+needed|not\s+expected|not\s+part\s+of|not\s+involved)",
        after,
        re.I,
    ):
        return "negated"
    if "?" in clause or '"' in clause or "“" in clause or "”" in clause:
        return "ambiguous"
    if set(_tokenize(clause)) & _AMBIGUOUS_TOKENS:
        return "ambiguous"
    return "positive"


# --- Conservative qualification handling (F06) ---------------------------------
# Qualifications are evaluated separately from weighted fit. Experience is
# never inferred: date ranges are not converted into tenure and overlapping
# facts are never summed. Adjacent domains are never treated as equivalent.

_NUMBER_WORDS = {
    word: value
    for value, word in enumerate(
        [
            "zero",
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
            "eleven",
            "twelve",
            "thirteen",
            "fourteen",
            "fifteen",
            "sixteen",
            "seventeen",
            "eighteen",
            "nineteen",
            "twenty",
        ]
    )
}

_YEARS_PATTERN = re.compile(
    r"(\d+|" + "|".join(_NUMBER_WORDS) + r")\s*(?:\+|plus)?\s*"
    r"(?:[-–—]\s*\d+\s*(?:\+|plus)?\s*)?(?:\+|plus)?\s*years?\b",
    re.I,
)

_DEGREE_TOKENS = {
    "phd": 3,
    "doctorate": 3,
    "doctoral": 3,
    "master": 2,
    "masters": 2,
    "msc": 2,
    "m.sc": 2,
    "bachelor": 1,
    "bachelors": 1,
    "bsc": 1,
    "b.sc": 1,
}

_CREDENTIAL_TOKENS = {
    "certification",
    "certified",
    "certificate",
    "license",
    "licensed",
    "licence",
    "licensed",
    "clearance",
}


def _years_claims(text: str) -> list[int]:
    claims = []
    for match in _YEARS_PATTERN.finditer(text):
        raw = match.group(1).lower()
        claims.append(int(raw) if raw.isdigit() else _NUMBER_WORDS[raw])
    return claims


def _clean_domain(domain: str) -> str:
    domain = domain.strip().lower()
    for suffix in (" experience", " domain experience", " domain"):
        if domain.endswith(suffix):
            domain = domain[: -len(suffix)].strip()
    return domain


def _tenure_domain(requirement: str) -> str | None:
    match = re.search(r"\bin\s+([A-Za-z][A-Za-z\s\-]*?)\s*$", requirement.strip(), re.I)
    if match:
        return _clean_domain(match.group(1))
    match = re.search(r"\bof\s+([A-Za-z][A-Za-z\s\-]*?)\s+experience\b", requirement, re.I)
    if match:
        return _clean_domain(match.group(1))
    return None


def _degree_level(text: str) -> int | None:
    levels = [_DEGREE_TOKENS[token] for token in _tokenize(text) if token in _DEGREE_TOKENS]
    return max(levels) if levels else None


def _degree_field(requirement: str) -> str | None:
    match = re.search(r"\bin\s+([A-Za-z][A-Za-z\s\-]*?)\s*$", requirement.strip(), re.I)
    if not match:
        return None
    field = match.group(1).strip()
    if " or " in field.lower():
        field = field.split(" or ")[0]
    return _clean_domain(field)


def _domain_phrase(requirement: str) -> str | None:
    patterns = [
        r"\bexperience\s+in\s+([A-Za-z][A-Za-z\s\-]*?)\s*$",
        r"\bbackground\s+in\s+([A-Za-z][A-Za-z\s\-]*?)\s*$",
        r"\bknowledge\s+in\s+([A-Za-z][A-Za-z\s\-]*?)\s*$",
        r"\b([A-Za-z][A-Za-z\s\-]*?)\s+(?:domain\s+)?experience\b",
    ]
    for pattern in patterns:
        match = re.search(pattern, requirement.strip(), re.I)
        if match:
            domain = _clean_domain(match.group(1))
            if len(domain) >= 3 and domain not in _GENERIC_WORDS:
                return domain
    return None


def _qualification_row(dimension: str, requirement: str, facts) -> dict | None:
    years = _years_claims(requirement)
    tokens = set(_tokenize(requirement))
    if years:
        required_years = years[0]
        domain = _tenure_domain(requirement)
        claims = []
        for fact in facts:
            for claim in _years_claims(fact.text):
                claims.append((claim, fact))
        met = [
            (claim, fact)
            for claim, fact in claims
            if claim >= required_years and (domain is None or contains(fact.text, domain))
        ]
        if met:
            claim, fact = max(met, key=lambda item: item[0])
            state, evidence_ids = "met", [fact.id]
            detail = f"Explicit claim of {claim} years meets required {required_years} years"
        elif claims and domain is None:
            state = "unmet"
            evidence_ids = [fact.id for _, fact in claims]
            best = max(claim for claim, _ in claims)
            detail = (
                f"Explicit experience claims reach at most {best} years "
                f"(facts are never summed), below required {required_years} years"
            )
        elif claims:
            state = "unknown"
            evidence_ids = [fact.id for _, fact in claims]
            detail = (
                f"No explicit claim ties {required_years} years to domain "
                f"'{domain}'; date ranges and other domains are not converted"
            )
        else:
            state = "unknown"
            evidence_ids = []
            detail = (
                "No explicit years-of-experience statement in approved facts; "
                "date ranges are not converted into tenure"
            )
        return {
            "dimension": dimension,
            "requirement": requirement,
            "kind": "tenure",
            "state": state,
            "evidence_ids": evidence_ids,
            "detail": detail,
        }

    is_degree = bool(tokens & {"degree", "degrees"}) or _degree_level(requirement) is not None
    if is_degree:
        required_level = _degree_level(requirement)
        field = _degree_field(requirement)
        education = [f for f in facts if f.category == "education"]
        stated = [(f, _degree_level(f.text)) for f in education]
        stated = [(f, level) for f, level in stated if level is not None]
        equivalent_ok = "equivalent" in tokens
        met_facts = [
            f
            for f, level in stated
            if (required_level is None or level >= required_level)
            and (field is None or contains(f.text, field))
        ]
        if met_facts:
            state, evidence_ids = "met", [f.id for f in met_facts]
            detail = "Approved education states a qualifying degree"
        elif stated and (
            required_level is None or max(level for _, level in stated) < required_level
        ):
            state = "unmet"
            evidence_ids = [f.id for f, _ in stated]
            detail = (
                f"Highest stated degree level ({max(level for _, level in stated)}) "
                f"is below required level ({required_level})"
            )
        elif stated and field is not None and not any(contains(f.text, field) for f, _ in stated):
            if equivalent_ok:
                state = "unknown"
                detail = (
                    "Requirement allows equivalent experience, which lexical matching cannot verify"
                )
            else:
                state = "unmet"
                detail = (
                    f"Stated degree field does not match required field '{field}'; "
                    "adjacent fields are not treated as equivalent"
                )
            evidence_ids = [f.id for f, _ in stated]
        elif stated:
            state = "unknown"
            evidence_ids = [f.id for f, _ in stated]
            detail = "Stated degree evidence does not settle this qualification"
        else:
            state = "unknown"
            evidence_ids = []
            detail = "No approved education evidence states a degree"
        return {
            "dimension": dimension,
            "requirement": requirement,
            "kind": "degree",
            "state": state,
            "evidence_ids": evidence_ids,
            "detail": detail,
        }

    if tokens & _CREDENTIAL_TOKENS:
        phrase_tokens = [
            token
            for token in _tokenize(requirement)
            if token not in _CREDENTIAL_TOKENS | _STOPWORDS | _GENERIC_WORDS
        ]
        phrase = " ".join(phrase_tokens)
        met_facts = [
            f
            for f in facts
            if phrase
            and (contains(f.text, phrase) or all(contains(f.text, t) for t in phrase_tokens))
        ]
        if met_facts:
            state, evidence_ids = "met", [f.id for f in met_facts]
            detail = "Approved evidence directly mentions the credential"
        else:
            state, evidence_ids = "unknown", []
            detail = "Credential is not directly mentioned in approved evidence"
        return {
            "dimension": dimension,
            "requirement": requirement,
            "kind": "credential",
            "state": state,
            "evidence_ids": evidence_ids,
            "detail": detail,
        }

    domain = _domain_phrase(requirement)
    if domain:
        relevant = [f for f in facts if f.category in {"experience", "achievement", "project"}]
        met_facts = [
            f
            for f in relevant
            if contains(f.text, domain) or any(domain == tag.casefold() for tag in f.tags)
        ]
        if met_facts:
            state, evidence_ids = "met", [f.id for f in met_facts]
            detail = "Approved experience directly mentions the required domain"
        else:
            state, evidence_ids = "unknown", []
            detail = (
                f"Required domain '{domain}' is not directly mentioned; "
                "adjacent domains are not treated as equivalent"
            )
        return {
            "dimension": dimension,
            "requirement": requirement,
            "kind": "domain",
            "state": state,
            "evidence_ids": evidence_ids,
            "detail": detail,
        }
    return None


def evaluate(
    profile: Profile, job: Job, weights: dict | None = None, fact_ids: set[str] | None = None
) -> dict:
    if weights is None:
        weights = dict(DEFAULT_WEIGHTS)
    else:
        if not isinstance(weights, dict):
            raise ValueError("Weights must be a JSON object of dimension names to numbers")
        weights = dict(weights)
    if (
        set(weights) != set(DEFAULT_WEIGHTS)
        or any(
            not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0
            for v in weights.values()
        )
        or sum(weights.values()) <= 0
        or not math.isfinite(sum(weights.values()))
    ):
        raise ValueError(
            "Weights must cover all seven dimensions, be nonnegative, and sum above zero"
        )
    facts = profile.effective_approved_facts()
    if fact_ids is not None:
        # Document-scoped evaluation: same deterministic arithmetic, but the
        # evidence pool is the facts actually present in a rendered document.
        allowed = set(fact_ids)
        facts = [f for f in facts if f.id in allowed]
    uncertainties, dealbreakers, rows = [], [], []
    prefs = profile.preferences
    # G04 reviewed mappings: approved full mappings alias requirement phrases to
    # facts' own evidence; partial mappings never contribute credit and are
    # surfaced as uncertainties instead. Unapproved mappings do nothing.
    aliases_by_fact: dict[str, list[str]] = {}
    for mapping in profile.mappings:
        if not mapping.approved:
            continue
        if mapping.support == "full":
            if mapping.fact_id in {f.id for f in facts}:
                aliases_by_fact.setdefault(mapping.fact_id, []).append(mapping.requirement)
        else:
            uncertainties.append(
                f"Reviewed partial mapping earns no credit: '{mapping.requirement}' "
                f"from fact {mapping.fact_id}; assess this manually"
            )
    dimensions = {}

    def requirement_rows(requirements, dimension, categories=None):
        credits = []
        for requirement, occurrences in requirements:
            relevant = [f for f in facts if categories is None or f.category in categories]
            matches = [
                f.id for f in relevant if fact_supports(f, requirement, aliases_by_fact.get(f.id))
            ]
            partial, partial_credits, matched = [], {}, set()
            for fact in relevant:
                if fact.id in matches:
                    continue
                credit, fact_matched = _partial_detail(fact, requirement)
                if credit > 0:
                    partial.append(fact.id)
                    partial_credits[fact.id] = credit
                    matched.update(fact_matched)
            credit = 1.0 if matches else max(partial_credits.values(), default=0.0)
            credits.append(credit)
            components = requirement_components(requirement)
            rows.append(
                {
                    "dimension": dimension,
                    "requirement": requirement,
                    "evidence_ids": matches,
                    "partial_evidence_ids": partial,
                    "partial_credits": partial_credits,
                    "credit": round(credit, 4),
                    "occurrences": occurrences,
                    "components": {
                        "distinctive": components["distinctive"],
                        "matched": sorted(matched),
                        "missing": [
                            token for token in components["distinctive"] if token not in matched
                        ],
                    },
                    "result": "match"
                    if matches
                    else "partial"
                    if partial
                    else "missing or unverified",
                }
            )
        dimensions[dimension] = sum(credits) / len(credits) if credits else 0
        if not credits:
            uncertainties.append(
                f"No structured {dimension} requirements; clarify posting before relying on score"
            )

    unique_required = canonical_requirements(job.required)
    unique_preferred = canonical_requirements(job.preferred)
    unique_responsibilities = canonical_requirements(job.responsibilities)
    for label, items in (
        ("required", unique_required),
        ("preferred", unique_preferred),
        ("responsibilities", unique_responsibilities),
    ):
        for requirement, occurrences in items:
            if occurrences > 1:
                uncertainties.append(
                    f"Duplicate '{label}' requirement weighted once: '{requirement}' "
                    f"(repeated {occurrences} times in source)"
                )
    requirement_rows(unique_required, "required")
    requirement_rows(unique_preferred, "preferred")
    requirement_rows(
        unique_responsibilities, "experience", {"experience", "achievement", "project"}
    )

    qualifications = []
    for dimension, requirements in (
        ("required", [requirement for requirement, _ in unique_required]),
        ("preferred", [requirement for requirement, _ in unique_preferred]),
    ):
        for requirement in requirements:
            qualification = _qualification_row(dimension, requirement, facts)
            if qualification is None:
                continue
            qualifications.append(qualification)
            if qualification["state"] == "unknown":
                uncertainties.append(
                    f"Qualification not verified ({qualification['kind']}): "
                    f"{requirement} — {qualification['detail']}"
                )
    required_qualifications = [q for q in qualifications if q["dimension"] == "required"]
    if any(q["state"] == "unmet" for q in required_qualifications):
        qualification_eligibility = "unmet"
    elif any(q["state"] == "unknown" for q in required_qualifications):
        qualification_eligibility = "unknown"
    elif required_qualifications:
        qualification_eligibility = "met"
    else:
        qualification_eligibility = "none"

    if prefs.seniority and job.seniority:
        dimensions["seniority"] = float(prefs.seniority.casefold() == job.seniority.casefold())
        if dimensions["seniority"]:
            uncertainties.append(
                "Seniority points are preference alignment, not demonstrated "
                "responsibility; desired level does not verify tenure or scope"
            )
    else:
        dimensions["seniority"] = 0
        uncertainties.append("Seniority unknown; preference is not proof of experience")
    location_checks = []
    if prefs.remote != "any":
        if job.arrangement == "unknown":
            uncertainties.append("Work arrangement unknown")
        else:
            ok = prefs.remote == job.arrangement
            location_checks.append(ok)
            if not ok and prefs.hard_remote:
                dealbreakers.append("Work arrangement conflicts with hard preference")
    if prefs.locations:
        if job.location:
            ok = location_matches(job.location, prefs.locations)
            location_checks.append(ok)
            if not ok and prefs.hard_location:
                dealbreakers.append("Location conflicts with hard preference")
        else:
            uncertainties.append("Location eligibility unknown; remote does not mean worldwide")
    dimensions["location"] = sum(location_checks) / len(location_checks) if location_checks else 0
    if not location_checks:
        uncertainties.append("Location preference/posting not comparable")
    comparable_salary = (
        prefs.salary_min is not None
        and job.salary_max is not None
        and prefs.currency
        and job.currency
        and prefs.currency.casefold() == job.currency.casefold()
        and prefs.salary_period == job.salary_period
    )
    dimensions["compensation"] = 0
    if comparable_salary:
        ok = job.salary_max >= prefs.salary_min
        dimensions["compensation"] = float(ok)
        if not ok and prefs.hard_salary:
            dealbreakers.append("Advertised salary ceiling is below required minimum")
    else:
        uncertainties.append(
            "Compensation unknown or currency/period mismatch; no conversion assumed"
        )
    direction = []
    if prefs.roles:
        direction.append(any(contains(job.title, role) for role in prefs.roles))
    if prefs.industries and job.industry:
        direction.append(any(contains(job.industry, industry) for industry in prefs.industries))
    dimensions["direction"] = sum(direction) / len(direction) if direction else 0
    if not direction:
        uncertainties.append("Career direction not comparable")
    if prefs.goals:
        uncertainties.append("Free-text career goals require semantic review")
    negated_excluded_phrases = []
    for constraint in prefs.dealbreakers:
        states = {
            _excluded_mention_state(clause, constraint)
            for clause in _clauses(job.description)
            if contains(clause, constraint)
        }
        if "positive" in states and "negated" in states:
            uncertainties.append(
                f"Excluded phrase '{constraint}' appears in both affirmed and "
                "negated wording; treated as ambiguous, not a hard conflict"
            )
        elif "positive" in states:
            dealbreakers.append(f"Posting contains excluded phrase: {constraint}")
        elif "ambiguous" in states:
            uncertainties.append(
                f"Excluded phrase '{constraint}' appears in ambiguous wording; "
                "not treated as a hard conflict without review"
            )
        elif "negated" in states:
            negated_excluded_phrases.append(constraint)
    unmet_qualifications = [q for q in required_qualifications if q["state"] == "unmet"]
    uncertainties.append(
        "Lexical matching cannot establish work authorization, equivalence, or years of experience"
    )
    if unmet_qualifications:
        uncertainties.append(
            "Qualification eligibility is separate from weighted fit and does not change the score"
        )
    weighted = {
        k: round(dimensions[k] * weights[k] / sum(weights.values()) * 100, 4) for k in weights
    }
    raw = round(sum(weighted.values()), 2)
    snapshot = {"profile": profile.model_dump(), "job": job.model_dump(), "weights": weights}
    # G05: separate demonstrated evidence credit from preference alignment and
    # record how completely the posting/profile inputs could be assessed at all.
    # This is honest bookkeeping around the existing weights; it does not change
    # the score and is never a hiring-probability claim.
    evidence_dims = ("required", "preferred", "experience")
    preference_dims = ("seniority", "location", "compensation", "direction")
    completeness = assessment_completeness(job, required_qualifications, prefs)
    assessment = {
        "completeness": completeness["value"],
        "completeness_gaps": completeness["gaps"],
        "evidence_points": round(sum(weighted[dim] for dim in evidence_dims), 4),
        "preference_points": round(sum(weighted[dim] for dim in preference_dims), 4),
        "evidence_dimensions": list(evidence_dims),
        "preference_dimensions": list(preference_dims),
        "basis_note": "Points are pre-constraint weighted sums of raw dimensions; "
        "the score itself is zero while dealbreakers or unmet required "
        "qualifications exist.",
    }
    return {
        "algorithm": "lexical-v4",
        "assessment": assessment,
        "score": 0 if dealbreakers else raw,
        "pre_constraint_score": raw,
        "eligible": False if dealbreakers or unmet_qualifications else None,
        "qualifications": qualifications,
        "qualification_eligibility": qualification_eligibility,
        "weights": weights,
        "dimensions": dimensions,
        "points": weighted,
        "requirements": rows,
        "strong_matches": [r for r in rows if r["result"] == "match"],
        "partial_matches": [r for r in rows if r["result"] == "partial"],
        "gaps": [r for r in rows if r["result"] != "match"],
        "dealbreakers": dealbreakers,
        "negated_excluded_phrases": negated_excluded_phrases,
        "uncertainties": uncertainties,
        "next_action": "Resolve dealbreakers before applying"
        if dealbreakers
        else "Resolve unmet qualifications before applying"
        if unmet_qualifications
        else "Review gaps and eligibility with the candidate",
        "input_sha256": hashlib.sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest(),
        "inputs": snapshot,
    }


# --- Ranking metrics (held-out evaluation harness; label quality is external) --


def precision_at_k(relevance: list[float], k: int, threshold: float = 1.0) -> float:
    """Share of the top ``k`` ranked items meeting the relevance threshold."""
    if k <= 0 or not relevance:
        raise ValueError("precision_at_k needs k > 0 and at least one item")
    top = relevance[: min(k, len(relevance))]
    return round(sum(1 for grade in top if grade >= threshold) / len(top), 4)


def ndcg_at_k(relevance: list[float], k: int) -> float:
    """Normalized discounted cumulative gain at ``k`` (log discount)."""
    import math as _math

    if k <= 0 or not relevance:
        raise ValueError("ndcg_at_k needs k > 0 and at least one item")
    top = relevance[: min(k, len(relevance))]
    dcg = sum(grade / _math.log2(pos + 1) for pos, grade in enumerate(top, start=2))
    ideal = sorted(relevance, reverse=True)[: min(k, len(relevance))]
    idcg = sum(grade / _math.log2(pos + 1) for pos, grade in enumerate(ideal, start=2))
    if idcg <= 0:
        return 0.0
    return round(dcg / idcg, 4)
