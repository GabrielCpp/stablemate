"""The files a program keeps in a folder, asked for as a service's resources are: a book reads, puts and removes them by a route."""

from __future__ import annotations

import hashlib
import io
import json
import mimetypes
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

import yaml

from ostler.servicebook.loading import BookError

FENCE = "---"
MOST_COLOURS = 20


@dataclass
class Folder:
    """A folder of the stack: the service that writes in it, and where it is."""

    of: str
    at: str


class Folders(dict[str, Folder]):
    """The folders of a stack by name. A player of a desktop app says where the home of the app's session is."""

    home: Callable[[], Path | None] = staticmethod(lambda: None)

    def placed(self, name: str, copy: Path) -> str:
        at, home = self[name].at.replace("{dir}", str(copy)), self.home()
        if "{home}" in at and home is None:
            raise BookError(f"the folder {name} is in the home of an app that no step has opened yet")
        return at.replace("{home}", str(home))

    def inside(self, copy: Path) -> list[Path]:
        """The folders that belong to the copy itself. A container that mounts one that is missing makes it as root."""
        return [Path(each.at.replace("{dir}", str(copy))) for each in self.values() if each.at.startswith("{dir}")]


def folders_told(told: Mapping[str, Any]) -> Folders:
    return Folders({name: Folder(str(body["of"]), str(body["at"])) for name, body in (told.get("folders") or {}).items()})


def read(name: str, text: str) -> Any:
    """What a file holds: the value of a JSON file, or the fields of a text file's front matter beside its `text`."""
    if name.endswith(".json"):
        return json.loads(text)
    head, fence, rest = text.removeprefix(f"{FENCE}\n").partition(f"\n{FENCE}\n")
    if not text.startswith(f"{FENCE}\n") or not fence:
        return {"text": text}
    fields = yaml.load(head, Loader=yaml.BaseLoader)
    if not isinstance(fields, dict):
        raise ValueError("the front matter is no list of names and values")
    return {**fields, "text": rest}


def held(file: Path) -> Any:
    """What a file of the folder answers with. One that is no text answers what tells it from another file."""
    content = file.read_bytes()
    try:
        return read(file.name, content.decode("utf-8"))
    except UnicodeDecodeError:
        if file.name.endswith(".json"):
            raise
    told = {"digest": hashlib.sha256(content).hexdigest(), "size": len(content)}
    drawn = (mimetypes.guess_type(file.name)[0] or "").startswith("image/")
    return told | _pictured(file.name, content) if drawn else told


def _pictured(name: str, content: bytes) -> dict[str, Any]:
    """The measures of a picture, and its colours with the pixels each one fills, the most used first."""
    try:
        from PIL import Image
    except ImportError:
        raise BookError(f"reading the picture {name} needs Pillow: install ostler with its `vet` extra") from None
    try:
        with Image.open(io.BytesIO(content)) as opened:
            picture = opened.convert("RGB")
    except OSError as error:
        raise ValueError(str(error)) from None
    drawn = picture.tobytes()
    counted = Counter(drawn[at:at + 3] for at in range(0, len(drawn), 3)).most_common(MOST_COLOURS)
    colours = [{"colour": f"#{colour.hex()}", "pixels": pixels} for colour, pixels in counted]
    return {"width": picture.width, "height": picture.height, "colours": colours}


def written(name: str, body: Mapping[str, Any]) -> str:
    if name.endswith(".json"):
        return json.dumps(body)
    fields = {key: value for key, value in body.items() if key != "text"}
    head = f"{FENCE}\n{yaml.safe_dump(fields, sort_keys=False, allow_unicode=True)}{FENCE}\n" if fields else ""
    return f"{head}{body.get('text', '')}"


def file_ask(folder: Path, method: str, path: str, body: bytes | None) -> tuple[int, Any]:
    """The status and the body a folder answers with. A path that ends in a slash is a folder, and answers the files beneath it."""
    inside = unquote(urlsplit(path).path)
    file = folder / inside.strip("/")
    if not file.resolve().is_relative_to(folder.resolve()):
        return 403, f"{inside} is outside the folder"
    if method not in ("GET", "PUT", "DELETE") or (method != "GET" and inside.endswith("/")):
        return 405, f"{inside} takes no {method}"
    try:
        if method == "PUT":
            new = not file.exists()
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(written(file.name, json.loads(body or b"{}")), encoding="utf-8")
            return (201 if new else 204), ""
        if not file.exists() or file.is_dir() != inside.endswith("/"):
            return 404, f"no file at {inside}"
        if method == "DELETE":
            file.unlink()
            return 204, ""
        if file.is_dir():
            return 200, {"entries": [{"path": each} for each in _beneath(file)]}
        return 200, held(file)
    except PermissionError as error:
        return 403, f"{inside}: {error.strerror}"
    except (ValueError, yaml.YAMLError) as error:
        return 415, f"{inside} does not read: {error}"


def _beneath(folder: Path) -> list[str]:
    """Every path a folder holds: links and pipes as files, and a folder that shows nothing inside it with a slash at its end."""
    found = list(folder.rglob("*"))
    parents = {each.parent for each in found}
    folders = {each for each in found if each.is_dir() and not each.is_symlink()}
    return sorted(each.relative_to(folder).as_posix() + ("/" if each in folders else "") for each in found if each not in parents or each not in folders)
