"""Grounded extractive drafting, separate review, and immutable revision snapshots."""

import hashlib
import json
import re
from pathlib import Path

from careerkit.matching import evaluate
from careerkit.models import Job, Profile, now
from careerkit.profile import contact_keys, contact_uri_display, is_standalone_contact
from careerkit.storage import Store

SECTIONS = {
    "contact": "Contact",
    "experience": "Experience",
    "achievement": "Achievements",
    "skill": "Skills",
    "education": "Education",
    "certification": "Certifications",
    "project": "Projects",
    "link": "Portfolio",
    "other": "Additional experience",
}

# Bounded default tailoring. Evidence facts (everything except structural
# contact/link facts and auto-added parent context) are capped; a user
# override via ``fact_ids`` is not capped.
MAX_DEFAULT_EVIDENCE_FACTS = 8
MAX_LETTER_EVIDENCE_FACTS = 4
_STRUCTURAL_CATEGORIES = {"contact", "link"}
_DIMENSION_PRIORITY = {"required": 0, "experience": 1, "preferred": 2}


def _support_maps(evaluation: dict) -> tuple[dict, dict]:
    """Map fact id -> [(dimension, requirement), ...] from requirement rows."""
    strong: dict[str, list[tuple[str, str]]] = {}
    partial: dict[str, list[tuple[str, str]]] = {}
    for row in evaluation.get("requirements", []):
        dimension = row.get("dimension", "")
        requirement = row.get("requirement", "")
        for fact_id in row.get("evidence_ids", []):
            strong.setdefault(fact_id, []).append((dimension, requirement))
        for fact_id in row.get("partial_evidence_ids", []):
            partial.setdefault(fact_id, []).append((dimension, requirement))
    return strong, partial


def _weighted(support_entries) -> int:
    return sum(3 - _DIMENSION_PRIORITY.get(dimension, 3) for dimension, _ in support_entries)


def _default_selection(available_facts, evaluation: dict):
    """Select a bounded role-relevant subset using evaluation requirement rows.

    Strong evidence for a row is preferred, then partial evidence for rows
    without strong evidence. Context-only parents (approved parents with no
    direct support) are never selected as standalone evidence; they are added
    later only as parent context for a selected child. Structural
    contact/link facts are retained because a resume needs them. The final
    order is the original profile order so chronology is preserved.
    """
    strong, partial = _support_maps(evaluation)
    parent_ids = {f.parent_id for f in available_facts if f.parent_id}
    profile_index = {f.id: i for i, f in enumerate(available_facts)}

    def is_context_only(fact) -> bool:
        return fact.id in parent_ids and fact.id not in strong and fact.id not in partial

    structural = [f for f in available_facts if f.category in _STRUCTURAL_CATEGORIES]
    relevant = [
        f
        for f in available_facts
        if f.category not in _STRUCTURAL_CATEGORIES
        and (f.id in strong or f.id in partial)
        and not is_context_only(f)
    ]

    def rank(fact):
        strong_entries = strong.get(fact.id, [])
        partial_entries = partial.get(fact.id, [])
        return (
            -_weighted(strong_entries),
            -len(strong_entries),
            -_weighted(partial_entries),
            profile_index[fact.id],
        )

    selected_evidence = sorted(relevant, key=rank)[:MAX_DEFAULT_EVIDENCE_FACTS]
    if not selected_evidence:
        # No requirement support: keep a bounded, non-context fallback so a
        # draft can still be reviewed instead of failing on an empty resume.
        fallback = [
            f
            for f in available_facts
            if f.category not in _STRUCTURAL_CATEGORIES and not is_context_only(f)
        ]
        if not fallback:
            fallback = [
                f for f in available_facts if f.category not in _STRUCTURAL_CATEGORIES
            ] or list(available_facts)
        selected_evidence = fallback[:MAX_DEFAULT_EVIDENCE_FACTS]
    combined = {f.id: f for f in structural}
    for fact in selected_evidence:
        combined[fact.id] = fact
    return sorted(combined.values(), key=lambda f: profile_index[f.id])


def _selection_details(facts, available_facts, evaluation: dict):
    """Explicit, mode-independent reasons for selected and excluded facts."""
    strong, partial = _support_maps(evaluation)
    children: dict[str, list] = {}
    for fact in facts:
        if fact.parent_id:
            children.setdefault(fact.parent_id, []).append(fact)
    parent_ids = {f.parent_id for f in available_facts if f.parent_id}

    def describe(entries):
        ordered = sorted(
            set(entries), key=lambda item: (_DIMENSION_PRIORITY.get(item[0], 3), item[1])
        )
        dimensions = sorted(
            {dimension for dimension, _ in ordered},
            key=lambda dimension: _DIMENSION_PRIORITY.get(dimension, 3),
        )
        # Deduplicate requirement text while preserving priority order.
        requirements = list(dict.fromkeys(requirement for _, requirement in ordered))
        return dimensions, requirements

    selection_reasons = []
    for fact in facts:
        supports: list[str] = []
        partial_supports: list[str] = []
        if fact.id in strong:
            _, supports = describe(strong[fact.id])
        if fact.id in partial:
            _, partial_supports = describe(partial[fact.id])
        if fact.category in _STRUCTURAL_CATEGORIES:
            reason = "Structural contact/link information retained"
        elif fact.id in strong:
            dimensions, requirements = describe(strong[fact.id])
            reason = (
                f"Supports {'/'.join(dimensions)} requirement(s): "
                f"{', '.join(requirements)} (evaluation requirement rows)"
            )
        elif fact.id in partial:
            dimensions, requirements = describe(partial[fact.id])
            reason = (
                f"Partially supports {'/'.join(dimensions)} requirement(s): "
                f"{', '.join(requirements)} (evaluation requirement rows)"
            )
        elif fact.id in children:
            child_ids = ", ".join(child.id for child in children[fact.id])
            reason = f"Parent employment/project context for selected fact(s): {child_ids}"
        else:
            reason = (
                "Retained within the bounded subset; "
                "no direct requirement support found (review relevance)"
            )
        selection_reasons.append(
            {
                "fact_id": fact.id,
                "reason": reason,
                "supports": supports,
                "partial_supports": partial_supports,
            }
        )

    selected_ids = {f.id for f in facts}
    excluded_fact_ids = []
    excluded_reasons = []
    for fact in available_facts:
        if fact.id in selected_ids:
            continue
        excluded_fact_ids.append(fact.id)
        if fact.id in strong or fact.id in partial:
            reason = "Relevant to a requirement but excluded by the bounded selection limit"
        elif fact.id in parent_ids:
            reason = (
                "Context-only fact; retained only as parent context "
                "when a selected child requires it"
            )
        else:
            reason = "Not selected: no strong or partial support in the evaluation requirement rows"
        excluded_reasons.append({"fact_id": fact.id, "reason": reason})
    return selection_reasons, excluded_fact_ids, excluded_reasons


_GERUND_VERBS = {
    "cut": "cutting",
    "reduce": "reducing",
    "raise": "raising",
    "lower": "lowering",
    "increase": "increasing",
    "decrease": "decreasing",
    "eliminate": "eliminating",
    "achieve": "achieving",
    "drop": "dropping",
    "improve": "improving",
    "deliver": "delivering",
    "double": "doubling",
    "shrink": "shrinking",
}


def _gerund(word: str) -> str | None:
    """Deterministic gerund of a past-tense source verb; None when unknown.

    The map covers the documented connective verbs; morphological lookup
    accepts the bare, -d and -ed renderings so the merged bullet never gains a
    token that is not a derived form of the source fact's own verb.
    """
    stem = word.casefold().strip(",;")
    for candidate in (stem, stem[:-1], stem[:-2]):
        if candidate in _GERUND_VERBS:
            return _GERUND_VERBS[candidate]
    return None


def profile_statement(profile: Profile, doc_facts: list | None = None) -> dict | None:
    """A grounded one-line profile summary composed only from approved facts.

    The evidence pool is the document's selected facts when provided (N05: the
    document cannot display a composition whose backing facts it excludes);
    without a selection the effective approved profile is used. Every token
    comes from fact text (skills, employer, achievement clause, date range).
    Connective words are fixed templates; numbers already in the facts may stay
    and none can appear that no source fact contains. Skill and experience
    pieces are verbatim.
    """
    import unicodedata

    facts = doc_facts if doc_facts is not None else profile.effective_approved_facts()
    skills = [f for f in facts if f.category == "skill"]
    if not skills:
        return None
    by_id = {f.id: f for f in facts}
    for achievement in facts:
        if achievement.category != "achievement":
            continue
        employer = by_id.get(achievement.parent_id)
        if employer is None or employer.category != "experience":
            continue
        # Only a documented parent-child relationship supports attributing a
        # result to this job. A nearby project or date is insufficient.
        skill_text = ", ".join(f.text for f in skills)
        statement = f"{skill_text}. {employer.text.rstrip('.')}. {achievement.text}"
        if len(statement) > 300 or any(
            unicodedata.category(char) in {"Cc", "Cf"} for char in statement
        ):
            continue
        return {
            "text": statement,
            "fact_ids": [f.id for f in skills] + [employer.id, achievement.id],
        }
    return None


def _displayed_paraphrase(profile: Profile, fact_source_texts: dict[str, str]) -> dict[str, str]:
    """G07: approved paraphrase text per fact id; source facts stay untouched."""
    shown: dict[str, str] = {}
    for entry in profile.paraphrases:
        if not entry.approved:
            continue
        source = fact_source_texts.get(entry.fact_id)
        if source is None or entry.text.casefold() == source.casefold().strip():
            continue
        shown[entry.fact_id] = entry.text
    return shown


def _requirement_terms(evaluation: dict) -> dict[str, dict]:
    """Reverse strong-match rows into keyed terms with displays and fact ids.

    Terms come from the requirement's distinctive tokens (injection-safe: no raw
    posting phrases are re-emitted). The display case is sourced from the
    requirement text itself (e.g. "SQL" stays uppercase), and only requirements
    with actual matched evidence are included. The bullet text is verbatim
    evidence, so naming the role side never adds a claim.
    """
    mapping: dict[str, dict] = {}
    for row in evaluation.get("requirements", []):
        if row["result"] != "match" or not row["evidence_ids"]:
            continue
        terms = row["components"]["distinctive"]
        if not terms:
            continue
        key = terms[0]
        requirement_text = row["requirement"]
        source_match = re.search(rf"\b{re.escape(key)}\b", requirement_text, re.I)
        display = source_match.group(0) if source_match else key.capitalize()
        entry = mapping.setdefault(key, {"display": display, "fact_ids": []})
        if source_match and entry["display"] == key.capitalize():
            entry["display"] = display
        for fact_id in row["evidence_ids"]:
            if fact_id not in entry["fact_ids"]:
                entry["fact_ids"].append(fact_id)
    return mapping


def _requirement_label_for(fact_id: str, term_map: dict[str, dict]) -> str | None:
    for term, entry in term_map.items():
        if fact_id in entry["fact_ids"]:
            return entry["display"]
    return None


def _letter_bullets(facts, evaluation: dict, available_facts=None, shown: dict | None = None):
    """Role-relevant letter evidence without bare or repeated context.

    Context-only parents are excluded as standalone claims. Each remaining
    fact is used verbatim (truthful qualifiers preserved), duplicate texts
    are emitted once, and a shared parent is mentioned only on the first
    bullet that needs it. Matched requirements tag their evidence bullet
    ("For <term>:") so the letter connects specifics to the role's own terms
    without inventing any claim.
    """
    by_id = {f.id: f for f in facts}
    strong, partial = _support_maps(evaluation)
    term_map = _requirement_terms(evaluation)
    # Context is defined against all approved facts, not only the selected
    # subset: an employer/project heading whose children exist in the
    # approved profile is context-only even if a user selects it alone.
    context_source = available_facts if available_facts is not None else facts
    parent_ids = {f.parent_id for f in context_source if f.parent_id}
    candidates = []
    for index, fact in enumerate(facts):
        if (
            fact.category in _STRUCTURAL_CATEGORIES
            or fact.category == "skill"
            or (fact.category == "other" and is_standalone_contact(fact.text))
        ):
            # Skills live in the opening reflection; restating them as letter
            # evidence was rater-penalized (v4).
            continue
        if fact.id in parent_ids:
            continue
        candidates.append((index, fact))

    def rank(item):
        index, fact = item
        strong_entries = strong.get(fact.id, [])
        partial_entries = partial.get(fact.id, [])
        return (
            -_weighted(strong_entries),
            -len(strong_entries),
            -_weighted(partial_entries),
            index,
        )

    seen_texts: set[str] = set()
    letter_facts = []
    for _, fact in sorted(candidates, key=rank):
        key = " ".join(fact.text.casefold().split())
        if key in seen_texts:
            continue
        seen_texts.add(key)
        letter_facts.append(fact)
        if len(letter_facts) >= MAX_LETTER_EVIDENCE_FACTS:
            break

    bullets = []
    used_parents: set[str] = set()
    for fact in letter_facts:
        chain = []
        parent_id = fact.parent_id
        while parent_id and parent_id in by_id:
            chain.append(by_id[parent_id])
            parent_id = by_id[parent_id].parent_id
        chain.reverse()
        new_parents = [parent for parent in chain if parent.id not in used_parents]
        parent_parts = [parent.text for parent in new_parents]
        claim_text = (shown or {}).get(fact.id, fact.text)
        requirement_label = _requirement_label_for(fact.id, term_map)
        # v11: achievements merge their verbatim clauses into one coherent
        # bullet ("Built X, cutting Y") when the second clause starts with a
        # documented verb; otherwise the v5 two-bullet shape stands.
        if fact.category in {"achievement", "project"} and " and " in claim_text:
            first, second = (clean.strip() for clean in claim_text.split(" and ", 1))
            head = second.split(" ", 1)[0] if second else ""
            stem_or_gerund = _gerund(head)
            if first and stem_or_gerund:
                rest = second.split(" ", 1)[1].strip() if " " in second else ""
                merged_body = f"{first}, {stem_or_gerund} {rest}".strip().rstrip(".,;")
                bullet = " — ".join(parent_parts + [merged_body]) + "."
                if requirement_label:
                    bullet = f"For {requirement_label}: {bullet}"
                bullets.append(bullet)
                used_parents.update(parent.id for parent in chain)
                continue
            if first and not stem_or_gerund:
                bullet = " — ".join(parent_parts + [claim_text])
                if requirement_label:
                    bullet = f"For {requirement_label}: {bullet}"
                bullets.append(bullet)
                used_parents.update(parent.id for parent in chain)
                continue
        bullet = " — ".join(parent_parts + [claim_text])
        if requirement_label and fact.category in {"achievement", "project", "experience", "other"}:
            bullet = f"For {requirement_label}: {bullet}"
        bullets.append(bullet)
        used_parents.update(parent.id for parent in chain)
    return bullets


def digest(package: dict) -> str:
    return hashlib.sha256(
        json.dumps({k: v for k, v in package.items() if k != "version"}, sort_keys=True).encode()
    ).hexdigest()


def _present_contacts(facts):
    """Prefer visible contact text over an equivalent annotation, including in legacy profiles."""
    visible_keys = set()
    targets = {}
    presented = {}
    for fact in facts:
        display = contact_uri_display(fact.text)
        if display is not None and fact.category in {"contact", "link", "other"}:
            targets[fact.id] = display
        elif fact.category == "contact" or (
            fact.category == "other" and is_standalone_contact(fact.text)
        ):
            visible_keys.update(contact_keys(fact.text))
            presented[fact.id] = fact.text

    for fact_id, display in targets.items():
        # Parameters can identify a distinct phone extension or mail target.
        # Only coalesce complete simple targets with exactly matching contacts.
        keys = contact_keys(display) if is_standalone_contact(display) else set()
        if keys and keys <= visible_keys:
            presented[fact_id] = None
        else:
            presented[fact_id] = display
            visible_keys.update(keys)
    return presented


def draft(profile: Profile, job: Job, fact_ids: list[str] | None = None) -> dict:
    available_facts = profile.effective_approved_facts()
    available = {f.id: f for f in available_facts}
    if fact_ids is not None:
        if len(fact_ids) != len(set(fact_ids)):
            raise ValueError("Selection must contain unique fact IDs")
        known = {f.id for f in profile.facts}
        if set(fact_ids) - known:
            raise ValueError("Selection must contain known fact IDs")
        if set(fact_ids) - available.keys():
            raise ValueError(
                "Selection requires effective approval; approve the parent employment/project "
                "context before selecting a child fact"
            )
    # Evaluation uses the whole approved profile, so it can drive default
    # selection before any facts are chosen.
    evaluation = evaluate(profile, job)
    if fact_ids is None:
        facts = _default_selection(available_facts, evaluation)
    else:
        facts = [available[i] for i in fact_ids]
    if not facts:
        raise ValueError("Approve candidate facts before drafting")
    emphasis_ids = [fact.id for fact in facts]
    # Include context even when the user selects only an achievement. An unapproved
    # employer/project heading cannot be silently smuggled into a grounded document.
    selected_ids = {f.id for f in facts}
    for fact in list(facts):
        parent_id = fact.parent_id
        while parent_id:
            if parent_id not in available:
                raise ValueError("Approve parent employment/project context before drafting")
            if parent_id not in selected_ids:
                facts.append(available[parent_id])
                selected_ids.add(parent_id)
            parent_id = available[parent_id].parent_id
    if fact_ids is None:
        # Keep the original order of a dated employment history. Within each
        # section and employer, surface the role's evidence ahead of other facts.
        parent_ids = {fact.parent_id for fact in available_facts if fact.parent_id}
        dated_history = any(
            fact.category == "experience"
            and fact.parent_id is None
            and (fact.id in parent_ids or re.search(r"\b(?:19|20)\d{2}\b", fact.text))
            for fact in available_facts
        )
        rendered = sorted(
            available_facts,
            key=lambda f: (
                False
                if dated_history and f.category == "experience" and f.parent_id is None
                else f.id not in selected_ids
            ),
        )
    else:
        # In explicit mode approval of a profile fact does not select it for
        # this employer. Render only the requested facts and their ancestors.
        rendered = facts
    contact_display = _present_contacts(rendered)
    rendered = [fact for fact in rendered if contact_display.get(fact.id, fact.text) is not None]
    children = {}
    for fact in rendered:
        children.setdefault(fact.parent_id, []).append(fact)
    resume = [f"# {profile.name}"]
    statement = profile_statement(profile, rendered)
    if statement is not None:
        # Grounded narrative (F20 evidence): a one-line profile composed only
        # from approved facts, with traceable fact ids, ahead of the sections.
        resume.append("\n## Profile")
        resume.append(f"- {statement['text']}")

    def emit(fact):
        # F07: a fact with children is an employer/project heading in the
        # document hierarchy, not a standalone claim; render it as a
        # sub-heading with its verified achievements beneath it.
        if children.get(fact.id):
            resume.append(f"\n### {fact.text}")
            for child in children[fact.id]:
                emit(child)
            return
        resume.append(f"- {contact_display.get(fact.id, fact.text)}")

    for category, heading in SECTIONS.items():
        selected = [
            f
            for f in children.get(None, [])
            if ("contact" if f.id in contact_display else f.category) == category
        ]
        if selected:
            resume.append(f"\n## {heading}")
            for fact in selected:
                emit(fact)

    shown = _displayed_paraphrase(profile, {f.id: f.text for f in rendered})
    # Grounded narrative (F20 loss evidence): reflect the requirement terms we
    # actually evidence. Terms come from distinctive requirement tokens only;
    # the bullet text stays verbatim evidence, so nothing is invented.
    term_map = _requirement_terms(evaluation)
    selected_ids = {f.id for f in rendered}
    displays = sorted(
        {
            entry["display"]
            for term, entry in term_map.items()
            if any(fact_id in selected_ids for fact_id in entry["fact_ids"])
        }
    )
    letter_bullets = _letter_bullets(facts, evaluation, available_facts, shown)
    if not letter_bullets:
        # Weak-match fallback (honest, non-empty): render all non-skill
        # approved evidence verbatim so the letter stays grounded and complete
        # even when no requirement matched strongly.
        fallback_facts = [
            fact for fact in rendered if fact.category not in _STRUCTURAL_CATEGORIES | {"skill"}
        ]
        letter_bullets = _letter_bullets(fallback_facts, evaluation, available_facts, shown)
    headline = (
        f"# Application: {job.title} — evidence for {' and '.join(displays[:3])}"
        if displays
        else f"# Application: {job.title}"
    )
    opening = (
        f"\nThe posting asks for {', '.join(displays[:3])}; here is where my experience covers it:"
        if displays
        else f"\nI am applying for the {job.title} role. My relevant experience includes:"
    )
    if not letter_bullets:
        opening = f"\nI am applying for the {job.title} role."
        # A skills-only applicant still gets a complete sentence and evidence;
        # never suggest that a listed skill is professional work experience.
        skills = [f.text for f in rendered if f.category == "skill"]
        if skills:
            opening += " My listed skills include " + ", ".join(skills).rstrip(".") + "."
    letter = [
        headline,
        f"\nDear {job.company} hiring team,",
        opening,
        *[f"\n- {bullet}" for bullet in letter_bullets],
        "\nI would welcome a conversation about the role and how this experience could contribute.",
        f"\nSincerely,\n{profile.name}",
    ]
    selection_reasons, excluded_fact_ids, excluded_reasons = _selection_details(
        facts, available_facts, evaluation
    )
    # Document coverage credits only the facts actually shown to this employer.
    selected_ids = {f.id for f in rendered}
    document_coverage = evaluate(profile, job, fact_ids=selected_ids)
    # N05 keeps guarding the letter: relevant evidence outside the letter's
    # (possibly emphasized) selection is still called out for review.
    omitted = sorted(
        {
            fact_id
            for row in evaluation["requirements"]
            if row["dimension"] in {"required", "preferred", "experience"}
            for fact_id in row["evidence_ids"]
            if fact_id not in {f.id for f in facts}
        }
    )
    omitted_texts = [available[fact_id].text for fact_id in omitted]
    improvements = [r["requirement"] for r in evaluation["gaps"]]
    if omitted_texts:
        improvements.append(
            "Relevant approved evidence is omitted from this letter: "
            + "; ".join(omitted_texts)
            + " — confirm the omission deliberately or include the evidence"
        )
    improvements += [
        "Review chronology, context, grammar and relevance; supply missing details truthfully."
    ]
    return {
        "schema_version": 2,
        "selection_mode": "automatic" if fact_ids is None else "explicit",
        "job_id": job.id,
        "profile": profile.model_dump(),
        "job": job.model_dump(),
        "selected_fact_ids": [f.id for f in rendered],
        "emphasis_fact_ids": emphasis_ids,
        "resume": "\n".join(resume) + "\n",
        "cover_letter": "\n".join(letter) + "\n",
        "claims": [
            {
                "text": f.text,
                "fact_id": f.id,
                "displayed_text": contact_display.get(f.id, shown.get(f.id, f.text)),
            }
            for f in rendered
        ],
        "profile_statement": statement,
        "evaluation": evaluation,
        "document_coverage": document_coverage,
        "improvements": improvements,
        "selection_reasons": selection_reasons,
        "excluded_fact_ids": excluded_fact_ids,
        "excluded_reasons": excluded_reasons,
    }


def review(package: dict, current: Profile | None = None, current_job: Job | None = None) -> dict:
    profile = Profile.model_validate(package["profile"])
    job = Job.model_validate(package["job"])
    if package.get("schema_version") != 2:
        message = (
            "This draft uses an older document format. Create and review a new draft before export."
        )
        return {
            "kind": "deterministic",
            "passed": False,
            "errors": [message],
            "warnings": [],
            "findings": [
                {
                    "type": "factual",
                    "state": "open",
                    "evidence": "schema_version",
                    "message": message,
                }
            ],
            "package_sha256": digest(package),
            "at": now(),
            "human_checks": [],
        }
    explicit_ids = (
        package["emphasis_fact_ids"] if package.get("selection_mode") == "explicit" else None
    )
    expected = draft(profile, job, explicit_ids)
    errors = []
    for field in (
        "resume",
        "cover_letter",
        "claims",
        "profile_statement",
        "evaluation",
        "document_coverage",
        "improvements",
        "selection_reasons",
        "excluded_fact_ids",
        "excluded_reasons",
        "emphasis_fact_ids",
        "selected_fact_ids",
        "selection_mode",
    ):
        if package.get(field) != expected[field]:
            errors.append(
                f"Unsupported changes in {field}; revise approved facts or selection and regenerate"
            )
    if current is not None:
        # Matching uses the whole profile, not just the facts selected for display.
        # Revision numbers and import diagnostics are bookkeeping; every other
        # profile field is conservatively treated as a package dependency.
        bookkeeping = {"revision", "import_warnings"}
        if current.model_dump(exclude=bookkeeping) != profile.model_dump(exclude=bookkeeping):
            errors.append("Profile inputs changed; reevaluate and create a new draft")
    if current_job is not None and current_job != job:
        errors.append("Posting changed; create a new draft against its current requirements")
    warnings = list(package["improvements"])
    # N05 letter-side: with evidence-complete resumes, exclusions can only live
    # in the letter, so emphasis incompleteness drives the review note.
    emphasis_ids = set(package["emphasis_fact_ids"])
    findings = [
        {"type": "factual", "state": "open", "evidence": "package_fields", "message": e}
        for e in errors
    ]
    for row in package.get("evaluation", {}).get("requirements", []):
        if row["evidence_ids"] and any(
            fact_id not in emphasis_ids for fact_id in row["evidence_ids"]
        ):
            message = (
                f"Requirement '{row['requirement']}' has evidence the letter does not "
                "fully carry; confirm the emphasis deliberately before approval"
            )
            warnings.append(message)
            findings.append(
                {
                    "type": "editorial",
                    "state": "open",
                    "evidence": f"letter_emphasis:{row['requirement']}",
                    "message": message,
                }
            )
    if not any(
        f.category == "experience" for f in profile.facts if f.id in package["selected_fact_ids"]
    ):
        message = "No approved work history selected"
        warnings.append(message)
        findings.append(
            {"type": "editorial", "state": "open", "evidence": "claims", "message": message}
        )
    for claim in package["claims"]:
        if (
            claim.get("displayed_text")
            and claim["displayed_text"] != claim["text"]
            and claim["displayed_text"] != contact_uri_display(claim["text"])
        ):
            message = (
                "Paraphrased claim requires the candidate's factual review: "
                f"{claim['displayed_text']}"
            )
            warnings.append(message)
            findings.append(
                {
                    "type": "editorial",
                    "state": "open",
                    "evidence": f"paraphrase:{claim['fact_id']}",
                    "message": message,
                }
            )
    if len({c["text"] for c in package["claims"]}) != len(package["claims"]):
        message = "Repeated claims: remove duplicate facts"
        warnings.append(message)
        findings.append(
            {"type": "editorial", "state": "open", "evidence": "claims", "message": message}
        )
    return {
        "kind": "deterministic",
        "passed": not errors,
        "errors": errors,
        "warnings": warnings,
        "findings": findings,
        "package_sha256": digest(package),
        "at": now(),
        "human_checks": [
            "Factual grounding",
            "Missing requirements",
            "Relevance and clarity",
            "Unsupported claims",
            "Repetition and generic writing",
            "Grammar and presentation",
            "ATS readability",
        ],
    }


def approve_review(
    store: Store,
    job_id: str,
    note: str,
    expected_version: int | None = None,
    expected_sha256: str | None = None,
) -> dict:
    package = store.package(job_id, expected_version)
    checks = review(package, store.profile(), store.job(job_id))
    if not checks["passed"]:
        raise ValueError("Grounding checks failed: " + "; ".join(checks["errors"]))
    actual = digest(package)
    if expected_sha256 is not None and actual != expected_sha256:
        raise ValueError("Displayed package changed; review the current version again")
    return store.approve_package(job_id, package["version"], actual, note)


def export_package(
    store: Store,
    job_id: str,
    max_pages=3,
    font_path=None,
    *,
    version: int | None = None,
    permit_sha256: str | None = None,
) -> dict:
    from careerkit.documents import render_pdf
    from careerkit.storage import private_dir, write_private

    package = store.package(job_id)
    if version is not None and version != package["version"]:
        raise ValueError("A different draft is current; inspect its version before exporting")
    checks = review(package, store.profile(), store.job(job_id))
    reviews = store.reviews(job_id, package["version"])
    if permit_sha256 is not None:
        from careerkit.quiet import verify_package

        verify_package(store, package, permit_sha256)
    elif not checks["passed"] or not any(
        r["kind"] == "human" and r.get("passed") and r["package_sha256"] == digest(package)
        for r in reviews
    ):
        raise ValueError(
            "Current package requires successful review and explicit human approval before export"
        )
    import os
    import shutil
    import tempfile
    from pathlib import Path

    from careerkit.models import uid

    parent = private_dir(store.root / "applications" / job_id / f"v{package['version']}")
    # Publish a complete immutable directory only once all artifacts pass. A failed
    # render leaves earlier exports untouched and cannot expose a partial package.
    stage = Path(tempfile.mkdtemp(prefix=".pending-", dir=parent))
    destination = parent / f"export-{uid()}"
    result = {}
    try:
        for key in ("resume", "cover_letter"):
            result[key] = render_pdf(
                package[key],
                stage / f"{key}.pdf",
                paper_size=package["profile"]["paper_size"],
                max_pages=max_pages,
                font_path=font_path,
            )
            write_private(stage / f"{key}.md", package[key])
        write_private(stage / "evidence.json", json.dumps(package, indent=2))
        write_private(stage / "review.json", json.dumps(reviews, indent=2))
        write_private(stage / "validation.json", json.dumps(result, indent=2))
        # F16: bind each artifact to its SHA-256 so later corruption or manual
        # edits are provably visible instead of silently trusted.
        manifest = {
            "package_sha256": digest(package),
            "artifacts": {
                p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(stage.iterdir())
                if p.is_file()
            },
        }
        write_private(stage / "manifest.json", json.dumps(manifest, indent=2))
        # Render without blocking edits, then publish only while this remains
        # the current approved version. A replacement draft or revoked fact
        # arriving during rendering cannot change what reaches the final path.
        with store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if store.package(job_id)["version"] != package["version"]:
                raise ValueError(
                    "A newer draft was created during export; review it before exporting"
                )
            if not review(package, store.profile(), store.job(job_id))["passed"]:
                raise ValueError("Profile or posting changed during export; review a new draft")
            if permit_sha256 is not None:
                verify_package(store, package, permit_sha256)
            os.replace(stage, destination)
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    return {"directory": str(destination), "version": package["version"], "validation": result}


def verify_export(export_directory: str | Path) -> dict:
    """Verify every expected local artifact against the generated checksum manifest."""
    directory = Path(export_directory).absolute()
    if any(path.is_symlink() for path in (directory, *directory.parents)):
        raise ValueError("Choose the original export directory, without symlinks")
    manifest_path = directory / "manifest.json"
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise ValueError("Verification needs a regular manifest.json in the export directory")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_files = {
        "resume.md",
        "resume.pdf",
        "cover_letter.md",
        "cover_letter.pdf",
        "evidence.json",
        "validation.json",
        "review.json",
    }
    entries = manifest.get("artifacts") if isinstance(manifest, dict) else None
    if not isinstance(entries, dict) or set(entries) != expected_files:
        return {"verified": False, "checked": 0, "mismatches": ["manifest.json"]}
    mismatches = []
    for name in sorted(expected_files):
        path = directory / name
        if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
            mismatches.append(name)
            continue
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != entries[name]:
                mismatches.append(name)
    if "evidence.json" not in mismatches:
        evidence = json.loads((directory / "evidence.json").read_text(encoding="utf-8"))
        if not isinstance(evidence, dict) or digest(evidence) != manifest.get("package_sha256"):
            mismatches.append("package_sha256")
    return {
        "verified": not mismatches,
        "checked": len(expected_files),
        "mismatches": mismatches,
    }
