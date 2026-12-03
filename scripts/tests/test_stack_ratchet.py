from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("stack_ratchet", Path(__file__).resolve().parents[1] / "stack_ratchet.py")
assert SPEC and SPEC.loader
stack_ratchet = importlib.util.module_from_spec(SPEC)
sys.modules["stack_ratchet"] = stack_ratchet
SPEC.loader.exec_module(stack_ratchet)

DRY_RUN = """\
 DRY-RUN MODE -  Container acme-p3f2270db-api-gate-1  Recreate
 DRY-RUN MODE -  Container acme-p3f2270db-api-gate-1  Recreated
 DRY-RUN MODE -  Container acme-p3f2270db-api-infra-1  Recreate
 DRY-RUN MODE -  Container acme-p3f2270db-api-auth-1  Recreate
 DRY-RUN MODE -  Container acme-p3f2270db-api-auth-1  Recreated
 DRY-RUN MODE -  Container acme-p3f2270db-api-gate-proxy-1  Running
"""


def test_a_dry_run_counts_each_recreated_container_once() -> None:
    assert stack_ratchet.recreated(DRY_RUN) == [
        "acme-p3f2270db-api-gate-1", "acme-p3f2270db-api-infra-1",
        "acme-p3f2270db-api-auth-1"]


def test_the_verdict_fails_above_the_allowance_and_passes_at_or_below() -> None:
    names = stack_ratchet.recreated(DRY_RUN)
    assert stack_ratchet.verdict(names, 0)[0] == 1
    assert stack_ratchet.verdict(names, 3)[0] == 0
    assert stack_ratchet.verdict([], 0)[0] == 0
