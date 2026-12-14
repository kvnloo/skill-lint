"""Fixture builders shared by pytest and unittest tests. Private-looking strings are built from fragments."""
from __future__ import annotations

import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

J = "".join
HOME_PATH = J(["/Us", "ers/ali", "ce/x"])
LINUX_HOME = J(["/ho", "me/bo", "b/x"])
EMAIL = J(["ali", "ce@exam", "ple.com"])
TOKEN = J(["gh", "p_", "a" * 24])
KEY_HEADER = J(["-----BE", "GIN RSA PRIV", "ATE KEY-----"])

GOOD_BODY = "# Title\n\n## Steps\n\nDo the thing.\n"


def skill_text(name: str, desc: str = "Use when testing. Works.", body: str = GOOD_BODY, extra: str = "") -> str:
    return f"---\nname: {name}\ndescription: {desc}\n{extra}---\n\n{body}"


def make_skill(root: Path, name: str, text: str | None = None, category: str | None = None, **kw) -> Path:
    d = root / category / name if category else root / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "SKILL.md").write_text(text if text is not None else skill_text(name, **kw), encoding="utf-8")
    return d


def rules(issues) -> set[str]:
    return {i.rule for i in issues}
