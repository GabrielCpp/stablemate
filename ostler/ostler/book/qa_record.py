from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ostler.book.journey import JourneyResult, StepResult
from ostler.qa.recorder import existing_criteria, open_recorder, safe_name
from ostler.qa.report import write_report
from ostler.qa.session import QaSession
from ostler.qa.v2 import write_evidence_file


class BookQaRecorder:
    def __init__(self, spec_dir: Path, service: str, *, append: bool) -> None:
        self.spec_dir = spec_dir
        self.service = service
        self.append = append
        self.session: QaSession = open_recorder(spec_dir, service, append=append, prefix="book")
        self.videos_dir = self.session.qa_dir / "videos"
        self.traces_dir = self.session.qa_dir / "traces"
        self.screenshots_dir = self.session.qa_dir / "screenshots"
        self.videos_dir.mkdir(parents=True, exist_ok=True)
        self.traces_dir.mkdir(parents=True, exist_ok=True)
        self.screenshots_dir.mkdir(parents=True, exist_ok=True)
        self.scenarios: list[str] = []
        self._step_seq = 0
        self._closed = False

    def prepare_surface(self, surface: Any) -> str:
        browser = getattr(surface, "browser", None)
        if browser is not None:
            browser.video_dir = str(self.videos_dir)
            browser.trace_dir = str(self.traces_dir)
            browser.screenshot_dir = str(self.screenshots_dir)
            return "page"
        record_to = getattr(surface, "record_to", None)
        if callable(record_to):
            record_to(str(self.videos_dir))
            return "page"
        return "command" if getattr(surface, "name", "") == "command" else "call"

    def start_journey(self, title: str, target: str) -> str:
        scenario_id = f"{self.service}.{title}"
        self.session.append({
            "kind": "scenario_start",
            "scenario": scenario_id,
            "target": target,
            "driver": f"book-{target}",
            "mechanism": "live",
            "covers": [scenario_id],
        })
        self.scenarios.append(scenario_id)
        return scenario_id

    def capture_final_screenshot(self, surface: Any, scenario_id: str) -> Path | None:
        browser = getattr(surface, "browser", None)
        if browser is not None and callable(getattr(browser, "screenshot", None)):
            shot = str(browser.screenshot(f"{scenario_id}-end"))
            if shot and Path(shot).is_file():
                return Path(shot)
        shoot = getattr(surface, "screenshot", None)
        if callable(shoot):
            shot = str(shoot())
            if shot and Path(shot).is_file():
                return Path(shot)
        return None

    def trace_path_of(self, surface: Any) -> Path | None:
        browser = getattr(surface, "browser", None)
        raw = str(getattr(browser, "last_trace", "") if browser is not None else "")
        if raw and Path(raw).is_file():
            return Path(raw)
        return None

    def finish_journey(
        self,
        scenario_id: str,
        target: str,
        result: JourneyResult,
        *,
        final_shot: Path | None = None,
        trace_path: Path | None = None,
    ) -> None:
        assertions = 0
        failures = 0
        first_message = ""
        safe = safe_name(scenario_id)
        wrote_http = False
        for step in result.steps:
            self._step_seq += 1
            step_id = f"s{self._step_seq:04d}"
            now_ms = self.session.offset_ms()
            passed = bool(step.ok)
            error = "" if passed else str(step.note or "")
            self.session.append({
                "kind": "step",
                "id": step_id,
                "scenario": scenario_id,
                "label": str(step.text or step.step),
                "exit_code": 0 if passed else 1,
                "unfinished": False,
                "error": error,
                "started_offset_ms": now_ms,
                "ended_offset_ms": now_ms,
            })
            self.session.append({
                "kind": "assert",
                "id": f"a{self._step_seq:04d}",
                "scenario": scenario_id,
                "step": step_id,
                "action": self._step_seq,
                "covers": [scenario_id],
                "result": "PASS" if passed else "FAIL",
                "message": error,
            })
            assertions += 1
            if not passed:
                failures += 1
                if not first_message:
                    first_message = error
            if target == "call" and not step.skipped:
                trace_file = self.traces_dir / f"{safe}-{step_id}.http.json"
                trace_file.write_text(json.dumps(_step_http_detail(step), indent=2, default=str) + "\n", encoding="utf-8")
                self.session.register_artifact(trace_file, kind="http-trace", scenario=scenario_id, target=target, metadata={"step": step_id})
                wrote_http = True
            if step.shot and Path(step.shot).is_file():
                self.session.register_artifact(Path(step.shot), kind="screenshot", scenario=scenario_id, target=target, metadata={"step": step_id})

        if target == "call" and not wrote_http:
            trace_file = self.traces_dir / f"{safe}-summary.http.json"
            trace_file.write_text(json.dumps({"scenario": scenario_id, "steps": len(result.steps), "ok": result.ok}, indent=2) + "\n", encoding="utf-8")
            self.session.register_artifact(trace_file, kind="http-trace", scenario=scenario_id, target=target)

        if target == "page":
            video = Path(result.video) if result.video else None
            if video is not None and video.is_file():
                try:
                    rel = video.resolve().relative_to(self.spec_dir.resolve()).as_posix()
                except ValueError:
                    rel = str(video)
                self.session.append({"kind": "video", "target": "page", "path": rel})
                self.session.register_artifact(video, kind="video", scenario=scenario_id, target="page")
            if trace_path is not None and trace_path.is_file():
                self.session.register_artifact(trace_path, kind="playwright-trace", scenario=scenario_id, target="page")
            if final_shot is not None and final_shot.is_file():
                self.session.register_artifact(final_shot, kind="screenshot", scenario=scenario_id, target="page")

        self.session.append({
            "kind": "scenario_stop",
            "scenario": scenario_id,
            "target": target,
            "driver": f"book-{target}",
            "status": "passed" if failures == 0 and result.ok else "failed",
            "assertions": assertions,
            "failures": failures,
            **({"message": first_message} if first_message else {}),
        })

    def close(self, *, ok: bool, invalid: bool = False) -> None:
        if self._closed:
            return
        self._closed = True
        status = "invalid" if invalid else ("passed" if ok else "failed")
        if invalid:
            self.session.close(status=status)
            return
        criteria = existing_criteria(self.spec_dir) if self.append else []
        criteria = list(dict.fromkeys([*criteria, *self.scenarios]))
        self.session.close(status=status)
        self.session.finalize_log_artifact()
        evidence = write_evidence_file(self.spec_dir, self.session.run_id, status, criteria)
        self.session.register_artifact(evidence, kind="qa-evidence")
        write_report(self.spec_dir)


def _step_http_detail(step: StepResult) -> dict[str, Any]:
    inner = getattr(step.step, "step", step.step)
    reply = getattr(inner, "reply", None)
    payload: dict[str, Any] = {
        "step": str(step.text or step.step),
        "ok": bool(step.ok),
        "note": str(step.note or ""),
    }
    if reply is not None:
        payload["status"] = getattr(reply, "status", None)
        payload["body"] = getattr(reply, "body", None)
        payload["location"] = getattr(reply, "location", "")
    elif step.app is not None:
        payload["app"] = str(step.app)
    return payload
