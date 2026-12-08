"""Offline reports with escaped data, no remote assets, and a restrictive CSP."""

import base64
import hashlib
from collections import Counter
from html import escape
from pathlib import Path

from careerkit.models import now
from careerkit.storage import Store, write_private

SCRIPT = "document.querySelector('#search').addEventListener('input',function(){let q=this.value.toLowerCase();document.querySelectorAll('tbody tr').forEach(r=>{r.hidden=!r.textContent.toLowerCase().includes(q);});});"


def evidence_label(application: dict) -> str:
    """A receipt is recorded evidence, not an independent verification claim."""
    if application["evidence"] == "receipt":
        return f"receipt ({len(application['receipts'])})"
    if application["evidence"] == "self-reported":
        return "self-reported"
    return "—"


def report(store: Store) -> Path:
    applications = store.applications()
    counts = Counter(a["status"] for a in applications)
    evidence = Counter(a["evidence"] for a in applications)
    cards = "".join(
        f"<li><strong>{count}</strong> {escape(stage.title())}</li>"
        for stage, count in sorted(counts.items())
    )
    cards += (
        f"<li><strong>{evidence['receipt']}</strong> Receipt-backed</li>"
        f"<li><strong>{evidence['self-reported']}</strong> Self-reported</li>"
    )
    rows = "".join(
        "<tr>"
        + "".join(
            f"<td>{escape(str(value or '—'))}</td>"
            for value in (
                a["data"]["title"],
                a["data"]["company"],
                a["status"],
                evidence_label(a),
                a["follow_up"],
                a["job_id"],
            )
        )
        + "</tr>"
        for a in applications
    )
    script_hash = base64.b64encode(hashlib.sha256(SCRIPT.encode()).digest()).decode()
    # G17: an explicit follow-up queue for actionable dates, newest needs first.
    today = now()[:10]
    followups = sorted(
        (
            a
            for a in applications
            if a["follow_up"] and a["follow_up"] <= today and a["status"] not in {"rejected"}
        ),
        key=lambda a: a["follow_up"],
    )
    queue_rows = "".join(
        "<tr>"
        + "".join(
            f"<td>{escape(str(value or '—'))}</td>"
            for value in (
                a["data"]["title"],
                a["data"]["company"],
                a["status"],
                a["follow_up"],
                evidence_label(a),
                a["job_id"],
            )
        )
        + "</tr>"
        for a in followups
    )
    queue_block = (
        "<h2>Follow-up queue</h2><p>Due today or overdue; a follow-up is a local reminder,"
        " never an automatic contact.</p>"
        '<div class="table"><table><thead><tr><th>Role</th><th>Company</th><th>Stage</th>'
        "<th>Follow-up</th><th>Evidence</th><th>ID</th></tr></thead><tbody>"
        f"{queue_rows}</tbody></table></div>"
        if followups
        else "<h2>Follow-up queue</h2><p>No due follow-ups today.</p>"
    )
    page = f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'sha256-{script_hash}'; base-uri 'none'; form-action 'none'">
<title>CareerKit · Your search</title><style>body{{font:16px system-ui,sans-serif;max-width:1100px;margin:3rem auto;padding:0 1rem;background:#f4f6f8;color:#182a35}}h1{{font-size:2.5rem}}ul{{display:flex;gap:1rem;flex-wrap:wrap;padding:0}}li{{list-style:none;background:white;padding:1rem;border-radius:8px}}strong{{display:block;font-size:2rem}}input{{padding:.8rem;width:min(90%,32rem);border:1px solid #8d9ca5;border-radius:6px}}table{{width:100%;border-collapse:collapse;background:white;margin-top:1.5rem}}th,td{{text-align:left;padding:1rem;border-bottom:1px solid #ddd}}.table{{overflow:auto}}footer{{margin-top:2rem;color:#52616b}}</style>
<h1>Your career search</h1><p>{len(applications)} opportunities · local snapshot · read only</p><ul>{cards}</ul>
<label for="search">Search applications</label><p><input id="search" type="search" placeholder="Role, company, stage, evidence or ID"></p>
<div class="table"><table><thead><tr><th>Role</th><th>Company</th><th>Stage</th><th>Evidence</th><th>Follow-up</th><th>ID</th></tr></thead><tbody>{rows}</tbody></table></div>
{queue_block}
<footer>CareerKit · No external requests. Receipt-backed means candidate-supplied evidence is recorded, not independently verified. Regenerate with career report after changes.</footer><script>{SCRIPT}</script></html>"""
    path = store.root / "report.html"
    write_private(path, page)
    return path
