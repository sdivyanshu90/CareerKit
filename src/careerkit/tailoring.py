"""Select approved facts for a concise, employer-specific application draft."""

import re
from collections import Counter, defaultdict

from careerkit.matching import _positive_fact_tokens, evaluate, requirement_components
from careerkit.models import Fact, Job, Profile
from careerkit.profile import contact_keys, contact_uri_display, is_standalone_contact

_PROFILE_LINK = re.compile(
    r"https://(?:www\.)?(github\.com|gitlab\.com|linkedin\.com/in)/[\w.-]+/?", re.I
)
_WORK = {"achievement", "experience", "project"}
_PROFESSIONAL = _WORK | {"skill", "education", "certification"}


def _contact_ids(facts: list[Fact]) -> set[str]:
    """Prefer separate facts. Never copy a mixed line with unrelated private text."""
    singles = {}
    pair = None
    for fact in facts:
        if fact.parent_id or fact.category not in {"contact", "link", "other"}:
            continue
        text = fact.text.strip()
        if "?" in text or "#" in text:
            continue
        display = contact_uri_display(text) or text
        parts = re.split(r"\s*[|•;,]\s*", display)
        if not all(is_standalone_contact(part) for part in parts):
            continue
        kinds = {key.split(":", 1)[0] for key in contact_keys(display)}
        if len(parts) == len(kinds) == 1:
            kind = next(iter(kinds))
            if kind not in singles or singles[kind].category != "contact":
                singles[kind] = fact
        elif len(parts) == len(kinds) == 2 and pair is None:
            pair = fact
    if pair and len(singles) < 2:
        return {pair.id}
    return {fact.id for fact in singles.values()}


def _relevance(profile: Profile, job: Job, facts: list[Fact]) -> Counter:
    # Lexical overlap helps rank sparse evidence without changing the saved fit score.
    scores = Counter()
    weights = {"required": 3, "experience": 2, "preferred": 1}
    for row in evaluate(profile, job)["requirements"]:
        weight = weights[row["dimension"]]
        for key in row["evidence_ids"]:
            scores[key] += weight
        for key, credit in row["partial_credits"].items():
            scores[key] += weight * credit
    terms = set()
    for clause in job.required + job.preferred + job.responsibilities:
        terms.update(requirement_components(clause)["distinctive"])
    if not terms:
        terms.update(requirement_components(job.title)["distinctive"])
        terms.update(_positive_fact_tokens(job.description))
    for fact in facts:
        scores[fact.id] += min(5, len(_positive_fact_tokens(fact.text) & terms)) / 10
    return scores


def select_facts(profile: Profile, job: Job) -> list[str]:
    """Return explicit source IDs for draft(), retaining approved context and chronology."""
    facts = profile.effective_approved_facts()
    selected = _contact_ids(facts)
    links = set()
    for fact in facts:
        if fact.category == "link" and not fact.parent_id:
            match = _PROFILE_LINK.fullmatch(fact.text.strip())
            if match and match[1].casefold() not in links and len(links) < 2:
                links.add(match[1].casefold())
                selected.add(fact.id)

    evidence = {fact.id: fact for fact in facts if fact.category in _PROFESSIONAL}
    scores = _relevance(profile, job, list(evidence.values()))
    parents = {fact.parent_id for fact in evidence.values()}
    groups = defaultdict(list)
    for fact in evidence.values():
        if fact.id in parents:
            continue
        chain = [fact.id]
        while parent := evidence[chain[-1]].parent_id:
            if parent not in evidence:
                break
            chain.append(parent)
        else:
            root = evidence[chain[-1]]
            score = scores[fact.id] + sum(scores[key] for key in chain[1:]) / 2
            group = "work" if root.category in _WORK else root.category
            groups[group].append((score, chain))

    # Limit repeated bullets under a single heading and duplicate extracted facts.
    seen = set()
    per_heading = Counter()
    for group, limit in (("work", 6), ("skill", 4), ("education", 2), ("certification", 2)):
        taken = 0
        ranked = sorted(groups[group], key=lambda item: item[0], reverse=True)
        if group == "work":
            # Keep one employment entry even when projects dominate the matches.
            for index, (_, chain) in enumerate(ranked):
                if evidence[chain[-1]].category == "experience":
                    ranked.insert(0, ranked.pop(index))
                    break
        for score, chain in ranked:
            if taken >= limit:
                break
            if not score and group != "education" and (taken or group != "work"):
                break
            text = " ".join(evidence[chain[0]].text.casefold().split())
            if text in seen or per_heading[chain[-1]] >= 3:
                continue
            selected.update(chain)
            per_heading[chain[-1]] += 1
            seen.add(text)
            taken += 1
    return [fact.id for fact in facts if fact.id in selected]
