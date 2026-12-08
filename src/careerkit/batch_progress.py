"""Read historical live-application checkpoints without replaying any submission."""

import hashlib
import json
from pathlib import Path

from careerkit.jobs import canonical_url, posting_key


def _read(path: Path) -> bytes:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 10 * 1024 * 1024:
        raise ValueError(f"Expected a regular local file under 10 MiB: {path.name}")
    return path.read_bytes()


def _object(path: Path) -> dict:
    data = json.loads(_read(path))
    if not isinstance(data, dict):
        raise ValueError(f"Expected a JSON object in {path.name}")
    return data


def _text(record: dict, key: str) -> str:
    value = record.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing {key}")
    return value.strip()


def _evidence_key(path: Path, record: dict) -> str:
    if path.name == "delivery.json":
        if record.get("status") != "sent" or record.get("channel") != "email":
            raise ValueError("Missing sent-email record")
        _text(record, "recipient")
        return _text(record, "gmail_message_id")
    if record.get("status") != "employer_confirmed":
        raise ValueError("Missing employer confirmation")
    digest = _text(record, "transcript_sha256")
    lines = record.get("confirmation")
    if (
        not isinstance(lines, list)
        or not all(isinstance(line, str) for line in lines)
        or not any(line.strip() for line in lines)
    ):
        raise ValueError("Missing confirmation text")
    for filename in ("portal-result.txt", "result.txt"):
        transcript = path.with_name(filename)
        if transcript.exists():
            content = _read(transcript)
            if hashlib.sha256(content).hexdigest() == digest and all(
                line.encode("utf-8") in content for line in lines if line.strip()
            ):
                return digest
    raise ValueError("Saved transcript does not match receipt")


def _portal_receipt(path: Path, record: dict, url: str, digest: str) -> bool:
    """Identify the submission channel of an already validated confirmation."""
    if record.get("channel"):
        return record["channel"] == "portal"
    # Some early portal receipts only recorded the channel in sibling evidence.
    transcript = path.with_name("portal-result.txt")
    if transcript.exists() and hashlib.sha256(_read(transcript)).hexdigest() == digest:
        return True
    for name in ("portal-attempt.json", "journal.json"):
        journal = path.with_name(name)
        if not journal.exists():
            continue
        entry = _object(journal)
        if entry.get("channel") not in (None, "portal") or entry.get("tracker_job_id") not in (
            None,
            record["tracker_job_id"],
        ):
            continue
        if name == "journal.json" and not entry.get("resulting_url"):
            continue
        if isinstance(entry.get("url"), str) and canonical_url(entry["url"]) == url:
            return True
    return False


def live_progress(directory: Path) -> dict:
    """Derive totals from durable per-role evidence and check cached ledger figures."""
    root = directory.expanduser().absolute()
    if any(p.is_symlink() for p in (root, *root.parents)):
        raise ValueError("Choose a checkpoint outside symlinked directories")
    ledger = _object(root / "progress.json")
    target = ledger.get("target_new_submissions")
    if type(target) is not int or target < 1:
        raise ValueError("Missing positive target_new_submissions in progress.json")

    instruction = ledger.get("active_search_instruction")
    boards_only = isinstance(instruction, dict) and instruction.get("job_boards_only") is True
    board_confirmations: set[str] = set()
    issues: list[str] = []
    roles: dict[str, dict] = {}
    evidence: dict[str, str] = {}
    sources: dict[str, str] = {}
    uncertain: list[str] = []
    for folder in sorted(root.iterdir()):
        if folder.is_symlink() or not folder.is_dir():
            continue
        for filename, state in (("receipt.json", "confirmed"), ("delivery.json", "sent")):
            path = folder / filename
            if not path.exists():
                continue
            try:
                record = _object(path)
                job_id = _text(record, "tracker_job_id")
                url = canonical_url(_text(record, "source_url"))
                company, title = _text(record, "employer"), _text(record, "title")
                posting = posting_key(url, company, title)
                key = _evidence_key(path, record)
                if sources.get(posting, job_id) != job_id or evidence.get(key, job_id) != job_id:
                    raise ValueError("Posting or evidence already counted under another job")
                previous = roles.get(job_id)
                if (
                    previous
                    and posting_key(previous["source_url"], previous["company"], previous["title"])
                    != posting
                ):
                    raise ValueError("Job id is associated with conflicting posting URLs")
                sources[posting] = evidence[key] = job_id
                if not previous or state == "confirmed":
                    roles[job_id] = dict(
                        job_id=job_id, company=company, title=title, source_url=url, state=state
                    )
                if boards_only and state == "confirmed" and _portal_receipt(path, record, url, key):
                    board_confirmations.add(job_id)
            except (OSError, ValueError) as error:
                issues.append(f"{folder.name}/{filename}: {error}")
        attempt = folder / "portal-attempt.json"
        if attempt.exists():
            try:
                event = _object(attempt)
                if event.get("tracker_job_id") not in roles and event.get("status") in {
                    "submit_reserved",
                    "awaiting_one_code",
                    "unconfirmed",
                }:
                    uncertain.append(folder.name)
            except (OSError, ValueError) as error:
                issues.append(f"{folder.name}/portal-attempt.json: {error}")

    confirmed = sum(r["state"] == "confirmed" for r in roles.values())
    remaining = max(0, target - len(roles))
    for field, observed in [
        ("confirmed_new_submissions", confirmed),
        ("total_new_submissions", len(roles)),
        ("remaining", remaining),
    ]:
        if ledger.get(field) != observed:
            issues.append(f"Cached {field} differs from evidence ({observed})")
    for field, state in [("confirmed", "confirmed"), ("sent_pending_acknowledgement", "sent")]:
        expected = {job_id for job_id, role in roles.items() if role["state"] == state}
        entries = ledger.get(field, [])
        if not isinstance(entries, list) or any(not isinstance(row, dict) for row in entries):
            issues.append(f"Invalid {field} list")
        elif sorted(str(row.get("tracker_job_id", "")) for row in entries) != sorted(expected):
            issues.append(f"Checkpoint {field} list differs from per-role evidence")
    report = {
        "target": target,
        "confirmed": confirmed,
        "sent_awaiting_acknowledgement": len(roles) - confirmed,
        "submitted": len(roles),
        "remaining": remaining,
        "uncertain_attempts": uncertain,
        "roles": list(roles.values()),
        "issues": issues,
    }
    if boards_only:
        report["board_goal"] = {
            "target": target,
            "confirmed": len(board_confirmations),
            "remaining": max(0, target - len(board_confirmations)),
        }
    return report
