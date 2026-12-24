"""Run ``serve --store keyring`` in the operator's session, now and at each sign-in."""

from __future__ import annotations

import os
import plistlib
import subprocess
import sys
import time
from pathlib import Path

from saddlebag.devices.places import PYTHON, SERVICE, DeviceError
from saddlebag.protocol import Reply, Request
from saddlebag.ssh import client

START_S = 60.0
SIGN_IN = "Somebody must sign in at it once. Then run the command again"
SERVE = ["-m", "saddlebag.cli", "serve", "--store", "keyring"]
UNIT = """[Unit]
Description=saddlebag: SSH keys from the keyring
StartLimitIntervalSec=0

[Service]
ExecStart="{python}" {serve}
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
"""
TASK = """$ErrorActionPreference = 'Stop'
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$run = New-ScheduledTaskAction -Execute '{python}' -Argument '{serve}'
$signIn = New-ScheduledTaskTrigger -AtLogOn -User $user
$again = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 1)
$who = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive
$how = New-ScheduledTaskSettingsSet -ExecutionTimeLimit 0 -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -Force -TaskName {name} -Action $run -Trigger $signIn,$again -Principal $who -Settings $how | Out-Null
Start-ScheduledTask -TaskName {name}
"""
WINDOWS_END = """if (Get-ScheduledTask -TaskName {name} -ErrorAction SilentlyContinue) {{
  Disable-ScheduledTask -TaskName {name} | Out-Null
  Stop-ScheduledTask -TaskName {name}
  $left = Get-CimInstance Win32_Process | Where-Object {{ $_.Name -like 'python*' -and $_.CommandLine -like '*.saddlebag\\tool*{serve}*' }}
  $left | ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }}
  $left | ForEach-Object {{ Wait-Process -Id $_.ProcessId -Timeout 20 -ErrorAction SilentlyContinue }}
}}
"""
UNTASK = """Unregister-ScheduledTask -TaskName {name} -Confirm:$false -ErrorAction SilentlyContinue
"""


def end_on_windows() -> str:
    """The PowerShell that ends ``serve`` and keeps it down, because Windows replaces no file of a running program."""
    return WINDOWS_END.format(name=SERVICE, serve=" ".join(SERVE))


def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, capture_output=True, text=True, timeout=60, check=False)


def _need(command: list[str]) -> None:
    done = _run(command)
    if done.returncode != 0:
        raise DeviceError(f"{command[0]} failed: {(done.stderr or done.stdout).strip()}")


def _powershell(script: str) -> list[str]:
    return ["powershell", "-NoProfile", "-NonInteractive", "-Command", script]


def _python() -> Path:
    return Path.home() / PYTHON["unix"]


def _unit() -> Path:
    return Path.home() / ".config" / "systemd" / "user" / f"{SERVICE}.service"


def _plist() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{SERVICE}.plist"


def _start_linux() -> None:
    os.environ.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    _unit().parent.mkdir(parents=True, exist_ok=True)
    _unit().write_text(UNIT.format(python=_python(), serve=" ".join(SERVE)), encoding="utf-8")
    if _run(["systemctl", "--user", "daemon-reload"]).returncode != 0:
        raise DeviceError(f"nobody is signed in. {SIGN_IN}")
    _need(["systemctl", "--user", "enable", SERVICE])
    _need(["systemctl", "--user", "restart", SERVICE])


def _stop_linux() -> None:
    os.environ.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    _run(["systemctl", "--user", "disable", "--now", SERVICE])
    _unit().unlink(missing_ok=True)
    _run(["systemctl", "--user", "daemon-reload"])


def _start_mac() -> None:
    _plist().parent.mkdir(parents=True, exist_ok=True)
    log = str(Path.home() / ".saddlebag" / "serve.log")
    job = {
        "Label": SERVICE,
        "ProgramArguments": [str(_python()), *SERVE],
        "RunAtLoad": True,
        "KeepAlive": {"SuccessfulExit": False},
        "StandardErrorPath": log,
    }
    _plist().write_bytes(plistlib.dumps(job))
    session = f"gui/{os.getuid()}"
    if _run(["launchctl", "print", session]).returncode != 0:
        raise DeviceError(f"nobody is signed in. {SIGN_IN}")
    _run(["launchctl", "bootout", f"{session}/{SERVICE}"])
    deadline = time.monotonic() + START_S
    while _run(["launchctl", "bootstrap", session, str(_plist())]).returncode != 0:
        if time.monotonic() > deadline:
            _need(["launchctl", "bootstrap", session, str(_plist())])
            return
        time.sleep(0.5)


def _stop_mac() -> None:
    _run(["launchctl", "bootout", f"gui/{os.getuid()}/{SERVICE}"])
    _plist().unlink(missing_ok=True)


def _start_windows() -> None:
    pythonw = Path.home() / PYTHON["windows"].replace("python.exe", "pythonw.exe")
    _need(_powershell(end_on_windows() + TASK.format(name=SERVICE, python=pythonw, serve=" ".join(SERVE))))


def _stop_windows() -> None:
    _need(_powershell(end_on_windows() + UNTASK.format(name=SERVICE)))


def _registered() -> bool:
    if sys.platform == "win32":
        return _run(["schtasks", "/query", "/tn", SERVICE]).returncode == 0
    return (_plist() if sys.platform == "darwin" else _unit()).exists()


def _answer() -> Reply | None:
    try:
        return client.ask(Request("status"))
    except client.Stranger as exc:
        raise DeviceError(str(exc)) from exc


def _trouble(reply: Reply) -> str | None:
    if reply.result["store"] != "keyring":
        raise DeviceError(f"a serve over {reply.result['store']} answers there already. Stop it, then run the command again")
    return reply.result["trouble"]


def start(renewed: bool) -> str | None:
    """Register and start ``serve``, and wait until it answers. The reply is why it cannot use the keyring, or None.

    One that answers goes on, unless its program was just ``renewed``."""
    if not renewed and (reply := _answer()) is not None and _registered():
        return _trouble(reply)
    {"win32": _start_windows, "darwin": _start_mac}.get(sys.platform, _start_linux)()
    deadline = time.monotonic() + START_S
    while (reply := _answer()) is None:
        if time.monotonic() > deadline:
            raise DeviceError(f"serve does not answer. {SIGN_IN}")
        time.sleep(0.2)
    return _trouble(reply)


def stop() -> None:
    """End ``serve`` and its start at sign-in."""
    {"win32": _stop_windows, "darwin": _stop_mac}.get(sys.platform, _stop_linux)()
