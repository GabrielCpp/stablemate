"""Detached per-item wrapper that records a dispatched command's exit code across groom restarts."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path


def _write_receipt(path: Path, exit_code: int, ended_at: float) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(f"{path.suffix}.{os.getpid()}.tmp")
        tmp.write_text(
            json.dumps({"exit_code": exit_code, "ended_at": ended_at}),
            encoding="utf-8",
        )
        os.replace(tmp, path)
    except OSError:
        return


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) < 2:
        return 2
    receipt = Path(args[0])
    signal.signal(signal.SIGINT, lambda _signum, _frame: None)
    proc = subprocess.Popen(args[1:])

    def _forward(signum: int, _frame: object) -> None:
        try:
            proc.send_signal(signum)
        except OSError:
            pass

    signal.signal(signal.SIGTERM, _forward)
    code = proc.wait()
    _write_receipt(receipt, code, time.time())
    return code if code >= 0 else 128 + (-code)


if __name__ == "__main__":
    raise SystemExit(main())
