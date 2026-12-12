#!/usr/bin/env python3
"""Say where the code of one design page goes, from the claims of the page read as JSON on standard input."""

from __future__ import annotations

import json
import re
import sys

ENTRY_WORDS = ("command", "composition root")
ADAPTER_WORDS = ("adapter",)
RING_ROLES = {"entry": "Entry ring", "adapter": "Adapter ring", "core": "Core ring"}
EXTENSIONS = {"python": ".py"}
INTERNAL_FOLDERS = {"python": "_internal"}
FAMILIES = ("Structure", "Creation", "Behaviour")
REFUSED = ("utils", "helpers", "shared", "common", "misc")
SETTINGS = ("Language",)


def module_name(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")


def filled(claims: list[dict], role: str) -> list[str]:
    return next((claim["fills"][role] for claim in claims if role in claim["fills"]), [])


def opens(claims: list[dict], families: tuple[str, ...]) -> list[str]:
    return [claim["text"].lower() for family in families for claim in claims if claim["own"] and claim["family"] == family]


def split(claims: list[dict], name: str) -> dict | None:
    return next((claim for claim in claims if not claim["own"] and claim["text"].lower().startswith(name)), None)


def ring_of(claims: list[dict]) -> str:
    texts = opens(claims, ("Structure", "Creation"))
    if any(text.startswith(ENTRY_WORDS) for text in texts):
        return "entry"
    if any(text.startswith(ADAPTER_WORDS) for text in texts):
        return "adapter"
    return "core"


def kind_of(claims: list[dict]) -> str:
    stated = split(claims, "by kind")
    kinds = {folder: tuple(word.lower() for word in words) for folder, words in (stated["fills"] if stated else {}).items() if folder not in SETTINGS}
    for text in opens(claims, FAMILIES):
        for folder, words in kinds.items():
            if text.startswith(words):
                return module_name(folder)
    return ""


def kind_folders(claims: list[dict]) -> list[str]:
    stated = split(claims, "by kind")
    return [module_name(folder) for folder in (stated["fills"] if stated else {}) if folder not in SETTINGS]


def feature_of(claims: list[dict], feature: list[str]) -> list[str]:
    if split(claims, "by component"):
        return [module_name(part) for part in feature[:1]]
    if split(claims, "by feature"):
        return [module_name(part) for part in feature]
    return []


def variants_of(claims: list[dict]) -> list[str]:
    return [
        name
        for claim in claims if claim["own"]
        for role, names in claim["fills"].items() if role.lower().endswith("variant")
        for name in names
    ]


def place(page: dict) -> dict:
    claims = page["claims"]
    language = (filled(claims, "Language") or [""])[0].lower()
    extension = EXTENSIONS.get(language)
    if extension is None:
        return {"error": f"no naming rule for the language `{language}`"}
    refused = [folder for folder in kind_folders(claims) if folder in REFUSED]
    if refused:
        return {"error": f"a folder named `{refused[0]}` says where code is and not what it is"}
    own = opens(claims, ("Structure",))
    public = any(text.startswith("public interface") for text in own)
    internal = INTERNAL_FOLDERS[language] if any(text.startswith("internal") for text in own) else ""
    ring = "/".join(filled(claims, RING_ROLES[ring_of(claims)])[:1])
    inner = [] if public else [ring, kind_of(claims), internal]
    folders = [*feature_of(claims, page.get("feature", [])), *inner]
    module = module_name(page["title"])
    variants = [module_name(name) for name in variants_of(claims)]
    names = [f"{module}/{name}" for name in (module, *variants)] if variants else [module]
    return {"paths": ["/".join(part for part in (*folders, name) if part) + extension for name in names]}


def main() -> int:
    print(json.dumps(place(json.load(sys.stdin))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
