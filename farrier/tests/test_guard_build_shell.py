"""A guard's build is POSIX shell, so it runs in `sh` on a machine whose own shell is another one."""

from __future__ import annotations

from pathlib import Path

import pytest

from farrier.guard_build import built_files


def program(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(0o755)


def test_a_build_runs_in_the_sh_that_git_carries(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    program(tmp_path / "Git/cmd/git", "#!/bin/sh\n")
    program(tmp_path / "Git/bin/sh.exe", '#!/bin/sh\nSHELL_USED=git exec /bin/sh "$@"\n')
    monkeypatch.setenv("PATH", str(tmp_path / "Git/cmd"))
    staging = tmp_path / "a folder"
    staging.mkdir()

    files = built_files("steer", tmp_path, 'printf "$SHELL_USED" > {target}/used.txt', staging)

    assert files[Path("used.txt")].read_text(encoding="utf-8") == "git"


def test_a_machine_with_no_sh_is_told_what_to_install(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))

    with pytest.raises(SystemExit, match="Install Git"):
        built_files("steer", tmp_path, "true", tmp_path)
