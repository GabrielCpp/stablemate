from __future__ import annotations

import pytest

from workhorse_workflows.kit import credentials


@pytest.fixture(autouse=True)
def no_gh_login(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(credentials, "gh_login_token", lambda: "")
