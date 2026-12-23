"""Id allocation — a mint takes its prefix from ``repo.id_prefix`` in the ``agents.yml`` of the repository the command started from."""

from __future__ import annotations

import hashlib
import os
import re
import threading
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from ostler import path as path_mod
from ostler._vendor.stablemate_core.config import ConfigError
from ostler._vendor.stablemate_core.manifest import MANIFEST_NAME, locate_manifest
from ostler.manifest import read_manifest
from ostler.model import Graph

_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_TIME_LEN = 10
_RAND_LEN = 16
ULID_LEN = _TIME_LEN + _RAND_LEN
HANDLE_MIN = 6
SLUG_MAX = 60
_SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")

_mono_lock = threading.Lock()
_last_ms = -1
_last_rand = 0


def _b32(value: int, length: int) -> str:
    out = []
    for _ in range(length):
        value, rem = divmod(value, 32)
        out.append(_CROCKFORD[rem])
    return "".join(reversed(out))


def new_ulid() -> str:
    """A monotonic ULID (26 chars, uppercase Crockford Base32): 48-bit ms time + 80-bit random."""
    global _last_ms, _last_rand
    with _mono_lock:
        ms = int(time.time() * 1000)
        if ms > _last_ms:
            _last_ms = ms
            _last_rand = int.from_bytes(os.urandom(10), "big")
        else:
            _last_rand += 1
            if _last_rand >> (_RAND_LEN * 5):
                _last_ms += 1
                _last_rand = int.from_bytes(os.urandom(10), "big")
        return _b32(_last_ms, _TIME_LEN) + _b32(_last_rand, _RAND_LEN)


_PREFIX = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,15}")


def _manifest_home(graph: Graph) -> Path:
    if graph.code is None or locate_manifest(graph.root) is not None:
        return graph.root
    start = graph.code.resolve()
    for folder in (start, *start.parents):
        if locate_manifest(folder) is not None:
            return folder
    return graph.root


def repo_prefix(graph: Graph) -> str:
    """The id prefix the manifest of the repository the command started from sets, or a :class:`ConfigError` naming where to set it."""
    home = _manifest_home(graph)
    manifest_path = home / MANIFEST_NAME
    manifest = read_manifest(home)
    prefix = manifest.repo.id_prefix if manifest is not None else None
    if not prefix:
        raise ConfigError(f"no id prefix: set `repo.id_prefix` in {manifest_path}")
    if not _PREFIX.fullmatch(prefix):
        raise ConfigError(
            f"`repo.id_prefix` in {manifest_path} is {prefix!r}: "
            "use a letter, then up to 15 letters, digits or underscores"
        )
    return prefix


def own_prefix(graph: Graph) -> str:
    """The id prefix the manifest of the repository the command started from sets, or "" when it sets none."""
    manifest = read_manifest(_manifest_home(graph))
    return (manifest.repo.id_prefix if manifest is not None else None) or ""


def minted_prefix(identifier: str) -> str:
    """The prefix *identifier* was minted under; "" for an id that carries none."""
    return _split(identifier)[0]


def prefix_for_repo(graph: Graph, repo: str) -> str:
    """The id prefix *repo* names: this repo's own prefix when *repo* is its name, else *repo* read as a prefix an epic was minted under."""
    manifest = read_manifest(_manifest_home(graph))
    table = manifest.repo if manifest is not None else None
    own = (table.id_prefix if table is not None else None) or ""
    name = (table.name if table is not None else None) or graph.root.name
    if own and repo.lower() == name.lower():
        return own
    known = {minted_prefix(epic.eid or epic.name) for epic in graph.epics} | {own}
    known.discard("")
    for prefix in known:
        if prefix.lower() == repo.lower():
            return prefix
    raise ConfigError(
        f"no repo '{repo}' here: pass this repo's name or an id prefix, "
        f"one of {', '.join(sorted(known)) or 'none'}"
    )


def minted_elsewhere(identifier: str, prefix: str) -> str:
    """The prefix *identifier* was minted under when it differs from *prefix*; "" when the id is this repo's, carries no prefix, or the repo sets none."""
    minted = _split(identifier)[0]
    return minted if prefix and minted and minted != prefix else ""


def allocate(graph: Graph) -> str:
    """Mint the next id: ``<PREFIX>-<ULID>``."""
    return f"{repo_prefix(graph)}-{new_ulid()}"


def _split(identifier: str) -> tuple[str, str]:
    """(prefix, ulid) for an id; ('', id) for a legacy/prefixless one."""
    prefix, _, rest = identifier.partition("-")
    return (prefix, rest) if rest else ("", identifier)


def ulid_of(identifier: str) -> str:
    """The ULID part of a minted id, or '' for an id that carries none (an imported or legacy one)."""
    ulid = _split(identifier)[1]
    return ulid if len(ulid) == ULID_LEN else ""


_FP_LEN = 16


def _fingerprint(identifier: str) -> str:
    """A well-distributed Crockford-Base32 hash of the id's ULID — the space a handle slices from."""
    ulid = _split(identifier)[1]
    if len(ulid) != ULID_LEN:
        return ""
    digest = hashlib.blake2b(ulid.encode(), digest_size=10).digest()
    return _b32(int.from_bytes(digest, "big"), _FP_LEN)


def abbreviate(identifier: str, existing: Iterable[str], min_len: int = HANDLE_MIN) -> str:
    """The short handle for ``identifier``: ``<PREFIX>-<fingerprint slice>``, the shortest slice (≥min_len) unambiguous among ``existing`` — git-style."""
    prefix, _ = _split(identifier)
    fp = _fingerprint(identifier)
    if not fp:
        return identifier
    others = [f for f in (_fingerprint(o) for o in existing if o != identifier) if f]
    for length in range(max(min_len, 1), _FP_LEN + 1):
        slice_ = fp[:length]
        if not any(o.startswith(slice_) for o in others):
            return f"{prefix}-{slice_}" if prefix else slice_
    return identifier


def expand(handle: str, existing: Iterable[str]) -> str | None:
    """Resolve a short handle back to its full id."""
    ids = list(existing)
    if handle in ids:
        return handle
    prefix, _, slice_ = handle.partition("-")
    if not slice_:
        return None
    matches = [i for i in ids
               if _split(i)[0] == prefix and _fingerprint(i).startswith(slice_) and _fingerprint(i)]
    return matches[0] if len(matches) == 1 else None


def slug_problem(slug: str) -> str:
    """Why *slug* cannot name a folder under the artifacts folder, or an empty string when it can."""
    if _SLUG.fullmatch(slug) and len(slug) <= SLUG_MAX:
        return ""
    return (
        f"slug {slug!r} must be short kebab-case: lowercase letters, digits and single hyphens, "
        f"at most {SLUG_MAX} characters"
    )


def shelf_ids(graph: Graph) -> list[str]:
    """The id of every record folder on the Register's shelf, read from the folder name so a broken record still holds its id."""
    shelf = path_mod.register_root(graph)
    if not shelf.is_dir():
        return []
    return sorted(p.parent.name for p in shelf.glob("*/*/*/record.md"))


def claimed(graph: Graph) -> set[str]:
    """The ids that things hold as their own: epics, seeds, stories, milestones, the Register's records."""
    out: set[str] = set()
    for epic in graph.epics:
        out.add(epic.eid)
        out.update(s.id for s in epic.seeds)
        out.update(s.eid for s in epic.stories)
    out.update(m.eid for m in graph.milestones)
    out.update(shelf_ids(graph))
    out.discard("")
    return out


def known(graph: Graph) -> list[str]:
    """Every minted id currently written down in the tree, sorted."""
    out = claimed(graph)
    for milestone in graph.milestones:
        out.update(milestone.source_items)
    out.discard("")
    return sorted(out)


def table(existing: Iterable[str], min_len: int = HANDLE_MIN) -> dict[str, str]:
    """``{id: handle}`` for every id in *existing* — :func:`abbreviate` for a whole set at once."""
    ids = [i for i in existing if i]
    fps = {i: _fingerprint(i) for i in ids}
    out: dict[str, str] = {}
    for identifier in ids:
        fp = fps[identifier]
        if not fp:
            out[identifier] = identifier
            continue
        others = [f for i, f in fps.items() if i != identifier and f]
        prefix = _split(identifier)[0]
        for length in range(max(min_len, 1), _FP_LEN + 1):
            slice_ = fp[:length]
            if not any(o.startswith(slice_) for o in others):
                out[identifier] = f"{prefix}-{slice_}" if prefix else slice_
                break
        else:
            out[identifier] = identifier
    return out


_ID_TOKEN = re.compile(
    rf"(?<![/\\])\b{_PREFIX.pattern}-[{_CROCKFORD}]{{{ULID_LEN}}}\b(?![/\\]|\.\w)"
)


def mentions(text: str) -> bool:
    """Whether a text may hold a minted id."""
    return _ID_TOKEN.search(text) is not None


def shorten(data: Any, handles: dict[str, str]) -> Any:
    """*data* with every id in *handles* replaced by its handle, in strings and inside containers."""
    if isinstance(data, str):
        return _ID_TOKEN.sub(lambda m: handles.get(m.group(0), m.group(0)), data)
    if isinstance(data, dict):
        return {k: shorten(v, handles) for k, v in data.items()}
    if isinstance(data, (list, tuple)):
        return [shorten(v, handles) for v in data]
    return data


def resolve(graph: Graph, token: str) -> str:
    """*token* as a full id: a handle is expanded, anything else is returned untouched."""
    if not token:
        return token
    return expand(token, known(graph)) or token
