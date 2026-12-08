"""Conservative posting evidence for a candidate authorized to work in India."""

import re

from careerkit.models import Job

_INDIA = re.compile(
    r"\b(?:India|Bengaluru|Bangalore|Hyderabad|Mumbai|Pune|Chennai|Gurugram|Gurgaon|New Delhi|Noida|Kolkata)\b",
    re.I,
)
_GLOBAL = re.compile(
    r"\b(?:work (?:remotely )?from anywhere in the world|home based\s*[-–]\s*worldwide|(?:remote|remotely)\s*[-–(,:]?\s*(?:globally|worldwide)|(?:globally|worldwide|global) remote (?:role|position|job)|(?:hiring|hire) (?:remotely )?worldwide)\b",
    re.I,
)
_REMOTE_INDIA = re.compile(
    r"\b(?:remote (?:within|in|from|across) India|work remotely from India|India\s*[-–]?\s*remote|remote\s*[-–:(]\s*India)\b",
    re.I,
)
_SPONSOR = re.compile(
    r"\b(?:(?:we (?:offer|provide)|this (?:role|position) (?:offers|provides)) (?:work )?visa sponsorship|(?:work )?visa sponsorship (?:is )?(?:available|provided|offered)|visa sponsorship for candidates relocating|we sponsor (?:work )?visas)\b",
    re.I,
)
_NO_SPONSOR = re.compile(
    r"\b(?:no (?:work )?visa sponsorship|(?:unable|not able) to sponsor|(?:do not|cannot|can't|won't|will not) (?:offer |provide )?(?:(?:visa )?sponsorship|sponsor)|sponsorship (?:is )?(?:not available|unavailable|not provided|not offered)|without (?:the need for )?(?:visa )?sponsorship)\b",
    re.I,
)
_RESTRICTION = re.compile(
    r"\b(?:(?:US|USA|UK|Canada|Europe|EMEA|India)[ -]only|only (?:hire|hiring|available|open|applicants|candidates|within|in|from|residents)|except|excluding|must (?:currently )?(?:reside|live|be based|be located)|must (?:already )?(?:hold|have) (?:existing |valid |current )?(?:work authorization|a work permit|the right to work)|existing (?:work |employment )?authori[sz]ation|authori[sz]ed to work in|restricted to)\b",
    re.I,
)
_CONDITIONAL = re.compile(
    r"\b(?:may|might|if|depending|subject to|occasionally|only|select candidates|at our discretion|not|never|previously|other roles|senior roles|case.by.case|customers|clients|users|partners|employees can travel)\b",
    re.I,
)
_FOREIGN = re.compile(
    r"\b(?:USA|(?-i:US)|United States|UK|United Kingdom|Canada|Germany|France|Japan|Singapore|Australia|Europe|EMEA|European Union)\b",
    re.I,
)
_INDIA_EXCLUDED = re.compile(
    r"\b(?:except|excluding|outside(?: of)?|unavailable in|cannot hire in|not (?:available|hiring) in) India\b",
    re.I,
)


_RESIDENCE = re.compile(
    r"\bmust (?:already |currently )(?:live|reside|be (?:based|located)) in (.+)", re.I
)


def india_route(job: Job, current_city: str | None = None) -> dict[str, str]:
    """Classify advertised access, independently of professional fit or visa adjudication."""
    location = job.location or ""
    clauses = [s.strip() for s in re.split(r"[\n.!;]+|(?<=\?)\s+", job.description) if s.strip()]
    # Some employer pages publish the job location only as a labeled body field.
    if not location:
        location = next(
            (s.partition(":")[2].strip() for s in clauses if re.match(r"^location\s*:", s, re.I)),
            "",
        )
    if not location:
        for clause in clauses:
            office = re.search(
                r"\b(?i:(?:this|the) (?:[A-Za-z-]+ ){0,5}(?:role|position) (?:is )?based in )([A-Z][\w -]{1,60})$",
                clause,
            )
            if office:
                location = office[1].strip()
                break
    # Qualifiers can appear after the main claim. Inspect the whole posting before
    # accepting a positive, and return ambiguity for conflicting requirements.
    restrictions = [s for s in [location, *clauses] if _RESTRICTION.search(s)]
    india = _INDIA.search(location) and not _INDIA_EXCLUDED.search(location)
    remote = next(
        (
            s
            for s in [location, *clauses]
            if "?" not in s and (_REMOTE_INDIA.search(s) or _GLOBAL.search(s))
        ),
        "",
    )
    if (
        re.fullmatch(r"(?:worldwide|global|anywhere)", location.strip(), re.I)
        and job.arrangement == "remote"
    ):
        remote = location
    sponsored = next((s for s in clauses if "?" not in s and _SPONSOR.search(s)), "")
    denied = next((s for s in clauses if _NO_SPONSOR.search(s)), "")
    excluded = next((s for s in [location, *clauses] if _INDIA_EXCLUDED.search(s)), "")
    restriction = next((s for s in restrictions if not _INDIA.search(s) or _FOREIGN.search(s)), "")
    conflict = next((w for w in job.warnings if "location conflict" in w.casefold()), "")

    def result(status, route, evidence):
        return {"status": status, "route": route, "evidence": evidence[:320]}

    for index, clause in enumerate(clauses):
        residence = _RESIDENCE.search(clause)
        if not residence:
            continue
        target = residence[1]
        if "these" in target.casefold() and index:
            target = clauses[index - 1]
        cities = {m.group().casefold() for m in _INDIA.finditer(target)} - {"india"}
        if cities:
            aliases = {"bangalore": "bengaluru", "gurgaon": "gurugram"}
            supplied = (current_city or "").strip().casefold()
            if not supplied:
                return result("unknown", "current_residence_required", clause)
            if aliases.get(supplied, supplied) not in {aliases.get(c, c) for c in cities}:
                # A partial list of parsed cities cannot exclude the candidate on its own.
                return result("unknown", "current_residence_unconfirmed", clause)
    if conflict or (india and excluded):
        return result("unknown", "conflict", conflict or excluded)
    if india and not restriction and not excluded:
        return result(
            "eligible",
            "india_remote"
            if job.arrangement == "remote" or _REMOTE_INDIA.search(location)
            else "india_location",
            location,
        )
    if remote and not (
        excluded
        or restriction
        or job.arrangement == "onsite"
        or _CONDITIONAL.search(remote)
        or (_FOREIGN.search(location) and not india)
    ):
        return result("eligible", "remote_from_india", remote)
    if (
        sponsored
        and not (denied or restriction or _CONDITIONAL.search(sponsored))
        and location
        and not india
        and job.arrangement != "remote"
    ):
        return result("eligible", "visa_sponsorship", sponsored)
    if restriction and _FOREIGN.search(restriction) and not india and not sponsored:
        return result("ineligible", "explicit_restriction", restriction)
    if (restriction and (remote or sponsored)) or (sponsored and denied):
        return result("unknown", "conflict", restriction or denied)
    if (
        excluded
        or (restriction and _FOREIGN.search(restriction))
        or (denied and _FOREIGN.search(location) and job.arrangement == "onsite")
    ):
        return result("ineligible", "explicit_restriction", excluded or restriction or denied)
    return result(
        "unknown",
        "needs_review",
        restriction or sponsored or denied or location or "No stated hiring location",
    )


def advertised_route(job: Job, residences=()) -> dict[str, str]:
    """Describe public geographic scope; residence alone does not prove authorization."""
    location = job.location or ""
    sentences = [s.strip() for s in re.split(r"[\n.!;]+", job.description) if s.strip()]
    lines = [location, *sentences]
    restricted = any(_RESTRICTION.search(s) or _INDIA_EXCLUDED.search(s) for s in lines)
    for line in lines:
        if "?" in line or _CONDITIONAL.search(line):
            continue
        if (
            not restricted
            and job.arrangement != "onsite"
            and (
                _GLOBAL.search(line)
                or (
                    line == location
                    and job.arrangement == "remote"
                    and location.casefold() == "worldwide"
                )
            )
        ):
            return {"status": "advertised", "route": "worldwide-remote", "evidence": line[:320]}
        if _SPONSOR.search(line) and not any(_NO_SPONSOR.search(s) for s in lines):
            return {"status": "advertised", "route": "sponsored", "evidence": line[:320]}
    if any(
        c.strip() and re.search(r"\b" + re.escape(c.strip()) + r"\b", location, re.I)
        for c in residences
    ):
        return {"status": "unverified", "route": "residence_location", "evidence": location}
    return {
        "status": "unknown",
        "route": "unknown",
        "evidence": location or "No explicit hiring location",
    }
