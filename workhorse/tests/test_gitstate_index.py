"""A look at a checkout leaves its index alone, so a commit made beside a run is never refused."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from workhorse import gitstate


def test_observe_leaves_the_index_to_whoever_commits(tmp_path: Path):
    tracked = tmp_path / "file.txt"
    tracked.write_text("one")
    for args in (("init", "-q"), ("add", "file.txt"),
                 ("-c", "user.email=test@example.com", "-c", "user.name=Test", "commit", "-q", "-m", "one")):
        subprocess.run(["git", "-C", str(tmp_path), *args], check=True, capture_output=True)
    os.utime(tracked, (1, 1))
    index = tmp_path / ".git" / "index"
    before = index.read_bytes()

    assert gitstate.observe(tmp_path).dirty is False

    assert index.read_bytes() == before
