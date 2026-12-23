"""The encoder that runs on this machine's processor: a small transformer under ONNX Runtime. No text leaves the
machine."""

from __future__ import annotations

import importlib
import os
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from ostler.hybrid.supply import MODEL, REVISION, TOKENIZER, WEIGHTS

QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
_MAX_TOKENS = 512
_PASSAGE_THREADS = 4
_QUERY_THREADS = 1


class LocalTransformer:
    """A text's vector is the state of the model's first token, brought to unit length. A query is one short text, so
    it runs on one thread and on the model as it is stored: starting more threads, or reworking the model first, costs
    longer than it saves."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder
        self._tokenizer: Any = None
        self._sessions: dict[int, tuple[Any, set[str]]] = {}

    @property
    def identity(self) -> str:
        return f"{MODEL}@{REVISION}"

    def passages(self, texts: Sequence[str]) -> list[bytes]:
        return self._encode(list(texts), min(_PASSAGE_THREADS, os.cpu_count() or 1))

    def query(self, text: str) -> bytes:
        return self._encode([QUERY_PREFIX + text], _QUERY_THREADS)[0]

    def _session(self, threads: int) -> tuple[Any, set[str]]:
        if threads not in self._sessions:
            ort = importlib.import_module("onnxruntime")
            options = ort.SessionOptions()
            options.intra_op_num_threads = threads
            if threads == _QUERY_THREADS:
                options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_DISABLE_ALL
            session = ort.InferenceSession(str(self._folder / WEIGHTS), options, providers=["CPUExecutionProvider"])
            self._sessions[threads] = (session, {given.name for given in session.get_inputs()})
        return self._sessions[threads]

    def _tokens(self, texts: list[str]) -> Any:
        if self._tokenizer is None:
            self._tokenizer = importlib.import_module("tokenizers").Tokenizer.from_file(str(self._folder / TOKENIZER))
            self._tokenizer.enable_truncation(_MAX_TOKENS)
            self._tokenizer.enable_padding()
        return self._tokenizer.encode_batch(texts)

    def _encode(self, texts: list[str], threads: int) -> list[bytes]:
        import numpy as np

        session, inputs = self._session(threads)
        batch = self._tokens(texts)
        feed = {
            "input_ids": np.array([each.ids for each in batch], dtype=np.int64),
            "attention_mask": np.array([each.attention_mask for each in batch], dtype=np.int64),
            "token_type_ids": np.array([each.type_ids for each in batch], dtype=np.int64),
        }
        first = session.run(None, {name: value for name, value in feed.items() if name in inputs})[0][:, 0]
        lengths = np.linalg.norm(first, axis=1, keepdims=True)
        lengths[lengths == 0] = 1.0
        return [row.tobytes() for row in (first / lengths).astype("<f4")]
