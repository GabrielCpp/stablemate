"""The one `Blueprint` every node module of this package decorates against."""
from __future__ import annotations

from workhorse.pyflow import Blueprint

blueprint = Blueprint("okf-book")

__all__ = ["blueprint"]
