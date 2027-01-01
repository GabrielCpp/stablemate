"""Antigravity token deduplication and run-summary invalidation tests for pricing."""

from __future__ import annotations

from groom import prices, store
from test_prices import _env, _est, _turn


def test_a_display_name_with_parenthetical_effort_normalizes_to_its_slug():
    overrides = '[models."gemini-4-neon"]\ninput = 3.0\noutput = 15.0\ncache_read = 0.15\ncache_write = 3.0\n'
    with _env(overrides):
        assert prices.price_for("Gemini 4 Neon (High)") == prices.price_for("gemini-4-neon")


def test_reprice_deduplicates_historical_antigravity_cumulative_tokens_but_skips_turn_scoped():
    overrides = '[models."gemini-4-neon"]\ninput = 3.0\noutput = 15.0\ncache_read = 0.15\ncache_write = 3.0\n'
    with _env(overrides):
        t1 = _turn(
            "1" * 16,
            "gemini-4-neon",
            {"input_tokens": 300_000, "output_tokens": 50_000, "cache_read_input_tokens": 4_000_000},
            session="conv-1",
        )
        t1["start_ts"], t1["end_ts"] = 10.0, 20.0
        t1["attrs"]["backend"] = "antigravity"
        t2 = _turn(
            "2" * 16,
            "gemini-4-neon",
            {"input_tokens": 800_000, "output_tokens": 150_000, "cache_read_input_tokens": 14_000_000},
            session="conv-1",
        )
        t2["start_ts"], t2["end_ts"] = 30.0, 40.0
        t2["attrs"]["backend"] = "antigravity"
        t3 = _turn(
            "3" * 16,
            "gemini-4-neon",
            {"input_tokens": 100_000, "output_tokens": 10_000, "cache_read_input_tokens": 1_000_000},
            session="conv-1",
        )
        t3["start_ts"], t3["end_ts"] = 50.0, 60.0
        t3["attrs"]["backend"] = "antigravity"
        t3["attrs"]["usage.scope"] = "turn"
        store.insert_spans([t1, t2, t3])

        store.reprice(run="R1", missing_only=False)

        assert _est("1" * 16) == prices.estimate("gemini-4-neon", 300_000, 50_000, 4_000_000)
        assert _est("2" * 16) == prices.estimate("gemini-4-neon", 500_000, 100_000, 10_000_000)
        assert _est("3" * 16) == prices.estimate("gemini-4-neon", 100_000, 10_000, 1_000_000)


def test_unpriceable_turns_returns_deltas_for_historical_antigravity_sessions():
    with _env():
        t1 = _turn(
            "4" * 16,
            "gemini-4-neon",
            {"input_tokens": 200_000, "output_tokens": 40_000, "cache_read_input_tokens": 1_000_000},
            session="conv-2",
        )
        t1["start_ts"], t1["end_ts"] = 10.0, 20.0
        t1["attrs"]["backend"] = "antigravity"
        t2 = _turn(
            "5" * 16,
            "gemini-4-neon",
            {"input_tokens": 500_000, "output_tokens": 90_000, "cache_read_input_tokens": 3_000_000},
            session="conv-2",
        )
        t2["start_ts"], t2["end_ts"] = 30.0, 40.0
        t2["attrs"]["backend"] = "antigravity"
        store.insert_spans([t1, t2])

        rows = {row["span_id"]: row for row in store.unpriceable_turns("R1")}
        assert (rows["4" * 16]["input_tokens"], rows["4" * 16]["output_tokens"], rows["4" * 16]["cache_read_tokens"]) == (
            200_000,
            40_000,
            1_000_000,
        )
        assert (rows["5" * 16]["input_tokens"], rows["5" * 16]["output_tokens"], rows["5" * 16]["cache_read_tokens"]) == (
            300_000,
            50_000,
            2_000_000,
        )


def test_node_costs_and_run_spans_deduplicate_historical_antigravity_output_tokens():
    t1 = _turn(
        "6" * 16,
        "gemini-4-neon",
        {"input_tokens": 300_000, "output_tokens": 50_000, "cache_read_input_tokens": 4_000_000},
        session="conv-3",
    )
    t1["start_ts"], t1["end_ts"] = 10.0, 20.0
    t1["attrs"]["backend"] = "antigravity"
    t1["attrs"]["work_id"] = "S1"
    t2 = _turn(
        "7" * 16,
        "gemini-4-neon",
        {"input_tokens": 800_000, "output_tokens": 150_000, "cache_read_input_tokens": 14_000_000},
        session="conv-3",
    )
    t2["start_ts"], t2["end_ts"] = 30.0, 40.0
    t2["attrs"]["backend"] = "antigravity"
    t2["attrs"]["work_id"] = "S1"
    t3 = _turn(
        "8" * 16,
        "gemini-4-neon",
        {"input_tokens": 100_000, "output_tokens": 10_000, "cache_read_input_tokens": 1_000_000},
        session="conv-3",
    )
    t3["start_ts"], t3["end_ts"] = 50.0, 60.0
    t3["attrs"]["backend"] = "antigravity"
    t3["attrs"]["usage.scope"] = "turn"
    t3["attrs"]["work_id"] = "S1"
    store.insert_spans([t1, t2, t3])

    nodes = store.node_costs("R1")
    assert nodes[0]["output_tokens"] == 160_000

    from groom.store.run_cache import run_spans

    spans = {s["span_id"]: s for s in run_spans("R1")}
    assert spans["6" * 16]["profile_output_tokens"] == 50_000
    assert spans["7" * 16]["profile_output_tokens"] == 100_000
    assert spans["8" * 16]["profile_output_tokens"] == 10_000
    assert spans["7" * 16]["profile_input_tokens"] == 500_000
    assert spans["7" * 16]["profile_cache_read_tokens"] == 10_000_000

    from groom.store.loops import _node_laps

    laps = _node_laps("R1")[nodes[0]["node"]][("R1", "S1")]
    assert [lap.output_tokens for lap in laps] == [50_000, 100_000, 10_000]


def test_apply_estimates_marks_run_summary_pending_for_recalculation():
    overrides = '[models."gemini-4-neon"]\ninput = 3.0\noutput = 15.0\ncache_read = 0.15\ncache_write = 3.0\n'
    with _env(overrides):
        t1 = _turn("6" * 16, "gemini-4-neon", {"input_tokens": 100_000, "output_tokens": 10_000})
        store.insert_spans([t1])
        conn = store._connection()
        conn.execute(
            "INSERT INTO run_summary (run_id, state, last_ts, est_usd) VALUES ('R1', 'ready', 2.0, 0.0)"
        )
        conn.commit()

        store.reprice(run="R1", missing_only=False)

        row = conn.execute("SELECT state FROM run_summary WHERE run_id = 'R1'").fetchone()
        assert row["state"] == "pending"
