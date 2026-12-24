"""The running saddlebag as a wheel, so a device gets the very same version."""

from __future__ import annotations

import base64
import hashlib
import io
import os
import zipfile
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

from saddlebag.devices.places import DeviceError

DISTRIBUTION = "stablemate-saddlebag"
EPOCH = (1980, 1, 1, 0, 0, 0)
WHEEL = "Wheel-Version: 1.0\nGenerator: saddlebag\nRoot-Is-Purelib: true\nTag: py3-none-any\n"


class WheelError(DeviceError):
    """The running saddlebag cannot be packed."""


@dataclass(frozen=True)
class Wheel:
    """A wheel file. The same code always gives the same digest."""

    name: str
    data: bytes

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.data).hexdigest()


def _modules(package: Path) -> dict[str, bytes]:
    found: dict[str, bytes] = {}
    for folder, folders, files in os.walk(package, followlinks=True):
        folders[:] = [name for name in folders if name != "__pycache__"]
        for name in files:
            path = Path(folder) / name
            found[(Path(package.name) / path.relative_to(package)).as_posix()] = path.read_bytes()
    return found


def _record(files: dict[str, bytes], itself: str) -> bytes:
    def line(name: str, data: bytes) -> str:
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
        return f"{name},sha256={digest},{len(data)}\n"

    return ("".join(line(name, files[name]) for name in sorted(files)) + f"{itself},,\n").encode()


def build() -> Wheel:
    """Pack the package this process runs from, with the metadata it was installed with."""
    import saddlebag

    try:
        installed = metadata.distribution(DISTRIBUTION)
    except metadata.PackageNotFoundError as exc:
        raise WheelError(f"{DISTRIBUTION} is not installed here, so there is no version to put on a device") from exc
    stem = f"{DISTRIBUTION.replace('-', '_')}-{installed.version}"
    info = f"{stem}.dist-info"
    files = _modules(Path(saddlebag.__path__[0]))
    files[f"{info}/METADATA"] = (installed.read_text("METADATA") or "").encode()
    files[f"{info}/entry_points.txt"] = (installed.read_text("entry_points.txt") or "").encode()
    files[f"{info}/WHEEL"] = WHEEL.encode()
    files[f"{info}/RECORD"] = _record(files, f"{info}/RECORD")
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(files):
            archive.writestr(zipfile.ZipInfo(name, EPOCH), files[name], zipfile.ZIP_DEFLATED)
    return Wheel(f"{stem}-py3-none-any.whl", packed.getvalue())
