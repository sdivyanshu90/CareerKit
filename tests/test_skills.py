"""Native skill discovery metadata and progressive-reference integrity."""

import re
import shlex
from pathlib import Path

import pytest
from typer.main import get_command

from careerkit.cli import app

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
    text = path.read_text(encoding="utf-8")
    frontmatter, body = text.split("---", 2)[1:]
    assert re.search(rf"^name: {name}$", frontmatter, re.M)
    description = re.search(r"^description: (.+)$", frontmatter, re.M)
    assert description and len(description[1]) < 250
    assert body.strip()
    for reference in re.findall(r"\]\(([^)]+)\)", text):
        if "://" not in reference:
            target = (path.parent / reference.split("#")[0]).resolve()
            assert target.is_relative_to(ROOT) and target.is_file()


def test_campaign_walkthrough_parses_with_the_installed_cli():
    """Check the skill's runbook against real options without running any commands."""
    guide = (ROOT / "docs" / "operating-rules.md").read_text(encoding="utf-8")
    batch = get_command(app).commands["batch"]
    parsed = set()
    for block in re.findall(r"```bash\n(.*?)```", guide, re.DOTALL):
        for line in block.replace("\\\n", "").splitlines():
            args = shlex.split(line)
            if "batch" not in args:
                continue
            action, *options = args[args.index("batch") + 1 :]
            with batch.commands[action].make_context(action, options):
                parsed.add(action)
    assert {"apply", "status", "next", "portal", "submit"} <= parsed
