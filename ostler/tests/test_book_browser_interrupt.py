"""Ctrl-C while a page plays: the terminal sends SIGINT to every process in its group, Playwright's driver included,
and ostler still closes the browser and ends."""

from __future__ import annotations

import os
import subprocess
import sys
import textwrap

import pytest

from ostler.qa.harness.ostler_qa_shared_browser import SWITCH

PLAY = textwrap.dedent("""
    import os
    import signal

    from ostler.book.browser import Browser

    browser = Browser("about:blank", lang_query=None)
    browser.start()
    browser.page.goto("about:blank")
    try:
        os.killpg(os.getpgrp(), signal.SIGINT)
        browser.page.evaluate("1")
    except KeyboardInterrupt:
        pass
    browser.stop()
    print("stopped")
""")


@pytest.mark.parametrize("shared", ["0", "1"], ids=["own browser", "shared browser"])
def test_ctrl_c_to_the_whole_terminal_group_leaves_the_browser_for_ostler_to_close(shared: str):
    env = {**os.environ, SWITCH: shared}
    done = subprocess.run([sys.executable, "-c", PLAY], env=env, capture_output=True, text=True, timeout=120,
                          start_new_session=True)

    assert (done.returncode, done.stdout) == (0, "stopped\n"), done.stderr


IN_THE_LOOP = textwrap.dedent("""
    import os
    import signal

    from ostler.book.browser import Browser
    from ostler.book.scope import Scope

    browser = Browser("about:blank", lang_query=None)
    browser.start()
    browser.page.goto("about:blank")
    Scope.hold(lambda: print("put back"), "the flag")
    browser.page._loop.call_soon(os.kill, os.getpid(), signal.SIGINT)
    try:
        browser.page.evaluate("1")
    except KeyboardInterrupt:
        print("interrupted")
    browser.stop()
    print("stopped")
""")


@pytest.mark.parametrize("shared", ["0", "1"], ids=["own browser", "shared browser"])
def test_ctrl_c_while_playwright_reads_the_browser_still_lets_ostler_close_it(shared: str):
    env = {**os.environ, SWITCH: shared}
    done = subprocess.run([sys.executable, "-c", IN_THE_LOOP], env=env, capture_output=True, text=True, timeout=60,
                          start_new_session=True)

    assert (done.returncode, done.stdout) == (0, "put back\nthe flag\ninterrupted\nstopped\n"), done.stderr
