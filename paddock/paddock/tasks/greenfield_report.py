"""What a greenfield round's score prints of its operator gates, its repo gates and its phases."""

from __future__ import annotations

from typing import Any

from paddock.tasks import forensics as fx


def operator_gate_lines(gates: list[dict[str, Any]]) -> list[str]:
    """Every operator gate this round stalled on, and every one a person reached into."""
    if not gates:
        return []
    lines = ["", "  operator gates"]
    for g in gates:
        if g["action"] == "hand":
            lines.append(f"  ✋ {g['gate']}")
            where = f" (commit {g['commit']})" if g.get("commit") else ""
            lines.append(f"      ANSWERED BY HAND — {g['note']}{where}")
        else:
            lines.append(f"  ⚠ {g['gate']}")
            lines.append(f"      PARKED — {g['reason']}")
    return lines


def gate_lines(checks: list[dict[str, Any]]) -> list[str]:
    lines = ["", "  repo gates"]
    if not checks:
        lines.append("  (none declared)")
        return lines
    for c in checks:
        mark = "✓" if c["exit"] == 0 else "✗"
        lines.append(f"  {mark} {str(c['name']):<10} exit={c['exit']}")
        if c["exit"] != 0:
            lines.extend(f"      {line}" for line in c["tail"])
    return lines


def phase_lines(phases: list[dict[str, Any]]) -> list[str]:
    lines = ["", "  phases"]
    if not phases:
        return [*lines, "  (nothing recorded — the round did not reach a workflow)"]
    for p in phases:
        mark = "✓" if p["rc"] == 0 else "…" if p["rc"] is None else "✗"
        lines.append(f"  {mark} {str(p['phase']):<20}{fx.minutes(float(p['wall_s'])):>8}  exit={p['rc'] if p['rc'] is not None else 'unfinished'}")
    total = sum(float(p["wall_s"]) for p in phases)
    lines.append(f"    {'total':<20}{fx.minutes(total):>8}")
    return lines
