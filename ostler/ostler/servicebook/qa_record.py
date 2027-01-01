from __future__ import annotations

import json
from contextlib import suppress
from pathlib import Path
from typing import Any

from ostler.qa.recorder import existing_criteria, open_recorder, safe_name
from ostler.qa.report import write_report
from ostler.qa.session import QaSession
from ostler.qa.v2 import write_evidence_file


class ServiceBookQaRecorder:
    def __init__(self, spec_dir: Path, service: str, *, append: bool) -> None:
        self.spec_dir = spec_dir
        self.service = service
        self.append = append
        self.session: QaSession = open_recorder(spec_dir, service, append=append, prefix="servicebook")
        self.videos_dir = self.session.qa_dir / "videos"
        self.traces_dir = self.session.qa_dir / "traces"
        self.screenshots_dir = self.session.qa_dir / "screenshots"
        self.videos_dir.mkdir(parents=True, exist_ok=True)
        self.traces_dir.mkdir(parents=True, exist_ok=True)
        self.screenshots_dir.mkdir(parents=True, exist_ok=True)
        self.scenarios: list[str] = []
        self._step_seq = 0
        self._closed = False
        self._current_scenario: str | None = None
        self._current_calls: list[dict[str, Any]] = []
        self._current_commands: list[dict[str, Any]] = []

    def prepare_pages(self, pages: Any) -> None:
        pages.video_dir = str(self.videos_dir)
        pages.trace_dir = str(self.traces_dir)
        pages.screenshot_dir = str(self.screenshots_dir)

    def start_journey(self, name: str, *, pages: Any = None) -> str:
        scenario_id = f"{self.service}.{name}"
        self._current_scenario = scenario_id
        self._current_calls = []
        self._current_commands = []
        start = getattr(pages, "start_scenario", None)
        if callable(start):
            start(safe_name(scenario_id))
        return scenario_id

    def record_call(self, payload: dict[str, Any]) -> None:
        if self._current_scenario is not None:
            self._current_calls.append(payload)

    def record_command(self, payload: dict[str, Any]) -> None:
        if self._current_scenario is not None:
            self._current_commands.append(payload)

    def finish_journey(
        self,
        scenario_id: str,
        title: str,
        *,
        ok: bool,
        message: str = "",
        due: str | None = None,
        pages: Any = None,
    ) -> None:
        safe = safe_name(scenario_id)
        shot: Path | None = None
        video: Path | None = None
        trace: Path | None = None
        if pages is not None and getattr(pages, "has_open_windows", False):
            shot, video, trace = pages.finish_scenario(safe)
            target = str(getattr(pages, "surface_kind", "page") or "page")
        elif self._current_commands and not self._current_calls:
            target = "command"
        else:
            target = "call"
        if pages is not None and not getattr(pages, "has_open_windows", False) and hasattr(pages, "_scenario_name"):
            pages._scenario_name = None

        self.session.append({
            "kind": "scenario_start",
            "scenario": scenario_id,
            "target": target,
            "driver": f"servicebook-{target}",
            "mechanism": "live",
            "covers": [scenario_id],
        })
        self.scenarios.append(scenario_id)

        self._step_seq += 1
        step_id = f"s{self._step_seq:04d}"
        now_ms = self.session.offset_ms()
        passed = bool(ok) or due is not None
        error = "" if passed else message
        self.session.append({
            "kind": "step",
            "id": step_id,
            "scenario": scenario_id,
            "label": title,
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

        if target == "call":
            trace_file = self.traces_dir / f"{safe}-{step_id}.http.json"
            body: dict[str, Any] = {
                "scenario": scenario_id,
                "title": title,
                "ok": passed,
                "calls": self._current_calls,
            }
            if error:
                body["error"] = error
            trace_file.write_text(json.dumps(body, indent=2, default=str) + "\n", encoding="utf-8")
            self.session.register_artifact(
                trace_file,
                kind="http-trace",
                scenario=scenario_id,
                target=target,
                metadata={"step": step_id},
            )
        elif target == "command":
            out_file = self.traces_dir / f"{safe}-{step_id}.cmd.json"
            out_file.write_text(
                json.dumps(
                    {
                        "scenario": scenario_id,
                        "title": title,
                        "ok": passed,
                        "commands": self._current_commands,
                    },
                    indent=2,
                    default=str,
                )
                + "\n",
                encoding="utf-8",
            )
            self.session.register_artifact(
                out_file,
                kind="command-output",
                scenario=scenario_id,
                target=target,
                metadata={"step": step_id},
            )
        elif target in ("page", "mobile", "desktop"):
            if video is not None and video.is_file():
                try:
                    rel = video.resolve().relative_to(self.spec_dir.resolve()).as_posix()
                except ValueError:
                    rel = str(video)
                self.session.append({"kind": "video", "target": target, "path": rel})
                self.session.register_artifact(video, kind="video", scenario=scenario_id, target=target)
            if target == "page" and trace is not None and trace.is_file():
                self.session.register_artifact(trace, kind="playwright-trace", scenario=scenario_id, target=target)
            if shot is not None and shot.is_file():
                self.session.register_artifact(shot, kind="screenshot", scenario=scenario_id, target=target)
            if self._current_calls:
                trace_file = self.traces_dir / f"{safe}-{step_id}.http.json"
                trace_file.write_text(
                    json.dumps({"scenario": scenario_id, "calls": self._current_calls}, indent=2, default=str) + "\n",
                    encoding="utf-8",
                )
                self.session.register_artifact(
                    trace_file,
                    kind="http-trace",
                    scenario=scenario_id,
                    target=target,
                    metadata={"step": step_id},
                )

        self.session.append({
            "kind": "scenario_stop",
            "scenario": scenario_id,
            "target": target,
            "driver": f"servicebook-{target}",
            "status": "passed" if passed else "failed",
            "assertions": 1,
            "failures": 0 if passed else 1,
            **({"message": error} if error else {}),
        })
        self._current_scenario = None
        self._current_calls = []
        self._current_commands = []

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


def capture_windows(
    windows: list[Any],
    closed: list[Any],
    safe: str,
    *,
    screenshot_dir: str | None,
    trace_dir: str | None,
) -> tuple[Path | None, Path | None, Path | None]:
    shot_path: Path | None = None
    video_path: Path | None = None
    trace_path: Path | None = None
    for idx, window in enumerate(windows):
        suffix = "" if idx == 0 else f"-{idx}"
        if screenshot_dir and window.page is not None:
            candidate = Path(screenshot_dir) / f"{safe}{suffix}-end.png"
            with suppress(Exception):
                window.page.screenshot(path=str(candidate), full_page=False)
            if candidate.is_file() and candidate.stat().st_size > 0 and shot_path is None:
                shot_path = candidate
        video_obj = getattr(window.page, "video", None) if window.page is not None else None
        if trace_dir:
            candidate_trace = Path(trace_dir) / f"{safe}{suffix}.zip"
            with suppress(Exception):
                window.context.tracing.stop(path=str(candidate_trace))
            if candidate_trace.is_file() and candidate_trace.stat().st_size > 0 and trace_path is None:
                trace_path = candidate_trace
        closed.append(window)
        with suppress(Exception):
            window.context.close()
        if video_obj is not None:
            with suppress(Exception):
                raw_video = Path(str(video_obj.path()))
                if raw_video.is_file() and raw_video.stat().st_size > 0 and video_path is None:
                    video_path = raw_video
    return shot_path, video_path, trace_path
