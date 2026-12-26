"""Build the contract of one system design page: where its code goes and every skill section that binds it."""

from __future__ import annotations

import json
import subprocess
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

from ostler.system_design import page as page_mod, skills as skills_mod

CHECKS_FILE = ".agent-checks.toml"
PLACEMENT_SECONDS = 10


@dataclass(frozen=True)
class Bound:
    """One claim that binds the page, the page that states it and the role the page fills in it."""

    claim: page_mod.Claim
    stated_in: Path
    role: str


def _system_folder(document: Path) -> Path | None:
    named = [folder for folder in document.parents if (folder.parent / f"{folder.name}.md").is_file()]
    return named[-1] if named else None


def _above(document: Path, system: Path) -> list[Path]:
    folders = [folder for folder in reversed(document.parents) if folder == system or system in folder.parents]
    pages = [system.parent / f"{system.name}.md"]
    pages += [folder / "index.md" for folder in folders if (folder / "index.md").is_file()]
    return [found for found in pages if found != document]


def _pointed(own: page_mod.Page, claim: page_mod.Claim, findings: list[str]) -> list[Bound]:
    bound: list[Bound] = []
    for target in claim.pages:
        if not target.is_file():
            findings.append(f"`{claim.text}` points at a page that does not exist: {target}")
            continue
        owner = page_mod.read(target)
        given = [
            Bound(theirs, owner.path, fill.role)
            for theirs in owner.claims for fill in theirs.fills if own.is_named_by(fill)
        ]
        if not given:
            findings.append(f"`{claim.text}`: {owner.title} gives {own.title} no role")
        bound += given
    return bound


def _bound(own: page_mod.Page, system: Path, findings: list[str]) -> list[Bound]:
    bound = [
        Bound(claim, above.path, "")
        for above in (page_mod.read(found) for found in _above(own.path, system))
        for claim in above.claims
    ]
    for claim in own.claims:
        if claim.citations or not claim.pages:
            bound.append(Bound(claim, own.path, ""))
        else:
            bound += _pointed(own, claim, findings)
    return bound


def _fills(claim: page_mod.Claim) -> dict[str, list[str]]:
    return {fill.role: list(fill.names) for fill in claim.fills}


def _sections(bound: list[Bound], home: Path, skill_roots: list[Path], findings: list[str]) -> tuple[list[dict], dict[str, Path]]:
    rows: dict[tuple[str, str], dict] = {}
    cited: dict[str, Path] = {}
    for one in bound:
        for citation in one.claim.citations:
            skill = skills_mod.find(citation.skill, skill_roots)
            found = skills_mod.section(skill, citation.section) if skill else None
            if skill is None:
                findings.append(f"skill `{citation.skill}` is not installed")
                continue
            cited[citation.skill] = skill
            if found is None:
                findings.append(f'skill `{citation.skill}` has no section "{citation.section}"')
                continue
            row = rows.setdefault((str(found.file), found.heading), {
                "skill": citation.skill, "section": citation.section, "heading": found.heading,
                "file": str(found.file), "line": found.line, "claims": [],
            })
            row["claims"].append({
                "family": one.claim.family, "claim": one.claim.text, "fills": _fills(one.claim),
                "role": one.role, "stated_in": str(one.stated_in.relative_to(home)),
            })
    return list(rows.values()), cited


def _roots(repo: Path | None, system: str) -> list[str]:
    file = repo / CHECKS_FILE if repo else None
    if file is None or not file.is_file():
        return []
    table = tomllib.loads(file.read_text(encoding="utf-8")).get("design-guard", {})
    return sorted(folder for folder, name in table.items() if isinstance(name, str) and name == system)


def _placed(script: Path, asked: dict) -> dict:
    ran = subprocess.run(
        [sys.executable, str(script)], input=json.dumps(asked), capture_output=True, text=True,
        timeout=PLACEMENT_SECONDS, check=False,
    )
    if ran.returncode != 0:
        return {"error": ran.stderr.strip() or f"exit code {ran.returncode}"}
    return json.loads(ran.stdout)


def _code(own: page_mod.Page, feature: list[str], bound: list[Bound], cited: dict[str, Path], roots: list[str], findings: list[str]) -> dict | None:
    placers = {name: script for name, folder in cited.items() if (script := skills_mod.placement_script(folder))}
    if len(placers) != 1:
        names = ", ".join(sorted(placers)) or "none"
        findings.append(f"one cited skill places the code, and this page cites {names}")
        return None
    (name, script), = placers.items()
    asked = {
        "title": own.title,
        "feature": feature,
        "claims": [
            {"family": one.claim.family, "text": one.claim.text, "fills": _fills(one.claim),
             "role": one.role, "own": one.stated_in == own.path and not one.role}
            for one in bound
        ],
    }
    answer = _placed(script, asked)
    if "error" in answer:
        findings.append(f"`{name}` cannot place {own.title}: {answer['error']}")
        return None
    return {"roots": roots, "paths": answer["paths"], "placed_by": {"skill": name, "script": str(script)}}


def _serialized_claims(own: page_mod.Page, bound: list[Bound], home: Path) -> list[dict]:
    return [
        {
            "family": one.claim.family,
            "text": one.claim.text,
            "citations": [{"skill": c.skill, "section": c.section} for c in one.claim.citations],
            "fills": _fills(one.claim),
            "role": one.role,
            "own": one.stated_in == own.path and not one.role,
            "stated_in": str(one.stated_in.relative_to(home)),
        }
        for one in bound
    ]


def _verifiers(cited: dict[str, Path]) -> list[dict]:
    return [
        {"skill": name, "script": str(script)}
        for name, folder in sorted(cited.items())
        if (script := skills_mod.verifier_script(folder))
    ]


def build(document: Path, skill_roots: list[Path], repo: Path | None) -> dict:
    """The contract of the page at *document*, with a finding for each thing the design or the skills leave unsettled."""
    system = _system_folder(document)
    if system is None:
        return {"document": str(document), "findings": ["no system page stands above this document"]}
    findings: list[str] = []
    own = page_mod.read(document)
    bound = _bound(own, system, findings)
    rows, cited = _sections(bound, system.parent, skill_roots, findings)
    feature = list(document.parent.relative_to(system).parts)
    roots = _roots(repo, system.name)
    if not roots:
        findings.append(
            f"no folder maps to the system `{system.name}` under `[design-guard]` in `{CHECKS_FILE}`, so no check reads its pages")
    return {
        "document": str(document),
        "system": system.name,
        "feature": feature,
        "title": own.title,
        "code": _code(own, feature, bound, cited, roots, findings),
        "claims": _serialized_claims(own, bound, system.parent),
        "verifiers": _verifiers(cited),
        "sections": rows,
        "findings": list(dict.fromkeys(findings)),
    }
