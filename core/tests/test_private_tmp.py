from __future__ import annotations

import pytest

pytest_plugins = ["pytester"]

INNER_TEST = """
import subprocess
import sys
import tempfile


def test_creates_temp_entries():
    tempfile.mkdtemp()
    subprocess.run(
        [sys.executable, "-c", "import tempfile; tempfile.mkdtemp()"], check=True
    )
    assert {FAIL}
"""


def _run(pytester, *args):
    pytester.makepyfile(test_inner=INNER_TEST.replace("{FAIL}", "True"))
    return pytester.runpytest_subprocess("-p", "private_tmp", "-p", "no:cacheprovider", *args)


def test_green_run_leaves_the_temp_folder_empty(pytester, outer):
    result = _run(pytester)
    result.assert_outcomes(passed=1)
    assert list(outer.iterdir()) == []


def test_green_run_under_xdist_uses_private_folder_and_leaves_it_empty(pytester, outer):
    pytester.makepyfile(
        test_inner="""
import os
import subprocess
import sys
import tempfile


def test_worker_temp():
    assert os.path.basename(tempfile.gettempdir()).startswith("sm-t-")
    tempfile.mkdtemp()
    subprocess.run(
        [sys.executable, "-c", "import tempfile; tempfile.mkdtemp()"], check=True
    )
"""
    )
    result = pytester.runpytest_subprocess("-p", "private_tmp", "-p", "no:cacheprovider", "-n", "2")
    result.assert_outcomes(passed=1)
    assert list(outer.iterdir()) == []


def test_a_test_reads_no_config_of_the_operator(pytester, outer, monkeypatch):
    monkeypatch.setenv("STABLEMATE_CONFIG", "/home/acme/config.toml")
    pytester.makepyfile(
        test_inner="""
import os
import tempfile


def test_config():
    assert os.path.dirname(os.environ["STABLEMATE_CONFIG"]) == tempfile.gettempdir()
    assert not os.path.exists(os.environ["STABLEMATE_CONFIG"])
"""
    )
    result = pytester.runpytest_subprocess("-p", "private_tmp", "-p", "no:cacheprovider")
    result.assert_outcomes(passed=1)


def test_run_that_collects_nothing_leaves_the_temp_folder_empty(pytester, outer):
    result = pytester.runpytest_subprocess("-p", "private_tmp", "-p", "no:cacheprovider")
    assert result.ret == pytest.ExitCode.NO_TESTS_COLLECTED
    assert list(outer.iterdir()) == []


def test_red_run_keeps_the_folder_and_prints_its_path(pytester, outer):
    pytester.makepyfile(test_inner=INNER_TEST.replace("{FAIL}", "False"))
    result = pytester.runpytest_subprocess("-p", "private_tmp", "-p", "no:cacheprovider")
    result.assert_outcomes(failed=1)
    kept = [entry for entry in outer.iterdir() if entry.name.startswith("sm-t-")]
    assert len(kept) == 1
    result.stdout.fnmatch_lines([f"private temp folder kept: {kept[0]}"])


def test_a_test_that_leaves_the_working_directory_fails_and_the_next_starts_where_the_run_began(pytester, outer):
    pytester.makepyfile(
        test_inner="""
import os
import shutil
import tempfile

START = os.getcwd()


def test_leaves_a_deleted_folder():
    folder = tempfile.mkdtemp()
    os.chdir(folder)
    shutil.rmtree(folder)


def test_starts_where_the_run_began():
    assert os.getcwd() == START
"""
    )
    result = pytester.runpytest_subprocess("-p", "private_tmp", "-p", "no:cacheprovider")
    result.assert_outcomes(passed=2, errors=1)
    result.stdout.fnmatch_lines(["*left the working directory at a folder since deleted*"])
