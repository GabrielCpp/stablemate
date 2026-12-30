"""A kept key: one Ed25519 or RSA private key, the short text it is stored as, and the signatures it makes."""

from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass

from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, padding, rsa

from saddlebag.ssh.wire import mpint, string

RSA_BITS = range(2048, 4097)
RSA_EXPONENT = 65537
FLAG_RSA_SHA2_512 = 4
PREFERRED = "agents"

NOT_A_KEY = "the value is not a private SSH key: saddlebag keeps Ed25519 keys and RSA keys of 2048 to 4096 bits"
PASSPHRASE = "the private key is locked by a passphrase: give it without one"


class KeyRefused(ValueError):
    """The text holds no key saddlebag keeps. The message never carries the text."""


@dataclass(frozen=True, repr=False)
class KeptKey:
    """A private key of one of the two kinds saddlebag keeps."""

    private: ed25519.Ed25519PrivateKey | rsa.RSAPrivateKey

    @classmethod
    def generate(cls) -> KeptKey:
        """A fresh Ed25519 private key."""
        return cls(ed25519.Ed25519PrivateKey.generate())

    @classmethod
    def parse(cls, text: str) -> KeptKey:
        """The key in an OpenSSH or PEM private key, or in the text a store keeps."""
        stripped = text.strip()
        kind, _, rest = stripped.partition(":")
        if kind in ("ed25519", "rsa") and rest:
            return _checked(_compact(kind, rest))
        return _checked(_file(stripped))

    def text(self) -> str:
        """The short text a store keeps: an Ed25519 seed, or the two primes of an RSA key."""
        if isinstance(self.private, ed25519.Ed25519PrivateKey):
            return f"ed25519:{_encode(self.private.private_bytes_raw())}"
        numbers = self.private.private_numbers()
        return f"rsa:{_encode(_bytes(numbers.p))}:{_encode(_bytes(numbers.q))}"

    def blob(self) -> bytes:
        """The public key as SSH sends it."""
        if isinstance(self.private, ed25519.Ed25519PrivateKey):
            return string(b"ssh-ed25519") + string(self.private.public_key().public_bytes_raw())
        numbers = self.private.public_key().public_numbers()
        return string(b"ssh-rsa") + mpint(numbers.e) + mpint(numbers.n)

    def public_line(self, comment: str) -> str:
        """The public key as one ``authorized_keys`` line."""
        kind = "ssh-ed25519" if isinstance(self.private, ed25519.Ed25519PrivateKey) else "ssh-rsa"
        return f"{kind} {base64.b64encode(self.blob()).decode()} {comment}"

    def sign(self, data: bytes, flags: int) -> bytes:
        """The SSH signature of ``data``. An RSA key signs with SHA-2 whatever the flags say."""
        if isinstance(self.private, ed25519.Ed25519PrivateKey):
            return string(b"ssh-ed25519") + string(self.private.sign(data))
        if flags & FLAG_RSA_SHA2_512:
            return string(b"rsa-sha2-512") + string(self.private.sign(data, padding.PKCS1v15(), hashes.SHA512()))
        return string(b"rsa-sha2-256") + string(self.private.sign(data, padding.PKCS1v15(), hashes.SHA256()))


def _bytes(number: int) -> bytes:
    return number.to_bytes((number.bit_length() + 7) // 8, "big")


def _encode(raw: bytes) -> str:
    return base64.b64encode(raw).decode()


def _compact(kind: str, rest: str) -> object:
    try:
        parts = [base64.b64decode(part, validate=True) for part in rest.split(":")]
        if kind == "ed25519":
            (seed,) = parts
            return ed25519.Ed25519PrivateKey.from_private_bytes(seed)
        p, q = (int.from_bytes(part, "big") for part in parts)
        d = rsa.rsa_recover_private_exponent(RSA_EXPONENT, p, q)
        public = rsa.RSAPublicNumbers(RSA_EXPONENT, p * q)
        return rsa.RSAPrivateNumbers(
            p, q, d, rsa.rsa_crt_dmp1(d, p), rsa.rsa_crt_dmq1(d, q), rsa.rsa_crt_iqmp(p, q), public
        ).private_key()
    except (ValueError, ZeroDivisionError, binascii.Error) as exc:
        raise KeyRefused(NOT_A_KEY) from exc


def _file(text: str) -> object:
    raw = text.replace("\r\n", "\n").encode() + b"\n"
    load = serialization.load_ssh_private_key if b"OPENSSH PRIVATE KEY" in raw else serialization.load_pem_private_key
    try:
        return load(raw, password=None)
    except TypeError as exc:
        raise KeyRefused(PASSPHRASE) from exc
    except (ValueError, UnsupportedAlgorithm) as exc:
        raise KeyRefused(NOT_A_KEY) from exc


def _checked(private: object) -> KeptKey:
    if isinstance(private, ed25519.Ed25519PrivateKey):
        return KeptKey(private)
    if isinstance(private, rsa.RSAPrivateKey):
        if private.key_size in RSA_BITS and private.public_key().public_numbers().e == RSA_EXPONENT:
            return KeptKey(private)
    raise KeyRefused(NOT_A_KEY)
