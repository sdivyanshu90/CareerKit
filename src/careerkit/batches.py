"""Find fresh opportunities for review, or resume one named private search run."""

import hashlib
import json
import re
import sqlite3
import stat
import uuid
from collections import Counter
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import typer
from bs4 import BeautifulSoup
from pydantic import BaseModel, Field

from careerkit.eligibility import advertised_route, india_route
from careerkit.jobs import (
    AshbyProvider,
    FreehireProvider,
    GreenhouseProvider,
    LeverProvider,
    anchored_posting,
    canonical_url,
    filter_jobs,
    import_url,
    posting_key,
)
from careerkit.matching import evaluate
from careerkit.models import Job, Status, now
from careerkit.portal import WORKFLOW as PORTAL_WORKFLOW
from careerkit.security import FetchError, clean_text, safe_fetch
from careerkit.storage import (
    Store,
    check_database_path,
    private_dir,
    validate_storage_root,
    write_private,
)


def identities(data: dict, *, role_alias: bool = True, lookup: bool = False) -> set[str]:
    company = data.get("company") or data.get("employer")
    title = data.get("title") or data.get("role")
    url = data.get("source_url") or data.get("apply_url") or data.get("url")
    keys = set()
    anchored = False
    if isinstance(url, str) and url:
        try:
            parts = urlsplit(url)
            if parts.scheme in ("http", "https") and parts.hostname:
                canonical = canonical_url(url)
                anchored = bool(urlsplit(canonical).fragment)
                key = posting_key(canonical, company, title)
                keys.add(key)
                keys.add("fingerprint:" + hashlib.sha256(key.encode()).hexdigest())
        except ValueError:
            pass  # A malformed legacy URL may still have a usable employer and title.
    # Aggregators can give the same requisition different listing URLs or titles.
    destination = data.get("apply_url")
    if isinstance(destination, str) and destination != url:
        keys.update(
            identities(
                {"source_url": destination, "company": company, "title": title}, role_alias=False
            )
        )
    if role_alias and isinstance(company, str) and isinstance(title, str):
        employer, role = (" ".join(value.casefold().split()) for value in (company, title))
        if employer and employer != "unknown" and role:
            # Two explicit anchors may distinguish identical titles. An older
            # record without an anchor still excludes its employer/title alias.
            label = f"{employer}\t{role}"
            if lookup or not anchored:
                keys.add(f"role:{label}")
            if (lookup and not anchored) or (not lookup and anchored):
                keys.add(f"anchored-role:{label}")
    job_id = data.get("job_id") or data.get("tracker_job_id") or data.get("id")
    if isinstance(job_id, str) and job_id:
        keys.add(f"id:{job_id}")
    return keys


def _read_json(path: Path, limit: int = 16 * 1024 * 1024):
    info = path.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_size > limit
        or any(parent.is_symlink() for parent in path.parents)
    ):
        raise ValueError("Expected a regular private checkpoint")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except RecursionError as exc:
        raise ValueError("Checkpoint nesting limit exceeded") from exc


def _history_issue(issues: list[str] | None, label: str) -> None:
    if issues is None:
        raise ValueError(f"Unreadable history: {label}")
    if label not in issues:
        issues.append(label)


def _history_rows(rows, keys: set[str], issues: list[str] | None, label: str) -> None:
    if not isinstance(rows, list):
        _history_issue(issues, label)
        return
    for row in rows:
        row_keys = identities(row) if isinstance(row, dict) else set()
        if not row_keys:
            _history_issue(issues, label)
        keys.update(row_keys)


def _prior_selections(data, keys: set[str], issues: list[str] | None, label: str) -> None:
    if not isinstance(data, dict):
        _history_issue(issues, label)
        return
    for field in ("review", "parked", "handled"):
        rows = data.get(field, [] if field == "handled" else None)
        _history_rows(rows, keys, issues, label)


def _tracker_history(db, issues: list[str] | None) -> tuple[set[str], set[str], set[str]]:
    # Old stores may predate receipts or structured events. Read submission state
    # independently from posting JSON so one damaged posting cannot hide its peers.
    receipt_jobs = set()
    if db.execute("PRAGMA table_info(submission_receipts)").fetchone():
        receipt_jobs = {
            row[0] for row in db.execute("SELECT DISTINCT job_id FROM submission_receipts")
        }
    attempted = set()
    if any(row[1] == "details" for row in db.execute("PRAGMA table_info(events)")):
        attempted = {
            row[0]
            for row in db.execute(
                "SELECT DISTINCT job_id FROM events WHERE CASE WHEN json_valid(details) THEN "
                "json_extract(details, '$.workflow') = 'browser-otp-v1' OR "
                "(json_extract(details, '$.workflow') = ? AND "
                "json_extract(details, '$.state') != 'plan_created') END",
                (PORTAL_WORKFLOW,),
            )
        }
    keys = set()
    handled = set(receipt_jobs)
    damaged = 0
    for job_id, fingerprint, data, applied, status in db.execute(
        "SELECT a.job_id, j.fingerprint, j.data, a.applied_at, a.status "
        "FROM applications a JOIN jobs j ON a.job_id=j.id"
    ):
        if applied or status in (
            Status.applied,
            Status.interviewing,
            Status.offer,
            Status.rejected,
        ):
            handled.add(job_id)
        if (
            status in (Status.discovered, Status.shortlisted)
            and job_id not in handled
            and job_id not in attempted
        ):
            continue
        keys.update((f"id:{job_id}", f"fingerprint:{fingerprint}"))
        try:
            record = json.loads(data)
            if not isinstance(record, dict):
                raise ValueError("Expected a posting")
            keys.update(identities(record))
        except (ValueError, TypeError, RecursionError):
            damaged += 1
    if damaged:
        _history_issue(issues, f"careerkit.sqlite3 ({damaged} unreadable posting records)")
    return keys, handled, attempted


def historical_keys(root: Path, issues: list[str] | None = None) -> set[str]:
    """Exclude previously prepared or attempted roles only in an explicitly chosen history."""
    validate_storage_root(root)
    if not root.is_dir():
        raise ValueError("Historical application directory does not exist")
    keys = set()
    db_file = root / "careerkit.sqlite3"
    if db_file.exists() or db_file.is_symlink():
        try:
            check_database_path(db_file)
            with closing(sqlite3.connect(db_file.absolute().as_uri() + "?mode=ro", uri=True)) as db:
                tracked, _, _ = _tracker_history(db, issues)
                keys.update(tracked)
        except (sqlite3.Error, OSError, ValueError):
            _history_issue(issues, db_file.name)
    names = {
        "receipt.json",
        "delivery.json",
        "progress.json",
        "portal-attempt.json",
        "manifest.json",
        "run.json",
    }
    for path in root.rglob("*.json"):
        if path.name not in names and not path.name.endswith("-receipt.json"):
            continue
        label = str(path.relative_to(root))
        try:
            data = _read_json(path)
        except (OSError, ValueError):
            _history_issue(issues, label)
            continue
        if path.name == "run.json":
            _prior_selections(data, keys, issues, label)
            continue
        if path.name == "progress.json" and isinstance(data, dict):
            for field, value in data.items():
                if not isinstance(value, list):
                    continue
                if field in {
                    "excluded",
                    "replacement_screening",
                    "target_history",
                    "today_exclusions",
                } or field.startswith("fresh_search_runs_"):
                    # These sections also contain explanatory entries with no job identity.
                    for row in value:
                        if isinstance(row, dict):
                            keys.update(identities(row))
                else:
                    _history_rows(value, keys, issues, label)
            continue
        _history_rows(data if isinstance(data, list) else [data], keys, issues, label)
    return keys


def checkpoint(folder: Path, state: dict) -> None:
    write_private(folder / "run.json", json.dumps(state, ensure_ascii=False, indent=2) + "\n")


def live_search(config: dict, term: str) -> list[Job]:
    if config["provider"] == "freehire":
        return config["_catalogue"].search(
            term,
            countries=config["countries"] or None,
            seniority=config.get("seniority") or None,
            limit=config["limit"],
            offset=config["offset"],
            work_mode=config.get("work_mode") or None,
        )
    if config.get("index_first"):
        return GreenhouseProvider().search_index(term, config["role"], min(config["limit"], 20))
    if config["provider"] == "greenhouse":
        provider = GreenhouseProvider()
    elif config["provider"] == "ashby":
        provider = AshbyProvider()
    else:
        provider = LeverProvider(europe=config["provider"] == "lever-eu")
    jobs = provider.search(term)
    for job in jobs:
        if job.company == "Unknown":
            job.company = term  # The requested employer board owns the posting.
    return jobs


def _listing_restriction(source: str, url: str | None) -> str | None:
    if isinstance(source, str) and "linkedin" in source.casefold():
        return "LinkedIn source"
    if not isinstance(url, str) or not url or len(url) > 4096:
        return "Missing HTTPS employer posting"
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").encode("idna").decode("ascii").lower().rstrip(".")
        if host in ("linkedin.com", "lnkd.in") or host.endswith((".linkedin.com", ".lnkd.in")):
            return "LinkedIn source"
        if (
            parts.scheme != "https"
            or not host
            or parts.username is not None
            or parts.password is not None
            or parts.port not in (None, 443)
            or re.search(r"[\s\\]", url)
            or clean_text(url) != url
        ):
            return "Missing HTTPS employer posting"
    except ValueError:
        return "Missing HTTPS employer posting"
    return None


def check_listing(job: Job) -> str | None:
    """Require a role-specific listing with an application route for catalogue rows."""
    if reason := _listing_restriction(job.source, job.source_url):
        return reason
    if job.source.startswith(("greenhouse:", "ashby:")) or job.source == "lever":
        return None  # An employer's public jobs endpoint returned this role in this run.
    response = safe_fetch(job.source_url, respect_robots=True)
    section = anchored_posting(response.text, job.source_url)
    soup = BeautifulSoup(section[0] if section else response.text, "html.parser")
    for tag in soup(["script", "style", "template"]):
        tag.decompose()
    text = " ".join(soup.stripped_strings).casefold()
    if any(
        w in text
        for w in (
            "no longer accepting",
            "position has been filled",
            "job has expired",
            "no open roles",
            "verify you are human",
            "sign in to apply",
        )
    ):
        return "Closed posting or access gate"
    headings = (
        [section[1].casefold()]
        if section
        else [" ".join(node.stripped_strings).casefold() for node in soup.select("h1, title")]
    )
    if not any(job.title.casefold() in h for h in headings):
        return "Employer page did not identify the requested role"
    actions = soup.select("a, button, input[type=submit]")
    apply_control = any(
        re.search(
            r"\bapply\b|submit application", (a.get("value") or a.get_text(" ", strip=True)), re.I
        )
        for a in actions
    )
    application_email = any(
        link.get("href", "").lower().startswith("mailto:") for link in soup.select("a[href]")
    ) and any(
        phrase in text
        for phrase in ("send your cv", "send your resume", "send your résumé", "email your")
    )
    if not apply_control and not application_email:
        return "Application route unverified"
    return None


def screening_reason(job: Job, result: dict, coverage: float) -> str | None:
    if result["eligible"] is False:
        return "Unmet hard constraint or qualification"
    if not job.required:
        return "No structured required skills"
    if result["qualification_eligibility"] == "unknown":
        return "Required qualification lacks evidence"
    if result["dimensions"]["required"] < coverage or not any(
        match["dimension"] == "required" for match in result["strong_matches"]
    ):
        return "Insufficient required-skill evidence"
    return None


def enrich_requirements(job: Job) -> Job:
    """Recover requirements only from the same public posting with a matching title."""
    refreshed = import_url(job.source_url)
    if (
        not refreshed.required
        or " ".join(refreshed.title.casefold().split()) != " ".join(job.title.casefold().split())
        or canonical_url(refreshed.source_url) != canonical_url(job.source_url)
    ):
        return job
    # Keep catalogue facts and restrictions alongside the newly sourced evidence.
    return Job.model_validate(
        {
            **job.model_dump(),
            "description": job.description + "\n\nEmployer posting:\n" + refreshed.description,
            "required": refreshed.required,
            "preferred": list(dict.fromkeys(job.preferred + refreshed.preferred)),
            "warnings": job.warnings
            + refreshed.warnings
            + ["Requirements enriched from the employer posting."],
        }
    )


class _RankedPosting(BaseModel):
    job: Job
    score: float = Field(strict=True, ge=0, le=100)
    matches: list[str]
    gaps: list[str]


def _recovery_note(state: dict, note: str) -> None:
    notes = state.setdefault("recovery_notes", [])
    if note not in notes:
        notes.append(note)


def _restore_source(state: dict, folder: Path, index: int) -> tuple[list[_RankedPosting], set[str]]:
    snapshot = folder / f"source-{index}.json"
    try:
        rows = _read_json(snapshot, 64 * 1024 * 1024)
        if not isinstance(rows, list):
            raise ValueError("Expected a list of postings")
    except (OSError, ValueError):
        _recovery_note(
            state, f"{snapshot.name} is unreadable. Start a fresh search to recover this source."
        )
        return [], set()

    recovered = []
    damaged = 0
    for row in rows:
        try:
            posting = _RankedPosting.model_validate(row)
            if "id" not in posting.job.model_fields_set:
                raise ValueError("Missing saved job ID")
        except (ValueError, RecursionError):
            damaged += 1
            continue
        if _listing_restriction(posting.job.source, posting.job.source_url):
            continue
        # Older snapshots also counted full matches on preferred skills.
        matched = {" ".join(item.casefold().split()) for item in posting.matches}
        if any(" ".join(item.casefold().split()) in matched for item in posting.job.required):
            recovered.append(posting)
    if damaged:
        _recovery_note(
            state,
            f"{snapshot.name} contained {damaged} unreadable posting records. Other rows were recovered.",
        )

    seen_file = folder / f"seen-{index}.json"
    try:
        seen = _read_json(seen_file)
        if not isinstance(seen, list) or not all(isinstance(item, str) for item in seen):
            raise ValueError("Expected saved posting identities")
        if not damaged:
            return recovered, set(seen)
    except (OSError, ValueError):
        _recovery_note(
            state, f"{seen_file.name} is unreadable. Duplicate checks use the recovered postings."
        )
    return recovered, {
        posting_key(row.job.source_url, row.job.company, row.job.title) for row in recovered
    }


def search_sources(state: dict, folder: Path, profile, occupied: set[str]) -> list[_RankedPosting]:
    config = state["config"]
    seen = set()
    pool = []
    fallback = state.setdefault("review_only", [])
    terms = config["terms"]
    catalogue = FreehireProvider()
    pages = config.get("pages", 1) if config["provider"] == "freehire" else 1
    catalogue_size = len(terms) * pages
    boards = config.get("watched_boards", [])
    for index in range(catalogue_size + len(boards)):
        page, term_index = divmod(index, len(terms))
        term = terms[term_index]
        source = config
        if index >= catalogue_size:
            board = boards[index - catalogue_size]
            source = {**config, "provider": board["provider"]}
            term = board["board"]
            page = 0
        if page:
            previous = state["sources"].get(str(index - len(terms)), {})
            if not previous.get("has_more"):
                continue
        key = str(index)
        seen_file = folder / f"seen-{index}.json"
        if key in state["sources"]:
            if state["sources"][key]["state"] == "searched":
                previous, stored_keys = _restore_source(state, folder, index)
                pool.extend(previous)
                seen.update(stored_keys)
            continue
        snapshot = []
        source_keys = set()
        counts = Counter()
        unique = 0
        try:
            jobs = live_search(
                {**source, "_catalogue": catalogue, "offset": page * config["limit"]}, term
            )
            page_signature = hashlib.sha256(
                json.dumps(sorted(str(getattr(job, "source_url", "")) for job in jobs)).encode()
            ).hexdigest()
            repeated_page = any(
                state["sources"].get(str(prior), {}).get("signature") == page_signature
                for prior in range(term_index, index, len(terms))
            )
            exclusions = []
            enrichment_reads = 0

            def exclude(job, reason):
                counts[reason] += 1
                exclusions.append({"id": job.id, "url": job.source_url, "reason": reason})

            for job in jobs:
                try:
                    data = job.model_dump()
                    job = Job.model_validate(data)
                    if restriction := _listing_restriction(job.source, job.source_url):
                        exclude(job, restriction)
                        continue
                    keys = identities(data, lookup=True)
                    # An unverified copy of a role on another URL must not eclipse
                    # an accessible employer posting. Role aliases are checked again
                    # against applications and the verified review queue.
                    url_key = posting_key(job.source_url, job.company, job.title)
                    if url_key in seen or url_key in source_keys:
                        exclude(job, "Repeated result in this search")
                        continue
                    unique += 1
                    source_keys.add(url_key)
                    if index >= catalogue_size and not any(
                        role.casefold() in job.title.casefold() for role in terms
                    ):
                        exclude(job, "Outside requested role terms")
                        continue
                    if config["provider"] != "freehire" and not filter_jobs(
                        [job], role=config["role"], location=config.get("location", "")
                    ):
                        exclude(job, "Outside requested board title or location")
                        continue
                    if keys & occupied:
                        exclude(job, "Previously considered role")
                        continue
                    if (
                        job.source.startswith("freehire:")
                        and not job.required
                        and enrichment_reads < config.get("enrich", 0)
                        and (urlsplit(job.source_url).hostname or "").lower()
                        not in {"freehire.me", "www.freehire.me"}
                    ):
                        enrichment_reads += 1
                        try:
                            job = enrich_requirements(job)
                        except (ValueError, OSError):
                            pass  # Retain the catalogue row for manual review.
                    result = evaluate(profile, job)
                    reason = screening_reason(job, result, config["coverage"])
                    access = (
                        india_route(job, config.get("current_city"))
                        if config.get("india_eligible")
                        else None
                    )
                    if access and access["status"] == "ineligible":
                        reason = "Advertised location or authorization restriction"
                    elif access and access["status"] == "unknown" and not reason:
                        reason = "International eligibility needs verification"
                    if reason:
                        exclude(job, reason)
                        if access:
                            exclusions[-1]["access"] = access
                        if reason in (
                            "No structured required skills",
                            "Required qualification lacks evidence",
                            "International eligibility needs verification",
                        ):
                            fallback.append(
                                {
                                    "job_id": job.id,
                                    "company": job.company,
                                    "title": job.title,
                                    "source": job.source,
                                    "source_url": job.source_url,
                                    "reason": reason,
                                    **({"access": access} if access else {}),
                                }
                            )
                        continue
                    snapshot.append(
                        _RankedPosting(
                            job=job,
                            score=result["score"],
                            gaps=[r["requirement"] for r in result["gaps"]],
                            matches=[r["requirement"] for r in result["strong_matches"]],
                        )
                    )
                except (
                    ValueError,
                    KeyError,
                    TypeError,
                    AttributeError,
                    OverflowError,
                    RecursionError,
                ):
                    counts["Malformed posting"] += 1
                    job_id = getattr(job, "id", None)
                    state["skipped"].append(
                        {
                            "job_id": job_id if isinstance(job_id, str) else "unknown",
                            "reason": "Malformed posting",
                        }
                    )
        except (
            OSError,
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            OverflowError,
            RecursionError,
        ) as exc:
            detail = (
                " ".join(clean_text(str(exc)).split())[:180]
                if isinstance(exc, FetchError)
                else f"Source could not be read ({type(exc).__name__})"
            )
            state["sources"][key] = {"state": "blocked", "reason": detail}
            if source["provider"] == "freehire" and re.search(
                r"\brate(?:[ -]limit| budget)|\b429\b", str(exc), re.I
            ):
                for remaining in range(index + 1, len(terms) * pages):
                    state["sources"][str(remaining)] = {
                        "state": "deferred",
                        "reason": "Provider rate limit; use a later search",
                    }
        else:
            write_private(
                folder / f"source-{index}.json", json.dumps([r.model_dump() for r in snapshot])
            )
            write_private(seen_file, json.dumps(sorted(source_keys)))
            write_private(folder / f"exclusions-{index}.json", json.dumps(exclusions))
            pool.extend(snapshot)
            seen.update(source_keys)
            state["sources"][key] = {
                "state": "searched",
                "found": len(jobs),
                "enrichment_reads": enrichment_reads,
                "signature": page_signature,
                "has_more": not repeated_page
                and (catalogue.raw_page_size or len(jobs)) >= config["limit"],
                "unique": unique,
                "eligible": len(snapshot),
                "exclusions": dict(counts),
            }
        checkpoint(folder, state)
    return sorted(pool, key=lambda candidate: -candidate.score)


def prior_roles(runs: Path, state: dict, issues: list[str]) -> set[str]:
    occupied = set()
    for path in runs.glob("*/run.json"):
        label = str(path.relative_to(runs))
        try:
            existing = _read_json(path)
        except (OSError, ValueError):
            _history_issue(issues, label)
            continue
        _prior_selections(existing, occupied, issues, label)
    if history := state["config"].get("history_root"):
        occupied.update(historical_keys(Path(history), issues))
    state["history_issues"] = issues
    return occupied


def _search_profile_digest(profile):
    # Residence annotates results and does not change search scope or professional fit.
    payload = profile.model_dump_json(
        exclude={"revision": True, "preferences": {"residence_countries"}}
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def process(
    state: dict, folder: Path, store: Store, park: list[str], *, slots: int | None = None
) -> None:
    profile = store.profile()
    if state["profile_sha256"] not in {
        _search_profile_digest(profile),
        hashlib.sha256(profile.model_dump_json().encode()).hexdigest(),
    }:
        raise ValueError(
            "Candidate profile changed. Start a fresh search to evaluate current evidence."
        )
    issues = []
    with store.connect() as db:
        occupied, handled_jobs, attempted = _tracker_history(db, issues)
        closed = {
            row[0]
            for row in db.execute(
                "SELECT job_id FROM applications WHERE status IN ('archived','withdrawn')"
            )
        }
    parkable = {row["job_id"] for row in state["review"] + state["parked"]}
    for job_id in park:
        if job_id not in parkable:
            raise ValueError(f"Job {job_id} does not belong to this run's review queue")
    for item in list(state["review"]):
        if item["job_id"] in handled_jobs:
            state.setdefault("handled", []).append(item)
            state["review"].remove(item)
        elif item["job_id"] in attempted or item["job_id"] in closed:
            state["parked"].append({**item, "reason": "Attempt already started or role closed"})
            state["review"].remove(item)
        else:
            # A selected posting can be refreshed or damaged independently of
            # the run. Check the saved requirements before offering it again.
            try:
                job = store.job(item["job_id"])
                if job.id != item["job_id"]:
                    raise ValueError("Mismatched saved opportunity")
                reason = _listing_restriction(job.source, job.source_url)
                if not reason and canonical_url(item["source_url"]) != canonical_url(
                    job.source_url
                ):
                    reason = "Saved posting URL changed; verify it in a fresh search"
                if not reason:
                    result = evaluate(profile, job)
                    reason = screening_reason(job, result, state["config"]["coverage"])
                if not reason and state["config"].get("india_eligible"):
                    access = india_route(job, state["config"].get("current_city"))
                    item["access"] = access
                    if access["status"] != "eligible":
                        reason = "Updated posting needs location or sponsorship review"
                if not reason:
                    if not state["config"].get("india_eligible"):
                        item["access"] = advertised_route(
                            job, profile.preferences.residence_countries
                        )
                    item.update(
                        company=job.company,
                        title=job.title,
                        source=job.source,
                        source_url=job.source_url,
                        apply_url=job.apply_url,
                        retrieved_at=job.retrieved_at,
                        score=result["score"],
                        matches=[r["requirement"] for r in result["strong_matches"]],
                        gaps=[r["requirement"] for r in result["gaps"]],
                    )
            except (ValueError, KeyError, TypeError, AttributeError, RecursionError, OverflowError):
                reason = "Saved posting could not be checked"
            if reason:
                state["skipped"].append(
                    {"job_id": item["job_id"], "source_url": item["source_url"], "reason": reason}
                )
                state["review"].remove(item)
    for job_id in park:
        item = next((r for r in state["review"] if r["job_id"] == job_id), None)
        if item:
            state["parked"].append(item)
            state["review"].remove(item)
    checkpoint(folder, state)
    occupied.update(prior_roles(folder.parent, state, issues))
    fallback = []
    for item in state.get("review_only", []):
        if not isinstance(item, dict) or not all(
            isinstance(item.get(field), str) and item[field]
            for field in ("company", "title", "source", "reason")
        ):
            _recovery_note(
                state,
                "Earlier manual-review suggestions lacked a source. A fresh search can rebuild them.",
            )
            continue
        if (
            not _listing_restriction(item["source"], item.get("source_url"))
            and not identities(item, lookup=True) & occupied
        ):
            fallback.append(item)
    state["review_only"] = fallback
    pool = search_sources(state, folder, profile, occupied)
    inspected = {key for row in state["skipped"] for key in identities(row, role_alias=False)}
    in_run = set().union(
        *(identities(r) for r in state["review"] + state["parked"] + state.get("handled", []))
    )
    if slots is None:
        slots = state["config"]["count"] - len(state.get("handled", []))
    for candidate in pool:
        if len(state["review"]) >= slots:
            break
        job = candidate.job
        try:
            data = job.model_dump()
            keys = identities(data, lookup=True)
            if keys & in_run or keys & inspected:
                continue
            reason = "Previously considered role" if keys & occupied else None
            if not reason and state.get("campaign"):
                # A saved source can outlive a correction to the candidate's facts.
                result = evaluate(profile, job)
                reason = screening_reason(job, result, state["config"]["coverage"])
                candidate.score = result["score"]
                candidate.matches = [r["requirement"] for r in result["strong_matches"]]
                candidate.gaps = [r["requirement"] for r in result["gaps"]]
            if not reason:
                reason = check_listing(job)
            if not reason:
                saved, _ = store.save_job(job)
                state["review"].append(
                    {
                        "job_id": saved.id,
                        "company": job.company,
                        "title": job.title,
                        "source": job.source,
                        "source_url": job.source_url,
                        "apply_url": job.apply_url,
                        "retrieved_at": job.retrieved_at,
                        "score": candidate.score,
                        **(
                            {"access": india_route(job, state["config"].get("current_city"))}
                            if state["config"].get("india_eligible")
                            else {
                                "access": advertised_route(
                                    job, profile.preferences.residence_countries
                                )
                            }
                        ),
                        "matches": candidate.matches,
                        "gaps": candidate.gaps,
                    }
                )
                in_run.update(identities(data))
        except FetchError as exc:
            reason = " ".join(clean_text(str(exc)).split())[:180]
        except (
            ValueError,
            OSError,
            KeyError,
            TypeError,
            AttributeError,
            OverflowError,
            RecursionError,
            sqlite3.IntegrityError,
        ) as exc:
            reason = f"Posting could not be verified or saved ({type(exc).__name__})"
        if reason:
            skipped = {
                "job_id": job.id,
                "company": job.company,
                "title": job.title,
                "source_url": job.source_url,
                "reason": reason,
            }
            state["skipped"].append(skipped)
            inspected.update(identities(skipped, role_alias=False))
        checkpoint(folder, state)
    state["review_only"] = [
        item for item in state["review_only"] if not identities(item, lookup=True) & in_run
    ]
    checkpoint(folder, state)


batch_cli = typer.Typer(no_args_is_help=True, help="Search or run a reviewed application campaign.")


class _WatchedBoard(BaseModel):
    provider: Literal["greenhouse", "lever", "lever-eu", "ashby"]
    board: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,100}$")


class _RunSettings(BaseModel):
    provider: Literal["freehire", "greenhouse", "lever", "lever-eu", "ashby"]
    terms: list[str] = Field(min_length=1)
    role: str = ""
    location: str = ""
    index_first: bool = False
    india_eligible: bool = False
    current_city: str | None = None
    countries: list[str] = []
    work_mode: list[str] = []
    seniority: list[str] = []
    enrich: int = Field(default=0, ge=0, le=10)
    pages: int = Field(default=1, ge=1, le=10)
    limit: int = Field(ge=1, le=200)
    count: int = Field(ge=1)
    coverage: float = Field(gt=0, le=1)
    history_root: str | None = None
    watched_boards: list[_WatchedBoard] = []


class _SearchedSource(BaseModel):
    state: Literal["searched"]
    found: int = Field(ge=0)
    unique: int = Field(default=0, ge=0)
    exclusions: dict[str, int] = {}


class _BlockedSource(BaseModel):
    state: Literal["blocked", "deferred"]
    reason: str


class _SavedDecision(BaseModel):
    job_id: str
    reason: str = ""


class _Selection(_SavedDecision):
    job_id: str = Field(pattern=r"^[a-zA-Z0-9_-]+$")
    company: str
    title: str
    source_url: str
    score: float = Field(ge=0, le=100)


class _CampaignStep(BaseModel, extra="forbid"):
    job_id: str = Field(pattern=r"^[a-zA-Z0-9_-]+$")
    stage: Literal[
        "package_review", "revision_required", "portal_ready", "mapping_required", "plan_review"
    ]
    version: int = Field(ge=1)
    company: str
    title: str
    package_sha256: str
    application_url: str
    export_dir: str | None = None
    validation: dict | None = None
    descriptor: str | None = None
    mapping: str | None = None
    missing: list[str] = []
    plan_path: str | None = None
    review_path: str | None = None
    plan_sha256: str | None = None
    review_sha256: str | None = None
    form_sha256: str | None = None


class _QuietDecision(BaseModel):
    stage: str = Field(min_length=1)
    at: str
    score: float = Field(ge=0, le=100)


class _QuietState(BaseModel, extra="forbid"):
    permit: str | None = Field(pattern=r"^[a-f0-9]{64}$")
    stage: str = Field(min_length=1)
    jobs: dict[str, _QuietDecision]
    announced_at: str | None = None


class _RunCheckpoint(BaseModel):
    version: Literal[1]
    id: str
    profile_sha256: str
    config: _RunSettings
    sources: dict[str, _SearchedSource | _BlockedSource]
    review: list[_Selection]
    parked: list[_Selection]
    handled: list[_Selection] = []
    skipped: list[_SavedDecision]
    review_only: list = []
    recovery_notes: list[str] = []
    linked_runs: list[str] = []
    campaign: bool = False
    current: _CampaignStep | None = None
    quiet: _QuietState | None = None


def _read_run(path: Path, run_id: str) -> dict:
    try:
        state = _read_json(path)
        saved = _RunCheckpoint.model_validate(state, strict=True)
        if "created" in state and (
            not isinstance(state["created"], str)
            or datetime.fromisoformat(state["created"]).tzinfo is None
        ):
            raise ValueError("Invalid creation timestamp")
        if "current" in state and not isinstance(state["current"], dict):
            raise ValueError("Invalid campaign stage")
        if "quiet" in state and (not saved.quiet or not saved.campaign):
            raise ValueError("Invalid quiet campaign")
        if saved.id != run_id or saved.sources.keys() - {
            str(i)
            for i in range(
                len(saved.config.terms) * saved.config.pages + len(saved.config.watched_boards)
            )
        }:
            raise ValueError("Mismatched run or source")
    except (OSError, ValueError, RecursionError) as exc:
        raise ValueError(
            "The run checkpoint is unreadable. Start a fresh search to continue."
        ) from exc
    # Retain the original decisions and optional metadata from older releases.
    state["config"] = {**state["config"], **saved.config.model_dump()}
    return state


def run_folder(store: Store, run_id: str) -> Path:
    if not re.fullmatch("[0-9a-f]{32}", run_id):
        raise ValueError("Use the run ID printed by a previous search")
    return store.root / "batches" / run_id


def load_run(store: Store, run_id: str) -> dict:
    path = run_folder(store, run_id) / "run.json"
    if path.is_symlink() or path.parent.is_symlink() or not path.is_file():
        raise ValueError("Unknown or invalid run ID")
    return _read_run(path, run_id)


@contextmanager
def batch_lock(store: Store):
    runs = private_dir(store.root / "batches")
    lock = runs / "batch-lock.sqlite3"
    check_database_path(lock)
    # A crash releases this mutex. Atomic per-role checkpoints survive.
    with closing(sqlite3.connect(lock, timeout=1)) as db:
        db.execute("BEGIN IMMEDIATE")
        yield


def run_batch(
    config: dict | None, run_id: str, park: list[str], *, apply: bool = False, quiet: bool = False
) -> None:
    store = Store()
    folder = run_folder(store, run_id)
    with batch_lock(store):
        if config is None:
            state = load_run(store, run_id)
        else:
            # Snapshot only boards the user already follows. A scoped catalogue
            # search must never silently broaden its filters on another provider.
            if (
                quiet
                and config["provider"] == "freehire"
                and not any(config.get(key) for key in ("countries", "seniority", "work_mode"))
            ):
                with store.connect() as db:
                    config["watched_boards"] = [
                        dict(row)
                        for row in db.execute(
                            "SELECT provider,board FROM watched_boards ORDER BY provider,board"
                        )
                    ]
            state = {
                "version": 1,
                "id": run_id,
                "created": now(),
                "config": config,
                "profile_sha256": _search_profile_digest(store.profile()),
                "sources": {},
                "review": [],
                "skipped": [],
                "parked": [],
                "handled": [],
                "history_issues": [],
                "recovery_notes": [],
                "campaign": apply,
            }
            checkpoint(folder, state)
        if quiet:
            from careerkit.quiet import start

            if not apply or config is None:
                raise ValueError("Use batch apply --quiet to start a new quiet campaign")
            return start(store, state)
        if state.get("campaign"):
            from careerkit.campaign import advance

            typer.echo(f"Run {run_id}", err=True)
            typer.echo(json.dumps(advance(store, state, park), ensure_ascii=False, indent=2))
            return
        print(f"Run {run_id}", flush=True)
        process(state, folder, store, park)
    searched = [s for s in state["sources"].values() if s["state"] == "searched"]
    raw = sum(s["found"] for s in searched)
    unique = sum(s.get("unique", s["found"]) for s in searched)
    screened = Counter()
    for source in searched:
        screened.update(source.get("exclusions", {}))
    skipped = Counter(r.get("reason", "Unknown") for r in state["skipped"])
    print(
        f"Fetched {raw} provider results, {unique} distinct roles. "
        f"Screening excluded {sum(screened.values())} rows."
    )
    for reason, count in screened.most_common():
        print(f"  {count} × {reason}")
    blocked = sum(source["state"] != "searched" for source in state["sources"].values())
    print(
        f"{len(state['review'])} for review (target {state['config']['count']}), "
        f"{len(state['skipped'])} skipped, {len(state['parked'])} parked, "
        f"{len(state.get('handled', []))} already handled, {blocked} blocked sources."
    )
    if state.get("history_issues"):
        print(
            f"{len(state['history_issues'])} historical files could not be checked. Review the checkpoint before applying."
        )
    for note in state.get("recovery_notes", []):
        print(f"  Recovery: {' '.join(clean_text(note).split())}")
    for reason, count in skipped.most_common(3):
        print(f"  {count} × {reason}")
    for key, source in state["sources"].items():
        if source["state"] != "searched":
            print(
                f"  {state['config']['terms'][int(key) % len(state['config']['terms'])]}: {source['reason']}"
            )
    for item in state["review"][:5]:
        print(f"{item['job_id']}  {item['score']:5.1f}  {item['company']} — {item['title']}")
    if len(state["review"]) > 5:
        print(f"{len(state['review']) - 5} more selections in the private checkpoint.")
    for item in state.get("review_only", [])[:5]:
        print(
            f"Manual review only: {item['company']} — {item['title']} ({item['reason']}) {item['source_url']}"
        )
    if len(state.get("review_only", [])) > 5:
        print(f"{len(state['review_only'])} manual-review leads in the private checkpoint.")
    print(f"Evidence, gaps and exclusions: {folder / 'run.json'}")
    print("Select a job ID for $career-apply.")


def execute(
    config: dict | None, run_id: str, park: list[str], *, apply: bool = False, quiet: bool = False
) -> None:
    try:
        run_batch(config, run_id, park, apply=apply, quiet=quiet)
    except (ValueError, OSError, sqlite3.Error) as exc:
        typer.echo(f"Batch error: {exc}", err=True)
        raise typer.Exit(2) from exc


@batch_cli.command(
    "apply", help="Start a fresh application target and prepare the first package for review."
)
@batch_cli.command("search")
def search(
    ctx: typer.Context,
    quiet: bool = typer.Option(
        False,
        "--quiet",
        help="Application targets only. Prepare silently. Submit only within an explicitly installed permit.",
    ),
    provider: str = typer.Option("freehire", help="freehire, greenhouse, lever, lever-eu or ashby"),
    query: list[str] = typer.Option(None, help="Search terms; repeat for additional queries"),
    india_eligible: bool = typer.Option(
        False,
        "--india-eligible",
        help="Require evidence of India employment, eligible remote work, or overseas visa sponsorship",
    ),
    index_first: bool = typer.Option(
        False, help="Greenhouse indexed title search; reads at most 20 matching details"
    ),
    current_city: str | None = typer.Option(
        None, help="Current city for advertised residency restrictions; requires --india-eligible"
    ),
    country: list[str] = typer.Option(None, help="Freehire country code"),
    work_mode: list[str] = typer.Option(None, help="Freehire work arrangement, e.g. remote"),
    board: list[str] = typer.Option(None, help="Employer board tokens"),
    role: str = typer.Option("", help="Employer board title filter"),
    location: str = typer.Option("", help="Employer board location text, e.g. Bengaluru"),
    seniority: list[str] = typer.Option(None, help="Freehire experience level, e.g. junior"),
    count: int = typer.Option(
        10, min=1, help="Search shortlist size or application receipt target"
    ),
    limit: int = typer.Option(50, min=1, max=200, help="Freehire results per query"),
    enrich: int = typer.Option(
        2, min=0, max=10, help="Employer requirement reads per catalogue page"
    ),
    pages: int = typer.Option(3, min=1, max=10, help="Maximum catalogue pages per query"),
    coverage: float = typer.Option(0.6, min=0.01, max=1, help="Minimum required-skills coverage"),
    history_root: Path | None = typer.Option(None, help="Optional private application history"),
):
    """Run a new live search against the specified sources and checkpoint progress."""
    if provider not in ("greenhouse", "lever", "lever-eu", "ashby", "freehire"):
        raise typer.BadParameter("Choose freehire, greenhouse, lever, lever-eu or ashby")
    if provider == "freehire" and not (query or board or role or location):
        try:
            query = Store().profile().preferences.roles
        except ValueError as exc:
            raise typer.BadParameter(
                "Supply --query or configure target roles in your profile"
            ) from exc
    if provider == "freehire" and (board or role or location or not query):
        raise typer.BadParameter("Freehire requires --query and accepts --country")
    if provider != "freehire" and (query or country or seniority or work_mode or not board):
        raise typer.BadParameter(
            "Employer boards require --board. Use --location for geography and --role for title."
        )
    if index_first and (provider != "greenhouse" or not role.strip()):
        raise typer.BadParameter("--index-first requires --provider greenhouse and --role")
    if current_city and not india_eligible:
        raise typer.BadParameter("--current-city requires --india-eligible")
    terms = query if provider == "freehire" else board
    if any(not term.strip() for term in terms):
        raise typer.BadParameter("Search terms must contain text")
    config = {
        "provider": provider,
        "terms": list(dict.fromkeys(terms)),
        "enrich": enrich,
        "pages": pages if provider == "freehire" else 1,
        "role": role,
        "location": location,
        "countries": country or [],
        "india_eligible": india_eligible,
        "current_city": current_city,
        "index_first": index_first,
        "work_mode": work_mode or [],
        "seniority": seniority or [],
        "limit": limit,
        "count": count,
        "coverage": coverage,
        "history_root": str(history_root.expanduser().absolute()) if history_root else None,
    }
    if quiet and ctx.info_name != "apply":
        raise typer.BadParameter("--quiet requires batch apply")
    execute(config, uuid.uuid4().hex, [], apply=ctx.info_name == "apply", quiet=quiet)


@batch_cli.command("resume")
def resume(
    run_id: str, park: list[str] = typer.Option(None, help="Park a blocked selection by job ID")
):
    """Reopen exactly one saved search. Parking a role selects the next eligible opening."""
    execute(None, run_id, park or [])


@batch_cli.command("uncertain")
def uncertain(
    run_id: str, offset: int = typer.Option(0, min=0), limit: int = typer.Option(5, min=1, max=25)
):
    """Read a bounded page of unresolved leads without fetching postings or changing state."""
    if not re.fullmatch(r"[0-9a-f]{32}", run_id):
        raise typer.BadParameter("Invalid run ID")
    try:
        state = _read_run(Store().root / "batches" / run_id / "run.json", run_id)
    except (ValueError, OSError) as exc:
        raise typer.BadParameter(str(exc)) from exc
    rows = state.get("review_only", [])
    print(
        json.dumps(
            {"total": len(rows), "offset": offset, "rows": rows[offset : offset + limit]},
            ensure_ascii=False,
        )
    )
