from __future__ import annotations


class WaitTotals:
    _wait_owner: WaitTotals
    _cap_waited_s: float
    _operator_waited_s: float

    def _write_run_json(self, terminal: str | None, error: str | None = None) -> None:
        raise NotImplementedError

    def _init_waits(self, cap_s: float = 0.0, operator_s: float = 0.0) -> None:
        self._wait_owner = self
        self._cap_waited_s = cap_s
        self._operator_waited_s = operator_s

    @property
    def cap_waited_s(self) -> float:
        return self._wait_owner._cap_waited_s

    @property
    def operator_waited_s(self) -> float:
        return self._wait_owner._operator_waited_s

    def record_cap_wait(self, seconds: float) -> None:
        """Add ``seconds`` of usage-cap sleep to the run's total, so the wall-clock budget leaves it out."""
        owner = self._wait_owner
        owner._cap_waited_s += seconds
        owner._write_run_json(terminal=None)

    def record_operator_wait(self, seconds: float) -> None:
        """Add ``seconds`` parked on an answered operator gate to the run's total, so the wall-clock budget leaves it out."""
        owner = self._wait_owner
        owner._operator_waited_s += seconds
        owner._write_run_json(terminal=None)
