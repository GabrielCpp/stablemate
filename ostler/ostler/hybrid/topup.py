"""The embedding pass: each passage the store has no vector for is embedded once, whatever entry it came from."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from ostler.hybrid.encoder import Encoder
from ostler.hybrid.ranking import passage
from ostler.hybrid.store import VectorStore, fingerprint
from ostler.textindex import Entry


BATCH = 16


@dataclass(frozen=True)
class TopUp:
    entries: int
    passages: int
    embedded: int

    def as_dict(self) -> dict[str, int]:
        return {"entries": self.entries, "passages": self.passages, "embedded": self.embedded}


def top_up(
    entries: Sequence[Entry], encoder: Encoder, store: VectorStore, progress: Callable[[int, int], None] | None = None
) -> TopUp:
    """Embed what is missing, shortest first so a batch pads little, and keep each batch as it is made: a pass that
    is stopped loses one batch."""
    texts = {fingerprint(text): text for text in map(passage, entries)}
    held = store.vectors(encoder.identity, texts)
    lacking = sorted((text for mark, text in texts.items() if mark not in held), key=len)
    for start in range(0, len(lacking), BATCH):
        batch = lacking[start:start + BATCH]
        store.keep(encoder.identity, zip(map(fingerprint, batch), encoder.passages(batch), strict=True))
        if progress is not None:
            progress(start + len(batch), len(lacking))
    return TopUp(entries=len(entries), passages=len(texts), embedded=len(lacking))
