"""The author workflow as a Python state machine."""
from __future__ import annotations

from workhorse.pyflow import Blueprint

blueprint = Blueprint("author")

__all__ = ["blueprint"]
