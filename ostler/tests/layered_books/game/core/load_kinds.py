from ostler.words import *
from ..values.kinds import Kinds
from ..rules.names import names
from ..places.read_mods import ReadMods

@rule((({"hp": 5, "tags": ["a"]}, {"hp": 7}), {"hp": 7, "tags": ["a"]}), (({"hp": 5, "tags": ["a"]}, {"tags": ["b"]}), {"hp": 5, "tags": ["a", "b"]}),
      (({"cost": {"gold": 9}}, {"cost": {"#override": True, "wood": 2}}), {"cost": {"wood": 2}}), (({"hp": 5}, {"hp": None}), {"hp": None}))
def merged(under, over):
    """A later mod over an earlier one. Lists add up, tables merge name by name, and `#override` replaces the whole table."""
    if isinstance(under, list) and isinstance(over, list):
        return under + over
    if not isinstance(under, dict) or not isinstance(over, dict) or over.get("#override"):
        return {k: v for k, v in over.items() if k != "#override"} if isinstance(over, dict) else over
    return {**under, **{k: merged(under[k], v) if k in under else v for k, v in over.items()}}

class KindsLoaded(Result):
    names = Kinds.names

class LoadKinds(Core):
    results = (KindsLoaded,)
    def run(self):
        read = yield ReadMods()
        table = {}
        for one in read.rows if read.answer == "content" else ():
            table = merged(table, one.table)
        return KindsLoaded(names=names(table))
