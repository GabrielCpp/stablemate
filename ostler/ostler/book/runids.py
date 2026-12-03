"""Which ids a run made: the client's registry for a surface that speaks HTTP, else the records the model keeps."""

from __future__ import annotations

import dataclasses

from ostler.book.domain import State
from ostler.book.http import Client, Identities
from ostler.book.model import Model
from ostler.book.surface import Surface


class Held(Identities):
    """The registry of a surface that issues no ids: an id is the run's when the model keeps a record that holds it."""

    def __init__(self, model: Model) -> None:
        super().__init__()
        self.model = model

    def model_of(self, kind: type, real: str) -> str | None:
        if not isinstance(self.model, State):
            return None
        for name in self.model.collections():
            for entity in getattr(self.model, name):
                values = [getattr(entity, f.name) for f in dataclasses.fields(entity)] if dataclasses.is_dataclass(entity) else list(vars(entity).values())
                if any(str(value) == real for value in values):
                    return real
        return None


def run_ids(surface: Surface, model: Model) -> Identities:
    client = getattr(surface, "client", None)
    return client.ids if isinstance(client, Client) else Held(model)
