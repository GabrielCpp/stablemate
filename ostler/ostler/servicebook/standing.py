"""The container that stands in for the companies a layered book names, when the stack gives it no definition."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from ostler import standin


def standing_in(image: str, port: Any) -> dict[str, Any]:
    code = Path(standin.__file__).parent
    return {
        "image": image,
        "working_dir": "/app",
        "command": ["python", "-u", "-m", "ostler.standin.told", str(port)],
        "volumes": [f"{code}:/app/ostler/standin:ro"],
    }
