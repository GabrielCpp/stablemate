"""The rate card, and the estimate it puts beside a turn's reported cost."""

from __future__ import annotations

import contextlib
import json
import os
import tempfile
from collections.abc import Iterator
from pathlib import Path

from groom import prices, store, turns


@contextlib.contextmanager
def _env(overrides: str = "") -> Iterator[Path]:
    """A throwaway groom.db and price-override file, both discarded afterwards."""
    prev_db, prev_prices = os.environ.get("GROOM_DB"), os.environ.get(prices.PRICES_FILE_ENV)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "prices.toml"
        if overrides:
            path.write_text(overrides, encoding="utf-8")
        os.environ["GROOM_DB"] = str(Path(tmp) / "groom.db")
        os.environ[prices.PRICES_FILE_ENV] = str(path)
        store.reset()
        prices.reset()
        try:
            yield path
        finally:
            store.reset()
            prices.reset()
            for key, value in (("GROOM_DB", prev_db), (prices.PRICES_FILE_ENV, prev_prices)):
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value


def _turn(
    span_id: str,
    model: str,
    tokens: dict[str, int],
    cost: float | None = None,
    session: str = "",
) -> dict:
    attrs: dict[str, object] = {"model": model, "workhorse.node": "plan-qa"}
    if session:
        attrs["session.id"] = session
        attrs["backend"] = "acme-cli"
    attrs.update({f"usage.{key}": value for key, value in tokens.items()})
    if cost is not None:
        attrs["total_cost_usd"] = cost
    return {
        "span_id": span_id, "trace_id": "tr", "run_id": "R1", "workflow": "coder",
        "node": "plan-qa", "name": "agent_turn", "start_ts": 1.0, "end_ts": 2.0,
        "attrs": attrs,
    }


_TOKENS = {
    "input_tokens": 1_000_000,
    "output_tokens": 1_000_000,
    "cache_read_input_tokens": 1_000_000,
    "cache_creation_input_tokens": 1_000_000,
}


def _est(span_id: str) -> float | None:
    row = store._connection().execute(
        "SELECT est_cost_usd FROM spans WHERE span_id = ?", (span_id,)
    ).fetchone()
    return row["est_cost_usd"]


def _priced_model(span_id: str) -> str | None:
    row = store._connection().execute(
        "SELECT priced_model FROM spans WHERE span_id = ?", (span_id,)
    ).fetchone()
    return row["priced_model"]


def test_a_model_the_table_does_not_name_is_not_priced():
    with _env():
        assert prices.price_for("claude-sonnet-5") is not None
        assert prices.price_for("some-model-4") is None
        assert prices.estimate("some-model-4", 1000, 1000) is None


def test_a_dated_or_routed_id_prices_as_the_model_it_names():
    with _env():
        dated = prices.price_for("claude-sonnet-4-5-20250929")
        assert dated is not None and dated.input == 3.00
        assert prices.price_for("openrouter/anthropic/claude-haiku-4-5") is not None


def test_a_model_recorded_with_a_leading_at_prices_as_the_model_it_names():
    with _env():
        named = prices.price_for("@gpt-5.6-terra")
        assert named is not None and named == prices.price_for("gpt-5.6-terra")


def test_the_gpt_6_astra_model_prices_as_its_explicit_row():
    with _env():
        assert prices.price_for("gpt-6.2-astra") == prices.Price(
            input=8.00, output=40.00, cache_read=0.40, cache_write=10.00
        )


def test_an_antigravity_turn_prices_as_the_model_its_effort_suffix_names():
    with _env():
        tokens = {"input_tokens": 18_424, "output_tokens": 28, "cache_read_input_tokens": 14_040}
        store.insert_spans([_turn("a" * 16, "gemini-3.8-flash-low", tokens)])
        assert _est("a" * 16) == (18_424 * 0.75 + 28 * 3.75 + 14_040 * 0.075) / 1e6
        assert _priced_model("a" * 16) == "gemini-3.8-flash-low"
        for model in ("gemini-4-hydrogen-xhigh", "claude-opus-4-6-thinking"):
            assert prices.price_for(model) == prices.price_for(model.rsplit("-", 1)[0])
            assert prices.price_for(model) is not None


def test_a_turn_on_a_current_claude_model_prices_at_its_list_rates():
    with _env():
        expected = {
            "claude-fable-5-2": (8.00, 40.00, 0.20),
            "claude-opus-5-6": (4.00, 20.00, 0.20),
            "claude-opus-5-5": (4.00, 20.00, 0.20),
            "claude-sonnet-5-6": (2.00, 10.00, 0.10),
            "claude-sonnet-5-5": (2.00, 10.00, 0.10),
            "claude-haiku-5-5": (0.10, 0.50, 0.01),
            "claude-sonnet-5": (2.00, 10.00, 0.20),
        }
        for model, rates in expected.items():
            price = prices.price_for(model)
            assert price is not None, model
            assert (price.input, price.output, price.cache_read) == rates, model


def test_the_override_file_extends_and_corrects_the_built_in_table():
    with _env('[models."acme/fast-1"]\ninput = 2.0\noutput = 8.0\n'):
        added = prices.price_for("acme/fast-1")
        assert added is not None
        assert (added.input, added.output) == (2.0, 8.0)
        assert added.cache_read == 0.2 and added.cache_write == 4.0

    with _env('[models."claude-haiku-4-5"]\ninput = 9.0\noutput = 9.0\n'):
        corrected = prices.price_for("claude-haiku-4-5")
        assert corrected is not None and corrected.input == 9.0


def test_a_malformed_override_file_is_ignored_rather_than_fatal():
    with _env("this is not toml {{{"):
        assert prices.price_for("claude-sonnet-5") is not None

    with _env('[models."acme/fast-1"]\ninput = 2.0\n'):
        assert prices.price_for("acme/fast-1") is None
        assert prices.price_for("claude-sonnet-5") is not None


def test_a_turn_reporting_no_tokens_at_all_gets_no_estimate():
    with _env():
        assert prices.estimate("claude-sonnet-5", None, None, None, None) is None
        assert prices.estimate("claude-sonnet-5", 1_000_000, None) == 2.0


def test_an_estimate_is_stamped_at_ingest_beside_the_reported_cost():
    with _env():
        store.insert_spans([_turn("a" * 16, "claude-sonnet-5", _TOKENS, cost=12.34)])
        assert _est("a" * 16) == 16.20
        row = store._connection().execute(
            "SELECT total_cost_usd, est_cost_usd FROM spans"
        ).fetchone()
        assert row["total_cost_usd"] == 12.34 and row["est_cost_usd"] == 16.20


def test_a_run_turn_span_carries_its_token_estimate():
    with _env():
        store.insert_spans([_turn("a" * 16, "claude-sonnet-5", _TOKENS, cost=12.34)])
        spans = store.run_turn_spans("R1")
        assert [span["est_cost_usd"] for span in spans] == [16.20]


def test_reprice_fills_in_turns_that_predate_the_column():
    with _env():
        store.insert_spans([_turn("b" * 16, "claude-sonnet-5", _TOKENS)])
        store._connection().execute("UPDATE spans SET est_cost_usd = NULL")
        store._connection().commit()

        result = store.reprice()
        assert result["priced"] == 1 and result["considered"] == 1
        assert _est("b" * 16) == 16.20
        assert store.reprice()["considered"] == 0


def test_reprice_all_redoes_turns_after_a_rate_changes():
    with _env() as path:
        store.insert_spans([_turn("c" * 16, "claude-haiku-4-5", _TOKENS)])
        first = _est("c" * 16)
        assert first is not None

        path.write_text('[models."claude-haiku-4-5"]\ninput = 2.0\noutput = 10.0\n')
        prices.reset()
        assert store.reprice()["considered"] == 0
        assert store.reprice(missing_only=False)["priced"] == 1
        assert _est("c" * 16) != first


def test_the_turns_no_rate_covers_stay_countable():
    with _env():
        store.insert_spans([
            _turn("d" * 16, "claude-sonnet-5", _TOKENS),
            _turn("e" * 16, "openai/gpt-9-imaginary", _TOKENS),
            _turn("f" * 16, "", _TOKENS),
        ])
        assert store.unpriced_models() == {
            "openai/gpt-9-imaginary": 1, "(no model recorded)": 1
        }
        assert _est("e" * 16) is None and _est("f" * 16) is None

        result = store.reprice(missing_only=False)
        assert result["priced"] == 1
        assert result["unpriced"] == {"openai/gpt-9-imaginary": 1, "(no model recorded)": 1}


def test_node_costs_reports_the_estimate_beside_the_bill_and_never_folded_in():
    with _env():
        store.insert_spans([
            _turn("g" * 16, "claude-sonnet-5", _TOKENS, cost=12.34),
            _turn("h" * 16, "openai/gpt-9-imaginary", _TOKENS, cost=0.0),
        ])
        row = store.node_costs(run="R1")[0]
        assert row["cost_usd"] == 12.34
        assert row["est_cost_usd"] == 16.20
        assert row["est_turns"] == 1
        assert row["turns"] == 2


@contextlib.contextmanager
def _cli_store(sessions: dict[str, list[str]]) -> Iterator[None]:
    """A fake CLI whose store answers a session id with a transcript naming models."""
    from workhorse.runner import transcript as capture

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for session, models in sessions.items():
            lines = [json.dumps({"message": {"model": model}}) for model in models]
            (root / f"{session}.jsonl").write_text("\n".join(lines), encoding="utf-8")
        previous = capture._STORES.get("acme-cli")
        capture._STORES["acme-cli"] = lambda session: [
            path for path in [root / f"{session}.jsonl"] if path.is_file()
        ]
        try:
            yield
        finally:
            if previous is None:
                capture._STORES.pop("acme-cli", None)
            else:
                capture._STORES["acme-cli"] = previous


def test_an_alias_is_priced_by_the_model_its_session_store_names():
    with _env(), _cli_store({"s1": ["claude-sonnet-5"]}):
        store.insert_spans([_turn("i" * 16, "sonnet", _TOKENS, session="s1")])
        assert _est("i" * 16) is None

        result = turns.resolve_models()
        assert result["priced"] == 1 and result["sessions_read"] == 1
        assert result["resolved"] == {"sonnet -> claude-sonnet-5": 1}
        assert _est("i" * 16) == 16.20
        assert _priced_model("i" * 16) == "claude-sonnet-5"
        assert store.unpriced_models() == {}


def test_an_alias_a_session_leaves_ambiguous_is_not_priced():
    with _env(), _cli_store({"s1": ["claude-opus-5", "claude-sonnet-5"]}):
        store.insert_spans([
            _turn("j" * 16, "opus", _TOKENS, session="s1"),
            _turn("k" * 16, "claude", _TOKENS, session="s1"),
        ])
        result = turns.resolve_models()
        assert result["resolved"] == {"opus -> claude-opus-5": 1}
        assert _est("j" * 16) == 40.50
        assert _est("k" * 16) is None
        assert result["unresolved"] == {"claude": 1}


def test_a_session_naming_only_models_with_no_rate_stays_unresolved():
    with _env(), _cli_store({"s1": ["acme/fast-1"]}):
        store.insert_spans([_turn("l1" + "m" * 14, "fast", _TOKENS, session="s1")])
        result = turns.resolve_models()
        assert result["priced"] == 0 and result["unresolved"] == {"fast": 1}
        assert _est("l1" + "m" * 14) is None


def test_resolution_reads_no_session_for_a_turn_that_records_none():
    with _env(), _cli_store({"s1": ["claude-sonnet-5"]}):
        store.insert_spans([_turn("n" * 16, "sonnet", _TOKENS)])
        result = turns.resolve_models()
        assert result["sessions_read"] == 0 and result["unresolved"] == {"sonnet": 1}


def test_a_dry_run_resolution_writes_nothing():
    with _env(), _cli_store({"s1": ["claude-sonnet-5"]}):
        store.insert_spans([_turn("o" * 16, "sonnet", _TOKENS, session="s1")])
        assert turns.resolve_models(dry_run=True)["priced"] == 1
        assert _est("o" * 16) is None


def test_repricing_a_resolved_turn_uses_the_model_not_the_alias():
    with _env() as path, _cli_store({"s1": ["claude-haiku-4-5"]}):
        store.insert_spans([_turn("p" * 16, "haiku", _TOKENS, session="s1")])
        turns.resolve_models()
        first = _est("p" * 16)
        assert first is not None

        path.write_text('[models."claude-haiku-4-5"]\ninput = 2.0\noutput = 10.0\n')
        prices.reset()
        result = store.reprice(missing_only=False)
        assert result["priced"] == 1 and result["unpriced"] == {}
        assert _est("p" * 16) != first


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in fns:
        try:
            fn()
            print(f"PASS  {fn.__name__}")
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"FAIL  {fn.__name__}: {type(e).__name__}: {e}")
    print(f"\n{len(fns) - failed}/{len(fns)} passed")
    raise SystemExit(1 if failed else 0)


def test_a_claude_turn_that_spent_no_tokens_charges_nothing():
    with _env():
        zero = {key: 0 for key in _TOKENS}
        worked = _turn("q" * 16, "claude-sonnet-5", _TOKENS, cost=5.56)
        capped = _turn("r" * 16, "claude-sonnet-5", zero, cost=5.56)
        for span in (worked, capped):
            span["attrs"]["backend"] = "claude"
        store.insert_spans([worked, capped])

        charged = {span["span_id"]: span["profile_cost_usd"] for span in store.run_turn_spans("R1")}

        assert charged == {"q" * 16: 5.56, "r" * 16: 0.0}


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
