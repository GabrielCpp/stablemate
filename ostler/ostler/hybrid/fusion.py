"""Reciprocal rank fusion: one order from several rankings of the same things."""

from __future__ import annotations

from collections.abc import Hashable, Sequence

RANK_CONSTANT = 60


def fuse[T: Hashable](rankings: Sequence[Sequence[T]], k: int = RANK_CONSTANT) -> list[tuple[T, float]]:
    """Each thing with its share of the best score a thing can reach, best first: 1.0 is first in every ranking."""
    scores: dict[T, float] = {}
    for ranking in rankings:
        for rank, thing in enumerate(ranking):
            scores[thing] = scores.get(thing, 0.0) + 1.0 / (k + rank + 1)
    best = len(rankings) / (k + 1)
    return [(thing, scores[thing] / best) for thing in sorted(scores, key=lambda thing: -scores[thing])]
