"""Private keys for the SSH tests, made fresh for each call."""

from __future__ import annotations

import base64

from cryptography.hazmat.primitives.asymmetric import ec, ed25519, rsa
from cryptography.hazmat.primitives.serialization import BestAvailableEncryption, Encoding, NoEncryption, PrivateFormat

from saddlebag.ssh.wire import string, u32

type Private = ec.EllipticCurvePrivateKey | ed25519.Ed25519PrivateKey | rsa.RSAPrivateKey


def text_of(key: Private, form: PrivateFormat = PrivateFormat.OpenSSH, passphrase: bytes | None = None) -> str:
    lock = BestAvailableEncryption(passphrase) if passphrase else NoEncryption()
    return key.private_bytes(Encoding.PEM, form, lock).decode()


def an_ed25519() -> str:
    return text_of(ed25519.Ed25519PrivateKey.generate())


def an_rsa(bits: int = 2048) -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(65537, bits)


def a_locked_openssh() -> str:
    """An OpenSSH key file that a passphrase locks. Its locked part is filler, which only the passphrase would show."""
    head, *body, foot = an_ed25519().strip().splitlines()
    raw = base64.b64decode("".join(body))
    magic = b"openssh-key-v1\x00"
    unlocked = string(b"none") * 2 + string(b"")
    public_start = len(magic) + len(unlocked)
    assert raw.startswith(magic + unlocked)
    public_end = raw.index(string(b"ssh-ed25519"), public_start) + len(string(b"ssh-ed25519") + string(bytes(32)))
    lock = string(b"aes256-ctr") + string(b"bcrypt") + string(string(bytes(16)) + u32(16))
    locked = magic + lock + raw[public_start:public_end] + string(bytes(144))
    return "\n".join([head, base64.b64encode(locked).decode(), foot, ""])
