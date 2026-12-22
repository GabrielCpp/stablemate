"""The certificate a copy's gate answers https with."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from ostler.servicebook.shell import run


def certify(gate: Path, hosts: Sequence[str], image: str) -> str:
    """Makes the certificate for these hosts unless the copy holds it already, and gives what went wrong."""
    names, held = ",".join(f"DNS:{host}" for host in hosts), gate / "names"
    if not names or (held.is_file() and held.read_text(encoding="utf-8") == names):
        return ""
    owner = gate.stat()
    made = run([
        "docker", "run", "--rm", "--user", f"{owner.st_uid}:{owner.st_gid}", "-v", f"{gate}:/gate",
        image, "openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes",
        "-days", "30", "-subj", "/CN=stablemate", "-addext", f"subjectAltName={names}",
        "-keyout", "/gate/key.pem", "-out", "/gate/cert.pem",
    ], timeout=120)
    if made.code:
        return made.err.strip() or "openssl gave no reason"
    held.write_text(names, encoding="utf-8")
    return ""
