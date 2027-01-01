"""QA recording helper for layered book plays."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


class SessionRecorder:
    def __init__(self, recorder: Any = None, scenario_prefix: str = "") -> None:
        self.recorder = recorder
        self.scenario_prefix = scenario_prefix
        self._recorded: dict[str, dict[str, Any]] = {}
        self._step_seq = 0

    def _scenario_id(self, entry_name: str) -> str:
        return f"{self.scenario_prefix}:{entry_name}" if self.scenario_prefix else entry_name

    def _ensure_scenario(self, entry_name: str, surface: str) -> str:
        assert self.recorder is not None
        scenario_id = self._scenario_id(entry_name)
        if scenario_id not in self._recorded:
            self._recorded[scenario_id] = {
                "target": surface,
                "driver": f"layered-{surface}",
                "assertions": 0,
                "failures": 0,
                "message": "",
            }
            self.recorder.append({
                "kind": "scenario_start",
                "scenario": scenario_id,
                "target": surface,
                "driver": f"layered-{surface}",
                "mechanism": "live",
                "covers": [scenario_id],
            })
        return scenario_id

    def record_step(
        self,
        entry_name: str,
        surface: str,
        label: str,
        passed: bool,
        *,
        detail: dict[str, Any] | None = None,
        error: str = "",
        screenshots: list[Path] | None = None,
    ) -> None:
        if self.recorder is None:
            return
        scenario_id = self._ensure_scenario(entry_name, surface)
        self._step_seq += 1
        step_id = f"s{self._step_seq:04d}"
        now_ms = self.recorder.offset_ms()
        self.recorder.append({
            "kind": "step",
            "id": step_id,
            "scenario": scenario_id,
            "label": label,
            "exit_code": 0 if passed else 1,
            "unfinished": False,
            "error": error,
            "started_offset_ms": now_ms,
            "ended_offset_ms": now_ms,
        })
        self.recorder.append({
            "kind": "assert",
            "id": f"a{self._step_seq:04d}",
            "scenario": scenario_id,
            "step": step_id,
            "action": self._step_seq,
            "covers": [scenario_id],
            "result": "PASS" if passed else "FAIL",
            "message": error,
        })
        info = self._recorded[scenario_id]
        info["assertions"] += 1
        if not passed:
            info["failures"] += 1
            if not info["message"]:
                info["message"] = error
        traces_dir = self.recorder.qa_dir / "traces"
        traces_dir.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r"[^A-Za-z0-9._-]+", "-", scenario_id).strip("-._") or "entry"
        if detail and surface == "call":
            trace_file = traces_dir / f"{safe}-{step_id}.http.json"
            trace_file.write_text(json.dumps(detail, indent=2) + "\n", encoding="utf-8")
            self.recorder.register_artifact(trace_file, kind="http-trace", scenario=scenario_id, target=surface, metadata={"step": step_id})
        elif detail and surface == "command":
            out_file = traces_dir / f"{safe}-{step_id}.command.txt"
            lines = [
                f"argv: {json.dumps(detail.get('argv', []))}",
                f"env_keys: {', '.join(detail.get('env_keys', []))}",
                f"exit: {detail.get('exit')}",
                "--- stdin ---",
                str(detail.get("stdin", "")),
                "--- stdout ---",
                str(detail.get("stdout", "")),
                "--- stderr ---",
                str(detail.get("stderr", "")),
            ]
            out_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
            self.recorder.register_artifact(out_file, kind="command-output", scenario=scenario_id, target=surface, metadata={"step": step_id})
        for shot in screenshots or ():
            if shot.is_file():
                self.recorder.register_artifact(shot, kind="screenshot", scenario=scenario_id, target=surface, metadata={"step": step_id})

    def record_browser_media(self, video_path: Path | None, trace_path: Path | None) -> None:
        if self.recorder is None:
            return
        page_scenarios = [sid for sid, info in self._recorded.items() if info["target"] == "page"]
        if video_path is not None and video_path.is_file():
            try:
                rel = video_path.resolve().relative_to(self.recorder.spec_dir.resolve()).as_posix()
            except ValueError:
                rel = str(video_path)
            self.recorder.append({"kind": "video", "target": "page", "path": rel})
            for sid in page_scenarios:
                self.recorder.register_artifact(video_path, kind="video", scenario=sid, target="page")
        if trace_path is not None and trace_path.is_file():
            for sid in page_scenarios:
                self.recorder.register_artifact(trace_path, kind="playwright-trace", scenario=sid, target="page")

    def finish(self) -> None:
        if self.recorder is None:
            return
        for scenario_id, info in self._recorded.items():
            self.recorder.append({
                "kind": "scenario_stop",
                "scenario": scenario_id,
                "target": info["target"],
                "driver": info["driver"],
                "status": "passed" if info["failures"] == 0 else "failed",
                "assertions": info["assertions"],
                "failures": info["failures"],
                **({"message": info["message"]} if info["message"] else {}),
            })

    @property
    def recorded_scenarios(self) -> list[str]:
        return list(self._recorded)
