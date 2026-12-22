"""The coding method has one text: the build prompt and the skill a person loads by hand say the same words."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
PROMPTS = ROOT / "workflows/src/workhorse_workflows/coder/dev/prompts"
SKILL = ROOT / "base-library/library/skills/method/hold-every-case/SKILL.md"


def test_the_skill_holds_the_text_the_build_turn_reads() -> None:
    method = (PROMPTS / "_hold-every-case.md").read_text(encoding="utf-8").strip()

    assert method in SKILL.read_text(encoding="utf-8")


def test_the_build_prompt_carries_the_method() -> None:
    rules = (PROMPTS / "_dev-rules.md").read_text(encoding="utf-8")

    assert '{% include "dev/prompts/_dev-rules.md" %}' in (PROMPTS / "dev-build.md").read_text(encoding="utf-8")
    assert '{% include "dev/prompts/_hold-every-case.md" %}' in rules
