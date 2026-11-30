"""How the model and its runtime reach a machine: the runtime as an optional extra of the tool, the model as files in
the Hugging Face cache, and a download that runs only on the operator's yes."""

from __future__ import annotations

import importlib
import importlib.util
import os
from collections.abc import Callable
from pathlib import Path

MODEL = "BAAI/bge-small-en-v1.5"
REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
WEIGHTS = "onnx/model.onnx"
TOKENIZER = "tokenizer.json"
SIZE_MB = 133
SOURCE = "https://huggingface.co"
RUNTIME = ("numpy", "onnxruntime", "tokenizers")
INSTALL = "install the vectors extra of ostler, for example pip install 'ostler[vectors]'"
FETCH_COMMAND = "ostler index fetch-model"


def hub_cache() -> Path:
    """Where the Hugging Face client keeps models, read from its own variables so the client need not be imported."""
    explicit = os.environ.get("HF_HUB_CACHE")
    if explicit:
        return Path(explicit).expanduser()
    home = os.environ.get("HF_HOME")
    if home:
        return Path(home).expanduser() / "hub"
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache").expanduser() / "huggingface" / "hub"


def model_dir() -> Path:
    return hub_cache() / f"models--{MODEL.replace('/', '--')}" / "snapshots" / REVISION


def model_present() -> bool:
    return all((model_dir() / name).is_file() for name in (WEIGHTS, TOKENIZER))


def lacking() -> str | None:
    """What this machine lacks to embed a text, with the way to get it, or None when it lacks nothing."""
    absent = [name for name in RUNTIME if importlib.util.find_spec(name) is None]
    if absent:
        return f"search by meaning needs {', '.join(absent)}: {INSTALL}"
    if not model_present():
        return f"the model {MODEL} is not on this machine: run `{FETCH_COMMAND}`"
    return None


def fetch(yes: bool, say: Callable[[str], None]) -> int:
    """Say what the model is and where it comes from, and download it only when `yes` is given."""
    say(f"{MODEL} at revision {REVISION[:12]}: {WEIGHTS} and {TOKENIZER}, about {SIZE_MB} MB, "
        f"from {SOURCE} into {hub_cache()}")
    if model_present():
        say("already on this machine: nothing to download")
        return 0
    if not yes:
        say(f"nothing was downloaded: run `{FETCH_COMMAND} --yes` to download it")
        return 2
    try:
        hub = importlib.import_module("huggingface_hub")
    except ImportError:
        say(f"error: the download needs huggingface_hub: {INSTALL}")
        return 2
    hub.snapshot_download(MODEL, revision=REVISION, allow_patterns=[WEIGHTS, TOKENIZER], cache_dir=hub_cache())
    say(f"downloaded into {model_dir()}")
    return 0
