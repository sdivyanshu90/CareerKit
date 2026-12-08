"""Native skill discovery metadata and progressive-reference integrity."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NAMES = [
    "career-setup",
    "career-discover",
    "career-rank",
    "career-apply",
    "career-track",
    "career-interview",
]


@pytest.mark.parametrize("name", NAMES)
def test_discoverable_skill_and_references(name):
    path = ROOT / ".agents" / "skills" / name / "SKILL.md"
    text = path.read_text()
    frontmatter, body = text.split("---", 2)[1:]
    assert re.search(rf"^name: {name}$", frontmatter, re.M)
    description = re.search(r"^description: (.+)$", frontmatter, re.M)
    assert description and len(description[1]) < 250
    assert body.strip()
    for reference in re.findall(r"\]\((references/[^)]+)\)", text):
        assert (path.parent / reference).is_file()
