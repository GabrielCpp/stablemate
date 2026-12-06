"""Where a workflow gets its GitHub token: the saddlebag secret agents.yml names, else the gh login."""
from __future__ import annotations

import subprocess
from pathlib import Path

from saddlebag import SecretUnavailable, secret_value
from workhorse.pyflow import WorkflowFailed

from workhorse_workflows.kit.manifest import read_manifest

GIT_TOKEN_VAR = "GH_TOKEN"

CREDENTIAL_HELPER = f'!f() {{ echo username=x-access-token; echo "password=${{{GIT_TOKEN_VAR}}}"; }}; f'


def configured_secret(root: Path) -> str | None:
    """The saddlebag secret named by agents.yml ``workflow.githubTokenSecret`` (or None)."""
    manifest = read_manifest(root)
    if manifest is None:
        return None
    name = manifest.workflow.githubTokenSecret
    return name.strip() if name else None


def github_token(root: str | Path) -> str:
    """The GitHub token for the PR/CI steps: the configured secret, else the gh login, else ``""``."""
    name = configured_secret(Path(root).resolve())
    if name:
        return secret_token(name)
    return gh_login_token()


def gh_login_token() -> str:
    """The token of the account `gh` is logged in as, or ``""`` when gh is missing or logged out."""
    try:
        done = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=15, check=False)
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


def secret_token(name: str | None) -> str:
    """The value of the saddlebag secret ``name``, or ``""`` when no name is given."""
    if not name:
        return ""
    try:
        return secret_value(name)
    except SecretUnavailable as exc:
        raise WorkflowFailed(f"cannot read the GitHub token from saddlebag secret {name}: {exc}") from exc
