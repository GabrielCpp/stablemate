"""What a library source can call while farrier renders it, and the models a power name stands for."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from farrier._vendor.stablemate_core.harness import spec
from farrier._vendor.stablemate_core.profiles import resolve_power
from farrier._vendor.stablemate_core.schema import HomeConfig
from farrier._vendor.stablemate_core.skill_refs import RETIRED_HELPERS
from farrier.prompt_render import ARGUMENTS_CALL

TEMPLATE_TOKENS = (
    "{%",
    ARGUMENTS_CALL,
    "skill_link(",
    "skill_path(",
    "skill_command(",
    "find_by_tags(",
    "has_skill(",
    "power_model(",
    "repo.",
    "template.",
    "vars.",
    *(f"{name}(" for name in RETIRED_HELPERS),
)

PowerModel = Callable[[str], str]


UNNAMED_MODELS = {
    "low": "the smallest model available",
    "medium": "a mid-size model",
    "high": "the strongest model available",
}


def unresolved_power(power: str) -> str:
    """The model in plain words, for a file no single machine's profile may fill in."""
    if power not in UNNAMED_MODELS:
        raise SystemExit(
            f"error: power_model({power!r}) names no known power. "
            f"Use one of {', '.join(UNNAMED_MODELS)}."
        )
    return UNNAMED_MODELS[power]


def home_power_model(config: HomeConfig, harnesses: Sequence[str]) -> PowerModel:
    """A `power_model` helper naming the model each of *harnesses* runs a power on."""

    def power_model(power: str) -> str:
        named: list[str] = []
        for harness in harnesses:
            mapping = resolve_power(power, harness, config.profiles.get(harness))
            if mapping.model:
                effort = f" at `{mapping.effort}` effort" if mapping.effort else ""
                reader = f" in {spec(harness).title}" if len(harnesses) > 1 else ""
                named.append(f"`{mapping.model}`{effort}{reader}")
        return ", ".join(named) or unresolved_power(power)

    return power_model
