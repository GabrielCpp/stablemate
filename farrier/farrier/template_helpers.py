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


def unresolved_power(power: str) -> str:
    """The power by name, for a file no single machine's profile may fill in."""
    return f"the model of the `{power}` power"


def home_power_model(config: HomeConfig, harnesses: Sequence[str]) -> PowerModel:
    """A `power_model` helper naming the model each of *harnesses* runs a power on."""

    def power_model(power: str) -> str:
        named: list[str] = []
        for harness in harnesses:
            mapping = resolve_power(power, harness, config.profiles.get(harness))
            if mapping.model:
                effort = f" at `{mapping.effort}` effort" if mapping.effort else ""
                named.append(f"`{mapping.model}`{effort} in {spec(harness).title}")
        return ", ".join(named) or unresolved_power(power)

    return power_model
