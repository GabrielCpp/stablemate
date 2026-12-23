from __future__ import annotations

import importlib.machinery
import json
import struct
import sys
import types
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from ostler import index
from ostler.cli import main
from ostler.hybrid import search as hybrid
from ostler.hybrid import supply
from ostler.hybrid.local import QUERY_PREFIX, LocalTransformer

from conftest import write
from test_textindex import notes


def module(name: str, **members: Any) -> types.ModuleType:
    made = types.ModuleType(name)
    made.__spec__ = importlib.machinery.ModuleSpec(name, None)
    for key, value in members.items():
        setattr(made, key, value)
    return made


@dataclass
class Runtime:
    inputs: tuple[str, ...] = ("input_ids", "attention_mask", "token_type_ids")
    texts: list[str] = field(default_factory=list)
    feeds: list[dict[str, Any]] = field(default_factory=list)
    threads: list[int] = field(default_factory=list)
    opened: list[str] = field(default_factory=list)
    downloads: list[dict[str, Any]] = field(default_factory=list)

    def modules(self) -> dict[str, types.ModuleType]:
        runtime = self

        class Tokenizer:
            @classmethod
            def from_file(cls, path: str) -> Tokenizer:
                runtime.opened.append(path)
                return cls()

            def enable_truncation(self, limit: int) -> None:
                assert limit == 512

            def enable_padding(self) -> None:
                return None

            def encode_batch(self, texts: list[str]) -> list[types.SimpleNamespace]:
                runtime.texts.extend(texts)
                return [types.SimpleNamespace(ids=[1, len(text)], attention_mask=[1, 1], type_ids=[0, 0]) for text in texts]

        class SessionOptions:
            intra_op_num_threads = 0
            graph_optimization_level = "all"

        class InferenceSession:
            def __init__(self, path: str, options: SessionOptions, providers: list[str]) -> None:
                assert providers == ["CPUExecutionProvider"]
                runtime.opened.append(path)
                runtime.threads.append(options.intra_op_num_threads)

            def get_inputs(self) -> list[types.SimpleNamespace]:
                return [types.SimpleNamespace(name=name) for name in runtime.inputs]

            def run(self, wanted: None, feed: dict[str, Any]) -> list[Any]:
                runtime.feeds.append(feed)
                state = np.full((len(feed["input_ids"]), 2, 2), 9.0, dtype=np.float32)
                state[:, 0] = (3.0, 4.0)
                return [state]

        def snapshot_download(repo: str, **how: Any) -> str:
            runtime.downloads.append({"repo": repo, **how})
            return ""

        return {
            "onnxruntime": module("onnxruntime", SessionOptions=SessionOptions, InferenceSession=InferenceSession,
                                  GraphOptimizationLevel=types.SimpleNamespace(ORT_DISABLE_ALL="none")),
            "tokenizers": module("tokenizers", Tokenizer=Tokenizer),
            "huggingface_hub": module("huggingface_hub", snapshot_download=snapshot_download),
        }


@pytest.fixture
def runtime(monkeypatch: pytest.MonkeyPatch) -> Runtime:
    made = Runtime()
    for name, fake in made.modules().items():
        monkeypatch.setitem(sys.modules, name, fake)
    return made


@pytest.fixture
def hub(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path / "hub"))
    return tmp_path / "hub"


@pytest.fixture
def model(hub: Path) -> Path:
    for name in (supply.WEIGHTS, supply.TOKENIZER):
        write(supply.model_dir() / name, "stand-in")
    return supply.model_dir()


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("STABLEMATE_CONFIG", str(tmp_path / "config/config.toml"))
    monkeypatch.setenv("STABLEMATE_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv(index.INDEX_DIR_ENV, str(tmp_path / "resolved-index"))
    return tmp_path


def floats(vector: bytes) -> tuple[float, ...]:
    return struct.unpack(f"<{len(vector) // 4}f", vector)


def test_the_model_folder_follows_the_hub_cache_of_the_machine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("HF_HUB_CACHE", raising=False)
    monkeypatch.setenv("HF_HOME", str(tmp_path / "hf"))

    assert supply.model_dir() == tmp_path / "hf/hub/models--BAAI--bge-small-en-v1.5/snapshots" / supply.REVISION

    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path / "elsewhere"))

    assert supply.model_dir().is_relative_to(tmp_path / "elsewhere")


def test_a_machine_without_the_runtime_is_told_which_extra_to_install(model: Path, runtime: Runtime, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setitem(sys.modules, "onnxruntime", None)

    assert supply.lacking() == f"search by meaning needs onnxruntime: {supply.INSTALL}"
    assert hybrid.encoder() is None


def test_a_machine_without_the_model_is_told_the_command_that_fetches_it(hub: Path, runtime: Runtime):
    assert supply.lacking() == "the model BAAI/bge-small-en-v1.5 is not on this machine: run `ostler index fetch-model`"
    assert hybrid.encoder() is None


def test_a_machine_with_the_runtime_and_the_model_has_an_encoder(model: Path, runtime: Runtime):
    found = hybrid.encoder()

    assert supply.lacking() is None
    assert isinstance(found, LocalTransformer)
    assert found.identity == f"BAAI/bge-small-en-v1.5@{supply.REVISION}"
    assert runtime.opened == []


def test_a_vector_is_the_first_token_state_at_unit_length(model: Path, runtime: Runtime):
    vectors = LocalTransformer(model).passages(["a refund", "a login"])

    assert [floats(vector) for vector in vectors] == [pytest.approx((0.6, 0.8))] * 2
    assert runtime.texts == ["a refund", "a login"]
    assert runtime.opened == [str(model / supply.WEIGHTS), str(model / supply.TOKENIZER)]


def test_a_query_carries_the_prefix_the_model_was_trained_with_and_a_passage_does_not(model: Path, runtime: Runtime):
    encoder = LocalTransformer(model)

    encoder.query("how is a refund paid")
    encoder.passages(["a refund"])

    assert runtime.texts == [QUERY_PREFIX + "how is a refund paid", "a refund"]
    assert runtime.threads[0] == 1
    assert runtime.opened.count(str(model / supply.TOKENIZER)) == 1


def test_the_model_is_fed_only_the_inputs_it_declares(model: Path, runtime: Runtime):
    runtime.inputs = ("input_ids", "attention_mask")

    LocalTransformer(model).query("refund")

    assert sorted(runtime.feeds[0]) == ["attention_mask", "input_ids"]
    assert runtime.feeds[0]["input_ids"].dtype == np.int64


def test_fetch_without_the_yes_says_what_it_would_download_and_downloads_nothing(hub: Path, runtime: Runtime):
    said: list[str] = []

    assert supply.fetch(False, said.append) == 2

    assert runtime.downloads == []
    assert not hub.exists()
    assert "BAAI/bge-small-en-v1.5" in said[0]
    assert "about 133 MB" in said[0]
    assert "https://huggingface.co" in said[0]
    assert said[-1] == "nothing was downloaded: run `ostler index fetch-model --yes` to download it"


def test_fetch_with_the_yes_downloads_the_two_files_of_the_pinned_revision(hub: Path, runtime: Runtime):
    said: list[str] = []

    assert supply.fetch(True, said.append) == 0

    assert runtime.downloads == [{
        "repo": "BAAI/bge-small-en-v1.5",
        "revision": supply.REVISION,
        "allow_patterns": ["onnx/model.onnx", "tokenizer.json"],
        "cache_dir": hub,
    }]


def test_fetch_downloads_nothing_when_the_model_is_on_the_machine(model: Path, runtime: Runtime):
    said: list[str] = []

    assert supply.fetch(True, said.append) == 0

    assert runtime.downloads == []
    assert said[-1] == "already on this machine: nothing to download"


def test_fetch_with_the_yes_and_no_hub_client_names_the_extra(hub: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setitem(sys.modules, "huggingface_hub", None)
    said: list[str] = []

    assert supply.fetch(True, said.append) == 2

    assert said[-1] == f"error: the download needs huggingface_hub: {supply.INSTALL}"


def test_index_fetch_model_downloads_nothing_until_told_yes(repo: Path, home: Path, hub: Path, runtime: Runtime, capsys):
    assert main(["-C", str(repo), "index", "fetch-model"]) == 2

    assert "nothing was downloaded" in capsys.readouterr().out
    assert runtime.downloads == []

    assert main(["-C", str(repo), "index", "fetch-model", "--yes"]) == 0
    assert len(runtime.downloads) == 1


def test_index_embed_names_the_missing_model_and_makes_no_store(repo: Path, home: Path, hub: Path, runtime: Runtime, capsys):
    assert main(["-C", str(repo), "index", "embed"]) == 2

    assert "run `ostler index fetch-model`" in capsys.readouterr().err
    assert not (home / "cache" / "ostler-vectors").exists()


def test_index_embed_then_search_run_on_the_local_model(repo: Path, home: Path, model: Path, runtime: Runtime, capsys):
    write(notes(repo) / "returns.md", "# Returns\n\nA customer is reimbursed when the parcel comes back.\n")

    assert main(["-C", str(repo), "index", "embed", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["encoder"] == f"BAAI/bge-small-en-v1.5@{supply.REVISION}"
    assert report["embedded"] == report["passages"] > 0
    asked = len(runtime.texts)

    assert main(["-C", str(repo), "search", "parcel", "--json"]) == 0
    captured = capsys.readouterr()

    assert json.loads(captured.out)[0]["node"].endswith("notes/returns")
    assert captured.err == ""
    assert runtime.texts[asked:] == [QUERY_PREFIX + "parcel"]
