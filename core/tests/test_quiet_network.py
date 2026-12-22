"""A program a test starts cannot subscribe to the host's network changes."""
from __future__ import annotations

import os
import sys

import pytest

pytest_plugins = ["pytester"]

pytestmark = pytest.mark.skipif(
    not sys.platform.startswith("linux") or os.uname().machine != "x86_64",
    reason="the socket filter is written for Linux on x86_64",
)

INNER_TEST = """
import subprocess
import sys

PROBE = '''
import socket
socket.socket(socket.AF_INET, socket.SOCK_STREAM).close()
socket.socket(socket.AF_UNIX, socket.SOCK_STREAM).close()
try:
    socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, 0).close()
    print("route netlink opened")
except PermissionError:
    print("route netlink refused")
'''


def test_a_started_program_tells_which_sockets_open():
    done = subprocess.run([sys.executable, "-c", PROBE], capture_output=True, text=True, check=True)
    assert done.stdout == "route netlink {OUTCOME}\\n"
"""


@pytest.mark.parametrize("workers", [(), ("-n", "2")])
@pytest.mark.parametrize(("plugin", "outcome"), [((), "opened"), (("-p", "quiet_network"), "refused")])
def test_only_the_plugin_keeps_a_started_program_from_the_hosts_network_changes(
    pytester, outer, workers, plugin, outcome
):
    pytester.makepyfile(test_inner=INNER_TEST.replace("{OUTCOME}", outcome))
    result = pytester.runpytest_subprocess(*plugin, "-p", "no:cacheprovider", *workers)
    result.assert_outcomes(passed=1)
