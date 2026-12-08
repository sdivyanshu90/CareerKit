import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from careerkit.applications import draft, review
from careerkit.jobs import parse_job
from careerkit.matching import evaluate
from careerkit.models import Fact, Job, Preferences, Profile


def result(text, term, tags=[]):
    p = Profile(facts=[Fact(category="experience", text=text, tags=tags, approved=True)])
    return evaluate(p, Job(title="Engineer", description="Fictional role", required=[term]))[
        "requirements"
    ][0]


results = {}
results["negated_alias"] = result("I have never used JS.", "JavaScript", ["JavaScript"])
results["positive_negation_collision"] = result("Built Python services without downtime.", "Python")
results["ml_learning_collision"] = result("Built machine learning systems in Python.", "Python")
p = Profile(facts=[Fact(id="python", category="skill", text="Python", approved=True)])
results["duplicate_weights"] = [
    evaluate(p, Job(title="Engineer", description="Fictional", required=req))["score"]
    for req in [["Python", "Rust"], ["Python"] * 9 + ["Rust"]]
]
results["multiline_requirement"] = parse_job(
    "Engineer\nRequirements\n- Experience building services in Python and\n  SQL databases.\n- Linux\n"
).model_dump()
results["markup_heading"] = parse_job("<h5>Requirements</h5><p>Python</p><p>SQL</p>").model_dump()
p = Profile(
    facts=[
        Fact(
            id="company",
            category="experience",
            text="Engineer at Fictional Company",
            approved=False,
        ),
        Fact(
            id="child",
            category="achievement",
            text="Built Python systems",
            parent_id="company",
            approved=True,
        ),
    ]
)
results["unapproved_ancestor_match"] = evaluate(
    p, Job(title="Engineer", description="Fictional", required=["Python"])
)["requirements"][0]
p = Profile(
    facts=[
        Fact(id="python", category="skill", text="Python", approved=True),
        Fact(id="rust", category="skill", text="Rust", approved=True),
    ]
)
j = Job(title="Rust Engineer", description="Fictional", required=["Rust"])
pkg = draft(p, j, ["python"])
results["package_coverage"] = {
    "resume": pkg["resume"],
    "strong_matches": pkg["evaluation"]["strong_matches"],
    "review_passed": review(pkg, p, j)["passed"],
    "improvements": pkg["improvements"],
}
p = Profile(preferences=Preferences(locations=["York"], hard_location=True))
results["location_name_collision"] = evaluate(
    p, Job(title="Engineer", description="Fictional", location="New York")
)["dealbreakers"]
p = Profile(preferences=Preferences(seniority="senior"))
results["seniority_without_facts"] = evaluate(
    p, Job(title="Senior Engineer", description="Fictional", seniority="senior")
)["points"]["seniority"]
p = Profile(
    facts=[
        Fact(
            id="parent", category="experience", text="Engineer at Fictional Company", approved=True
        ),
        Fact(
            id="child",
            category="achievement",
            text="Built Python APIs",
            parent_id="parent",
            approved=True,
        ),
    ]
)
pkg = draft(p, Job(title="Engineer", description="Fictional", required=["Python"]))
results["letter_context_duplicate"] = pkg["cover_letter"]
print(json.dumps(results, indent=2))
