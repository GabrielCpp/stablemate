"""Put the running saddlebag on a device, for its account alone."""

from __future__ import annotations

from saddlebag.devices.autostart import end_on_windows
from saddlebag.devices.link import Link
from saddlebag.devices.places import DIGEST, PYTHON, TOOL
from saddlebag.devices.wheel import Wheel

UNIX_HAS = """mkdir -p {tool}; cat {digest} 2>/dev/null; test -x {python} || echo missing"""
WINDOWS_HAS = """New-Item -ItemType Directory -Force {tool} | Out-Null; if (Test-Path {digest}) {{ Get-Content {digest} }}; if (-not (Test-Path {python})) {{ 'missing' }}"""

UNIX_PUT = """set -e
export PATH="$HOME/.saddlebag/bin:$HOME/.local/bin:$HOME/.cargo/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
export UV_NO_MODIFY_PATH=1 UV_TOOL_DIR="$HOME/{tool}"
if ! command -v uv >/dev/null; then
  export UV_INSTALL_DIR="$HOME/.saddlebag/bin"
  if command -v curl >/dev/null; then curl -LsSf https://astral.sh/uv/install.sh | sh >&2
  else wget -qO- https://astral.sh/uv/install.sh | sh >&2; fi
fi
{bin}uv tool install --force --reinstall --python 3.12 --python-preference only-managed {tool}/{wheel} >&2
rm {tool}/{wheel}
"""
WINDOWS_PUT = """$tool = Join-Path $HOME '{tool}'
$wheel = Join-Path $tool '{wheel}'
$env:UV_NO_MODIFY_PATH = '1'; $env:UV_TOOL_DIR = $tool
$env:PATH = "$HOME\\.saddlebag\\bin;$HOME\\.local\\bin;$env:PATH"
$ErrorActionPreference = 'Continue'
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {{
  $env:UV_INSTALL_DIR = "$HOME\\.saddlebag\\bin"
  powershell -NoProfile -ExecutionPolicy Bypass -Command 'irm https://astral.sh/uv/install.ps1 | iex' | Out-Null
}}
{bin}uv tool install --force --reinstall --quiet --python 3.12 --python-preference only-managed $wheel
if ($LASTEXITCODE) {{ exit $LASTEXITCODE }}
Remove-Item $wheel
"""


def put(link: Link, wheel: Wheel, *, command: bool) -> bool:
    """Install ``wheel`` unless the device runs it. ``command`` also gives the account the ``saddlebag`` command."""
    has = link.script(
        unix=UNIX_HAS.format(tool=TOOL, digest=DIGEST, python=PYTHON["unix"]),
        windows=WINDOWS_HAS.format(tool=TOOL, digest=DIGEST, python=PYTHON["windows"]),
    )
    if has == wheel.digest:
        return False
    given = {"tool": TOOL, "wheel": wheel.name}
    link.copy(wheel.data, f"{TOOL}/{wheel.name}")
    link.script(
        unix=UNIX_PUT.format(bin="" if command else 'UV_TOOL_BIN_DIR="$HOME/.saddlebag/bin" ', **given),
        windows=end_on_windows() + WINDOWS_PUT.format(bin="" if command else '$env:UV_TOOL_BIN_DIR = "$HOME\\.saddlebag\\bin"; ', **given),
    )
    return True


def runs(link: Link, wheel: Wheel) -> None:
    """Note on the device that its ``serve`` runs ``wheel``. A run cut short before this installs it again."""
    link.copy(wheel.digest.encode(), DIGEST)
