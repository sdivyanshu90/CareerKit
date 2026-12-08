"""Local employer monitoring and explainable retrieval signals."""

import hashlib
import re
from uuid import uuid4

from careerkit.eligibility import advertised_route, india_route
from careerkit.jobs import AshbyProvider, GreenhouseProvider, LeverProvider, canonical_url
from careerkit.matching import evaluate
from careerkit.models import Job, now

TITLE = re.compile(
    r"\b(?:AI|ML|machine learning|software|backend|back.end|forward.deployed|solutions?|implementation|full.stack|applied AI) (?:development )?engineer\b|\b(?:SDE|FDE|technical consultant)\b",
    re.I,
)
PROJECT = re.compile(
    r"\b(?:LLM gateway|model routing|inference APIs?|LLM inference|model serving|developer sandboxes|code.execution|customer integrations?|technical implementation|deploy with customers|agent evaluation|LLM evaluation|multi.provider failover)\b",
    re.I,
)
PROVIDERS = {
    "greenhouse": GreenhouseProvider,
    "ashby": AshbyProvider,
    "lever": LeverProvider,
    "lever-eu": lambda: LeverProvider(europe=True),
}
METHODS = ("profile", "title", "project", "union", "intersection", "context")
ROUTES = ("all", "india", "worldwide-remote", "sponsored", "unknown")


def senior_title(title):
    return bool(re.search(r"\b(senior|sr|staff|principal|manager|director|lead)\b", title, re.I))


def signals(job: Job) -> dict[str, bool]:
    return {
        "title": bool(TITLE.search(job.title)),
        "project": bool(PROJECT.search(job.description)),
    }


_ADJACENT = re.compile(
    r"\b(?:data|field|platform|integration|application|customer|deployment|cloud|developer experience|infrastructure) (?:solutions? )?engineer\b|\b(?:backend|python|software|full.stack) developer\b",
    re.I,
)
_STACK = re.compile(
    r"\b(?:Python|TypeScript|PostgreSQL|PyTorch|LLMs?|REST APIs?|inference|machine learning|distributed systems|model serving)\b",
    re.I,
)
_YEARS = re.compile(r"\b(\d{1,2})(?:\s*[-–]\s*\d{1,2})?\+?\s*(?:years?|yrs?)\b", re.I)


def context_match(job: Job) -> bool:
    """Early-career retrieval combining role, project and explicit experience evidence."""
    if senior_title(job.title):
        return False
    if not (TITLE.search(job.title) or _ADJACENT.search(job.title)):
        return False
    if not (PROJECT.search(job.description) or _STACK.search(job.description)):
        return False
    for requirement in job.required:
        if re.search(r"\b(?:equivalent|or|preferred|optional)\b", requirement, re.I):
            continue
        years = _YEARS.search(requirement)
        if years and int(years[1]) > 3:
            return False
    return True


def add_board(store, provider, board, reason, source):
    if provider not in PROVIDERS or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", board):
        raise ValueError("Choose a supported provider and a valid employer board identifier")
    with store.connect() as db:
        db.execute(
            """INSERT INTO watched_boards(provider,board,reason,source) VALUES(?,?,?,?)
            ON CONFLICT(provider,board) DO UPDATE SET reason=excluded.reason, source=excluded.source""",
            (provider, board, reason, source),
        )


def refresh(store):
    run = uuid4().hex
    counts = {"new": 0, "changed": 0, "reopened": 0, "unchanged": 0}
    errors = []
    with store.connect() as db:
        boards = db.execute(
            "SELECT provider,board FROM watched_boards ORDER BY provider,board"
        ).fetchall()
    for provider, board in boards:
        try:
            jobs = PROVIDERS[provider]().search(board)
            local = dict.fromkeys(counts, 0)
            with store.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                previous_poll = db.execute(
                    "SELECT checked FROM watched_boards WHERE provider=? AND board=?",
                    (provider, board),
                ).fetchone()[0]
                checked = now()
                seen = set()
                for job in jobs:
                    if not job.source_url:
                        continue
                    url = canonical_url(job.source_url)
                    if url in seen:
                        continue
                    seen.add(url)
                    digest = hashlib.sha256(
                        job.model_dump_json(exclude={"id", "retrieved_at"}).encode()
                    ).hexdigest()
                    old = db.execute(
                        "SELECT digest,last_seen,rowid FROM watched_postings WHERE provider=? AND board=? AND url=? ORDER BY rowid DESC LIMIT 1",
                        (provider, board, url),
                    ).fetchone()
                    state = "new" if not old else "unchanged" if digest == old[0] else "changed"
                    if old and old[1] != previous_poll:
                        state = "reopened"
                    local[state] += 1
                    if state != "unchanged":
                        db.execute(
                            "INSERT INTO watched_postings VALUES(?,?,?,?,?,?,?,?)",
                            (
                                provider,
                                board,
                                url,
                                digest,
                                job.model_dump_json(),
                                run,
                                state,
                                checked,
                            ),
                        )
                    else:
                        db.execute(
                            "UPDATE watched_postings SET last_seen=? WHERE rowid=?",
                            (checked, old[2]),
                        )
                db.execute(
                    "UPDATE watched_boards SET checked=? WHERE provider=? AND board=?",
                    (checked, provider, board),
                )
            for key in counts:
                counts[key] += local[key]
        except (ValueError, OSError) as exc:
            errors.append({"provider": provider, "board": board, "reason": str(exc)[:200]})
    return {"run": run, "boards": len(boards), **counts, "errors": errors}


def results(store, run, method, route, offset, limit, early_career=False, phrases=()):
    if method not in METHODS or route not in ROUTES:
        raise ValueError(f"Choose method from {METHODS} and route from {ROUTES}")
    profile = store.optional_profile()
    roles = profile.preferences.roles if profile else []
    skills = (
        [fact.text for fact in profile.facts if fact.approved and fact.category == "skill"]
        if profile
        else []
    )
    residences = profile.preferences.residence_countries if profile else []
    rows = []
    with store.connect() as db:
        postings = db.execute(
            "SELECT data,change FROM watched_postings WHERE run=? ORDER BY url", (run,)
        )
        for data, change in postings:
            job = Job.model_validate_json(data)
            if early_career and senior_title(job.title):
                continue
            flags = signals(job)
            matched = next(
                (p for p in phrases if p.strip() and p.casefold() in job.description.casefold()),
                None,
            )
            if matched:
                flags["project"] = True
            title_hits = [
                role for role in roles if role.strip() and role.casefold() in job.title.casefold()
            ]
            skill_hits = [
                skill
                for skill in skills
                if re.search(r"(?<!\w)" + re.escape(skill) + r"(?!\w)", job.description, re.I)
            ]
            if not {
                **flags,
                "profile": True,
                "union": any(flags.values()),
                "intersection": all(flags.values()),
                "context": context_match(job) if method == "context" else False,
            }[method]:
                continue
            access = india_route(job) if route == "india" else advertised_route(job, residences)
            group = (
                "india"
                if access["route"] in ("india_location", "india_remote")
                else access["route"]
            )
            if route != "all" and route != group:
                continue
            evidence = PROJECT.search(job.description)
            rows.append(
                {
                    "title": job.title,
                    "company": job.company,
                    "url": job.source_url,
                    "change": change,
                    "signals": flags,
                    **(
                        {"fit_score": evaluate(profile, job)["score"]}
                        if method == "profile" and profile
                        else {}
                    ),
                    "profile_matches": (title_hits + skill_hits)[:5],
                    "phrase": matched or (evidence[0] if evidence else None),
                    "access": access,
                }
            )
    if method == "profile":
        rows.sort(
            key=lambda row: (len(row["profile_matches"]), row.get("fit_score", 0)), reverse=True
        )
    return {"total": len(rows), "rows": rows[offset : offset + limit]}
