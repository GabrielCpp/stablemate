"""The SSH keys of the operator's GitHub account, through their own gh."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from saddlebag.devices.places import DeviceError

META = "https://api.github.com/meta"
PERMISSION = "admin:public_key"
ADDRESS = "https://github.com/login/device"
ANSWER_S = 60
CODE_S = 30
CODE = re.compile(r"\b[0-9A-F]{4}-[0-9A-F]{4}\b")


def server_keys() -> list[str]:
    """The public keys GitHub's SSH server proves itself with, as GitHub publishes them over HTTPS."""
    try:
        with urllib.request.urlopen(META, timeout=ANSWER_S) as reply:
            return json.load(reply)["ssh_keys"]
    except (OSError, ValueError, KeyError) as exc:
        raise DeviceError(f"GitHub did not give the keys of its SSH server: {exc}") from exc


def _gh(*args: str, stdin: str = "") -> str:
    try:
        done = subprocess.run(["gh", *args], input=stdin, capture_output=True, text=True, timeout=ANSWER_S, check=False)
    except FileNotFoundError as exc:
        raise DeviceError("this machine has no gh, the command line of GitHub. Install it and log in with it first") from exc
    except subprocess.TimeoutExpired as exc:
        raise DeviceError("GitHub gave no answer") from exc
    if done.returncode != 0:
        raise DeviceError(f"GitHub refused: {done.stderr.strip()}")
    return done.stdout


def _ask_permission() -> str:
    """Leave gh waiting for the operator, and return the code they type at GitHub."""
    log = Path.home() / ".saddlebag" / "github-permission.log"
    log.parent.mkdir(mode=0o700, exist_ok=True)
    command = ["gh", "auth", "refresh", "--hostname", "github.com", "--scopes", PERMISSION]
    with log.open("wb") as output:
        if sys.platform == "win32":
            alone = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
            subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=output, stderr=output, creationflags=alone)
        else:
            subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=output, stderr=output, start_new_session=True)
    deadline = time.monotonic() + CODE_S
    while (found := CODE.search(log.read_text(encoding="utf-8", errors="replace"))) is None:
        if time.monotonic() > deadline:
            raise DeviceError(f"gh gave no code. Run it by hand: {' '.join(command)}")
        time.sleep(0.2)
    return found.group()


def need_permission() -> None:
    """DeviceError, with the address and the code to approve, when gh may not change the account's keys."""
    head = _gh("api", "--include", "user").lower()
    scopes = next((line for line in head.splitlines() if line.startswith("x-oauth-scopes:")), "")
    if PERMISSION not in scopes:
        code = _ask_permission()
        raise DeviceError(f"nothing is changed yet. GitHub needs your permission: open {ADDRESS}, type {code}, then run the command again")


def _body(public: str) -> str:
    return public.split()[1]


def _ids(public: str) -> list[int]:
    return [key["id"] for key in json.loads(_gh("api", "user/keys?per_page=100")) if _body(key["key"]) == _body(public)]


def add(public: str, title: str) -> None:
    if not _ids(public):
        _gh("ssh-key", "add", "-", "--title", title, stdin=public + "\n")


def delete(public: str) -> None:
    for number in _ids(public):
        _gh("api", "--method", "DELETE", f"user/keys/{number}")
