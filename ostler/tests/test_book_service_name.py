from __future__ import annotations

from pathlib import Path

import pytest

from ostler.book import Environment
from ostler.book.errors import BookError
from conftest import keep_book_in_repo, repository, write

STACK = """services:
  zeroauthy:
    about: the identity server
    define: services/zeroauthy.yml.j2
    address: zeroauthy
    port: 18443
"""


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    root = repository(tmp_path / "Shop-Front")
    keep_book_in_repo(root)
    write(root / "services" / "ops" / "stack.yml", STACK)
    write(root / "services" / "ops" / "services" / "zeroauthy.yml.j2", "image: zeroauthy\n")
    return root


def test_a_book_reads_the_name_its_stack_gives_a_service_from_the_checkout_folder(checkout: Path) -> None:
    environment = Environment("local", {"web": "ostler:"}, root=str(checkout))

    assert environment.service_name("zeroauthy") == "shop-front-zeroauthy"


def test_a_service_no_stack_defines_is_refused_with_the_services_it_does_define(checkout: Path) -> None:
    environment = Environment("local", {"web": "ostler:"}, root=str(checkout))

    with pytest.raises(BookError, match=r"no stack service is named `sign-in` \(the stacks define shop-front:zeroauthy\)"):
        environment.service_name("sign-in")
