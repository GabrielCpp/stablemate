import importlib
import os
import traceback
from typing import Any


class BookError(Exception):
    """The book contradicts itself or the call it builds: a path parameter with
    no value, a field the body does not declare. Never the app's fault."""


class Unhealthy(Exception):
    """The environment cannot be judged: a host does not answer, a gateway
    stands in for the app, or a health journey fails. Never the app's verdict."""


def book_module(module: str, root: str) -> Any:
    """The book's *module*, imported. A module it imports and Python cannot find is refused at the book line that imports
    it."""
    try:
        return importlib.import_module(module)
    except ModuleNotFoundError as missing:
        raise _missing_import(missing, root) from None


def _missing_import(missing: ModuleNotFoundError, root: str) -> BaseException:
    """A module the book imports and Python cannot find, refused at the book line that imports it. A module ostler
    itself lacks stays the defect it is."""
    if (missing.name or "").split(".")[0] == "ostler":
        return missing
    inside = [frame for frame in traceback.extract_tb(missing.__traceback__)
              if os.path.abspath(frame.filename).startswith(os.path.abspath(root) + os.sep)]
    if not inside:
        return missing
    return BookError(f"{inside[-1].filename}:{inside[-1].lineno} imports `{missing.name}`, which Python cannot find: "
                     "install it, or put the folder that holds it on PYTHONPATH")
