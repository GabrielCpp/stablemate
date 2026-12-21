from __future__ import annotations

from groom.tui.clean import clean
from groom.tui.link import Frame


def worked_on(run: Frame) -> str:
    return " ".join([*(str(value) for _, value in run.get("labels") or []), *(str(place) for place in run.get("places") or [])])


def why(run: Frame, own: str, query: str) -> str:
    """The label or the place that answers ``query`` on a run whose own text does not hold it."""
    needle = query.strip().lower()
    if not needle or needle in own.lower():
        return ""
    labels = [(str(key), str(value)) for key, value in run.get("labels") or []]
    for key, value in sorted(labels, key=lambda label: label[1].lower() != needle):
        if needle in value.lower():
            word = next((word for word in value.split() if needle in word.lower()), value)
            return clean(f"{key} {word}")
    return next((clean(str(place)) for place in run.get("places") or [] if needle in str(place).lower()), "")
