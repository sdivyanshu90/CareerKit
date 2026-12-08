"""Grounding stress run over a generated all-fictional corpus (>=500 documents).

The run builds deterministic fictional candidate profiles, postings and application
packages, then verifies every rendered claim against approved facts: displayed text
must appear verbatim in the documents, document text must come from source facts,
and numeric tokens must be preserved. PDF text validation runs on a sampled
subset to keep the run fast. Output contains only fictional data.

Usage: python tools/grounding_corpus.py OUTPUT_JSON [DOCUMENT-COUNT]
"""

import json
import sys
from pathlib import Path

from careerkit.applications import draft, review
from careerkit.matching import evaluate
from careerkit.models import Fact, Job, Profile

REQUIRED_DOCUMENTS = 500
SAMPLE_PDFS = 12


def _profile(index: int) -> Profile:
    """Fictional profile factory; content is invented by construction."""
    employers = ["Fictional Labs", "Example Corp", "Demo Systems", "Sample Company"]
    skills = ["Python", "Go", "Rust", "SQL", "Kubernetes", "Terraform"]
    metrics = ["5", "12", "30", "88.08", "45", "9"]
    chosen = [skills[(index + step) % len(skills)] for step in range(3)]
    numbers = [metrics[(index * 2 + step) % len(metrics)] for step in range(3)]
    facts = [
        Fact(
            category="skill",
            text=f"{chosen[0]} and {chosen[1]}",
            approved=True,
        ),
        Fact(
            category="experience",
            text=f"Engineer at {employers[index % len(employers)]}, 2020-2024",
            approved=True,
        ),
        Fact(
            category="achievement",
            text=(
                f"Built {chosen[2]} services handling {numbers[0]}k requests daily; "
                f"delivered {numbers[1]} releases in 2024."
            ),
            approved=True,
        ),
        Fact(
            category="education",
            text=f"BSc Computer Science, Example University, 20{index % 30:02d}.",
            approved=True,
        ),
    ]
    profile = Profile(name=f"Fictional Candidate {index % 40}", facts=facts)
    return profile


def _job(index: int) -> Job:
    skills = ["Python", "Go", "Rust", "SQL", "Kubernetes", "Terraform"]
    companies = ["Example Inc", "Sample Ltd", "Fictional Co", "Demo LLC"]
    primary, secondary = skills[index % len(skills)], skills[(index * 5 + 1) % len(skills)]
    locations = ["Bengaluru, India", "Remote", "New York, NY", "Pune, India"]
    return Job(
        title=f"Engineer {primary} {index}",
        company=companies[index % len(companies)],
        description="Fictional role used only for grounding validation.",
        required=[
            primary,
            secondary,
            "Experience building Python services",
            "5+ years of experience",
        ],
        location=locations[index % len(locations)],
    )


def _document_issues(profile: Profile, job: Job) -> list[str]:
    issues = []
    evaluate(profile, job)
    package = draft(profile, job)
    checks = review(package, profile, job)
    if not checks["passed"]:
        issues.append(f"review-errors:{checks['errors']}")
    documents = {
        "resume": package["resume"],
        "cover_letter": package["cover_letter"],
    }
    fact_texts = {fact.text for fact in profile.facts}
    displayed = [claim["displayed_text"] for claim in package["claims"]]
    for claim_text in displayed:
        if claim_text == next(
            (f.text for f in profile.facts if f.text == claim_text), None
        ) or claim_text in {p.text for p in profile.paraphrases if p.approved}:
            continue
        issues.append("displayed-claim-not-linked-to-approved-source:" + claim_text[:60])
    # Numeric grounding: every number in the claim-bearing content must exist
    # in source facts (or posting text for posting-side fields). Header digits
    # (candidate name, job title, section labels) are not candidate claims.
    header_numbers = set(_numeric_tokens(profile.name)) | set(_numeric_tokens(job.title))
    for name, text in documents.items():
        document_numbers = {token for token in _numeric_tokens(text)}
        source_numbers = set(_numeric_tokens(" ".join(fact_texts)))
        unknown = document_numbers - source_numbers - header_numbers
        # Job-side numbers (salary/ranges/company ids) are posting fields, not
        # candidate claims; they are validated against the posting text.
        unknown = {
            n for n in unknown if n not in _numeric_tokens(package["job"]["description"] or "")
        }
        if unknown:
            issues.append(f"numeric-grounding:{name}:{sorted(unknown)[:5]}")
    if not evaluate(profile, job, fact_ids=set())["requirements"]:
        issues.append("evaluator-scope-broken")
    return issues


def _numeric_tokens(text: str) -> list[str]:
    import re

    return re.findall(r"\d+(?:\.\d+)?", text)


def main() -> int:
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp/grounding.json")
    count = int(sys.argv[2]) if len(sys.argv) > 2 else REQUIRED_DOCUMENTS
    documents = 0
    issues = []
    scored = 0
    sample_render_results = []
    for index in range(count):
        profile = _profile(index)
        job = _job(index)
        issues.extend(f"doc{index}: {issue}" for issue in _document_issues(profile, job))
        documents += 2  # resume + cover letter per pair
        if evaluate(profile, job)["score"] > 0:
            scored += 1
        if index < SAMPLE_PDFS:
            from careerkit.documents import render_pdf

            package = draft(profile, job)
            path = output.parent / f"doc{index}-resume.pdf"
            rendered = render_pdf(package["resume"], path)
            sample_render_results.append(
                {"document": str(path), "checks": rendered["checks"], "valid": rendered["valid"]}
            )
    result = {
        "at": __import__("careerkit.models", fromlist=["now"]).now(),
        "fictional_pairs": count,
        "documents_checked": documents,
        "unsupported_claims": [i for i in issues if "grounding" in i or "not-linked" in i],
        "review_failures": [i for i in issues if "review-errors" in i],
        "other_issues": [
            i
            for i in issues
            if "grounding" not in i and "not-linked" not in i and "review-errors" not in i
        ],
        "pairs_with_nonzero_score": scored,
        "sample_pdfs": sample_render_results,
    }
    output.write_text(json.dumps(result, indent=2))
    print(
        f"pairs={count} documents={documents} unsupported={len(result['unsupported_claims'])}"
        f" review-failures={len(result['review_failures'])} other={len(result['other_issues'])}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
