"""The coder's prompts and READMEs never route a seat to a strongest model."""
from __future__ import annotations

from pathlib import Path

import workhorse_workflows

CODER = Path(workhorse_workflows.__file__).parent / "coder"


def test_no_coder_prompt_or_readme_routes_a_seat_to_the_strongest_model():
    """The workplace has no strongest model to name: a seat runs on the model the owner runs on, or on the `worker` delegate."""
    offenders = [
        str(path.relative_to(CODER))
        for path in sorted(CODER.rglob("*.md"))
        if "strongest" in path.read_text()
    ]
    assert not offenders, f"these still name the strongest model: {offenders}"
