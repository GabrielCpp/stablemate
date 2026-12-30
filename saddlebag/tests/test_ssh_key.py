"""Which private keys saddlebag keeps, and what they sign."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, padding
from cryptography.hazmat.primitives.serialization import Encoding, PrivateFormat, PublicFormat

from saddlebag.ssh.key import NOT_A_KEY, PASSPHRASE, KeptKey, KeyRefused
from saddlebag.ssh.wire import Reader

from ssh_keys import Private, a_locked_openssh, an_rsa, text_of


def public_of(key: Private) -> str:
    return key.public_key().public_bytes(Encoding.OpenSSH, PublicFormat.OpenSSH).decode()


@pytest.mark.parametrize("form", [PrivateFormat.OpenSSH, PrivateFormat.PKCS8, PrivateFormat.TraditionalOpenSSL])
def test_an_rsa_key_is_kept_small_and_gives_its_public_line(form: PrivateFormat) -> None:
    private = an_rsa(4096)
    key = KeptKey.parse(text_of(private, form))
    assert key.public_line("agents@keyring") == f"{public_of(private)} agents@keyring"
    assert len(key.text()) < 1200
    assert KeptKey.parse(key.text()).blob() == key.blob()


@pytest.mark.parametrize("form", [PrivateFormat.OpenSSH, PrivateFormat.PKCS8])
def test_an_ed25519_key_gives_its_public_line_from_any_form(form: PrivateFormat) -> None:
    private = ed25519.Ed25519PrivateKey.generate()
    key = KeptKey.parse(text_of(private, form))
    assert key.public_line("a") == f"{public_of(private)} a"
    assert KeptKey.parse(key.text()).blob() == key.blob()


@pytest.mark.parametrize(
    ("make", "reason"),
    [
        (lambda: "", NOT_A_KEY),
        (lambda: "hunter2", NOT_A_KEY),
        (lambda: "ed25519:AAAA", NOT_A_KEY),
        (lambda: "rsa:AAAA:AAAA", NOT_A_KEY),
        (lambda: text_of(ec.generate_private_key(ec.SECP256R1())), NOT_A_KEY),
        (lambda: text_of(an_rsa(1024)), NOT_A_KEY),
        (lambda: public_of(ed25519.Ed25519PrivateKey.generate()), NOT_A_KEY),
        (a_locked_openssh, PASSPHRASE),
        (lambda: text_of(an_rsa(), PrivateFormat.PKCS8, b"pass"), PASSPHRASE),
    ],
    ids=["empty", "password", "short-ed25519", "small-primes", "ecdsa", "rsa-1024", "public", "locked-openssh", "locked-pkcs8"],
)
def test_another_text_is_refused_with_its_reason(make: Callable[[], str], reason: str) -> None:
    with pytest.raises(KeyRefused) as refused:
        KeptKey.parse(make())
    assert str(refused.value) == reason


@pytest.mark.parametrize(("flags", "name", "digest"), [(4, b"rsa-sha2-512", hashes.SHA512()), (2, b"rsa-sha2-256", hashes.SHA256())])
def test_an_rsa_signature_verifies_with_the_asked_digest(flags: int, name: bytes, digest: hashes.HashAlgorithm) -> None:
    private = an_rsa()
    signature = Reader(KeptKey.parse(text_of(private)).sign(b"login", flags))
    assert signature.string() == name
    private.public_key().verify(signature.string(), b"login", padding.PKCS1v15(), digest)


def test_an_ed25519_signature_verifies() -> None:
    private = ed25519.Ed25519PrivateKey.generate()
    signature = Reader(KeptKey.parse(text_of(private)).sign(b"login", 0))
    assert signature.string() == b"ssh-ed25519"
    private.public_key().verify(signature.string(), b"login")


def test_generate_creates_an_ed25519_key_that_round_trips_and_signs() -> None:
    first = KeptKey.generate()
    second = KeptKey.generate()
    assert first.blob() != second.blob()
    public = first.public_line("agents@saddlebag")
    assert public.startswith("ssh-ed25519 ") and public.endswith(" agents@saddlebag")
    parsed = KeptKey.parse(first.text())
    assert parsed.blob() == first.blob()
    signature = Reader(parsed.sign(b"login", 0))
    assert signature.string() == b"ssh-ed25519"
    assert len(signature.string()) == 64
