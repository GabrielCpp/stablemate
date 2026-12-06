"""A page's own request made to fail or come back empty: the route that answers it in the browser, and the step that
sets it up. The server never sees the request, so a play can reach a screen the real backend will not show."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from ostler.book.calling import Calling
from ostler.book.dependencies import Answered, Answers, PageAnswers
from ostler.book.journey import StepResult
from ostler.book.wanted import Wanted


@dataclass
class Rule:
    wanted: Wanted
    handler: Any
    text: str
    matched: int = 0


class Fulfilling:
    """The answers a page's requests are given in the browser, until the play ends."""

    def __init__(self) -> None:
        self.rules: list[Rule] = []

    def add(self, page: Any, wanted: Wanted, status: int, body: Any) -> None:
        payload = body if isinstance(body, str) else json.dumps(body if body is not None else {})
        rule = Rule(wanted, None, str(getattr(wanted, "text", "request")))

        def handler(route: Any) -> None:
            if not wanted(route.request):
                route.fallback()
                return
            rule.matched += 1
            route.fulfill(status=status, content_type="application/json", body=payload)

        rule.handler = handler
        page.route("**/*", handler)
        self.rules.append(rule)

    def release(self, page: Any) -> list[str]:
        """Takes every rule off the page and names each that never met a request."""
        unfired = [f"the page never sent {rule.text}, so its answer was never given" for rule in self.rules if not rule.matched]
        for rule in self.rules:
            if page is not None:
                page.unroute("**/*", rule.handler)
        self.rules = []
        return unfired


def answering(step: Answers | PageAnswers, model: Any, surface: Any) -> StepResult:
    """Takes a step that tells something what to answer: a service for `Answers`, the page's own request for `PageAnswers`."""
    if isinstance(step, Answers):
        return Calling.answer(step, model)
    tell = getattr(surface, "answering", None)
    if not callable(tell):
        note = f"{getattr(surface, 'name', 'this surface')} cannot answer a page's request: only a web page can"
        return StepResult(step, None, None, model.rows(), (), False, note)
    tell(step.request, step.status, step.body)
    model.told.page_answered[step.key] = Answered(step.status, step.body)
    return StepResult(step, None, None, model.rows(), (), True)
