"""Unit tests for trader_bot.backtest.output.serialize_result.

Coverage strategy:
* Sanity: 4 files created, each non-empty (or empty for 0 records).
* Lossless: count records / events matches input.
* Roundtrip: json.loads(metadata) + yaml.safe_load(config) yield
  dicts whose keys match the input dataclasses / Pydantic models.
* Atomicity: no `.tmp` residual after successful write.
* Idempotence: re-running overwrites existing files cleanly.
* SHA256: computed digests match `hashlib.sha256(file_bytes).hexdigest()`.
* Helpers: `_json_default` coerce date/datetime/Path; raises on unknown.
* `_sha256_file` chunk-reads (smoke test).

Per brief v1.1 lock L1-L3 + DEC-013.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
import yaml

from trader_bot.backtest.output import (
    _json_default,
    _sha256_file,
    serialize_result,
)
from trader_bot.backtest.types import (
    BacktestConfig,
    BacktestMetadata,
    BacktestResult,
    SerializeReport,
)
from trader_bot.strategy.config import PortfolioConfig, load_strategy_config
from trader_bot.strategy.types import (
    ExitLeg,
    Phase,
    TradeEvent,
    TradeRecord,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
@pytest.fixture
def strategy_cfg():
    return load_strategy_config(Path("configs/strategy_shl_us_v1.1.yaml"))


@pytest.fixture
def portfolio_cfg():
    return PortfolioConfig()


@pytest.fixture
def minimal_config(strategy_cfg, portfolio_cfg) -> BacktestConfig:
    return BacktestConfig(
        start_date=date(2024, 1, 2),
        end_date=date(2024, 3, 31),
        warm_up_years=0,
        universe_source="configs/universe_sp500_nasdaq100.yaml",
        strategy=strategy_cfg,
        portfolio=portfolio_cfg,
        log_level="INFO",
        selection_seed=42,
        output_dir=None,
    )


def _build_minimal_metadata() -> BacktestMetadata:
    now = datetime(2024, 4, 1, 12, 0, 0, tzinfo=UTC)
    return BacktestMetadata(
        run_id="00000000-0000-4000-8000-000000000001",
        config_hash="a" * 64,
        universe_snapshot_date=date(2024, 1, 2),
        universe_size=3,
        start_date=date(2024, 1, 2),
        end_date=date(2024, 3, 31),
        started_at=now,
        completed_at=now,
        duration_seconds=12.5,
        n_trades_total=2,
        n_trades_executed=1,
        n_trades_cancelled=1,
        n_trades_end_of_backtest=0,
    )


def _build_minimal_record(trade_id: str = "trade-1") -> TradeRecord:
    return TradeRecord(
        trade_id=trade_id,
        ticker="AAPL",
        signal_date=date(2024, 1, 5),
        breakout_date=date(2024, 1, 5),
        entry_date=date(2024, 1, 8),
        exit_date=date(2024, 1, 12),
        duration_days=4,
        duration_weeks=0,
        entry_price=100.0,
        stop_initial=95.0,
        r_initial=5.0,
        qty_initial=10,
        target_r1=105.0,
        target_r2=110.0,
        entry_max=102.0,
        pivot=100.0,
        exit_price_avg=98.0,
        exits=(ExitLeg(
            leg_date=date(2024, 1, 12),
            price=98.0, qty=10, reason="STOP_PHYSICAL",
        ),),
        pnl_r=-0.4, pnl_dollars=-20.0, pnl_eur=-20.0, pnl_pct=-0.02,
        max_phase_reached=Phase.OPEN_RISK,
        final_regime=None, n_regime_changes=0,
        exit_reason="STOP_PHYSICAL",
        splits_applied=(),
        event_ids=("evt-1",),
        score_at_signal=80.0,
        risk_budget_eur=100.0,
        fx_rate_usd_per_eur=1.1,
    )


def _build_minimal_event(event_id: str = "evt-1") -> TradeEvent:
    return TradeEvent(
        event_id=event_id, trade_id="trade-1", ticker="AAPL",
        timestamp=date(2024, 1, 5),
        event_type="ORDER_EXECUTED",
        payload={"ohlcv_date": date(2024, 1, 5), "ticker": "AAPL"},
    )


@pytest.fixture
def minimal_result() -> BacktestResult:
    return BacktestResult(
        records=(_build_minimal_record(),),
        events=(_build_minimal_event(),),
        metadata=_build_minimal_metadata(),
    )


@pytest.fixture
def empty_result() -> BacktestResult:
    return BacktestResult(
        records=(), events=(), metadata=_build_minimal_metadata(),
    )


# ===========================================================================
# Core serialize_result tests
# ===========================================================================
class TestSerializeResultSanity:
    def test_creates_four_files(
        self, tmp_path: Path, minimal_config, minimal_result,
    ) -> None:
        report = serialize_result(minimal_result, minimal_config, tmp_path)
        assert report.records_path.exists()
        assert report.events_path.exists()
        assert report.metadata_path.exists()
        assert report.config_path.exists()
        # 4 files = `output_dir` contains exactly 4 entries (no .tmp residual).
        assert sorted(p.name for p in tmp_path.iterdir()) == [
            "config.yaml", "events.jsonl", "metadata.json", "records.jsonl",
        ]

    def test_creates_output_dir_if_missing(
        self, tmp_path: Path, minimal_config, minimal_result,
    ) -> None:
        target = tmp_path / "sub" / "nested" / "out"
        report = serialize_result(minimal_result, minimal_config, target)
        assert target.exists()
        assert report.output_dir == target

    def test_report_returns_correct_counts(
        self, tmp_path: Path, minimal_config, minimal_result,
    ) -> None:
        report = serialize_result(minimal_result, minimal_config, tmp_path)
        assert report.n_records == len(minimal_result.records)
        assert report.n_events == len(minimal_result.events)
        assert report.bytes_written > 0


class TestSerializeResultJsonl:
    def test_records_jsonl_one_line_per_record(
        self, tmp_path: Path, minimal_config,
    ) -> None:
        records = (
            _build_minimal_record("t-1"),
            _build_minimal_record("t-2"),
            _build_minimal_record("t-3"),
        )
        result = BacktestResult(
            records=records, events=(),
            metadata=_build_minimal_metadata(),
        )
        report = serialize_result(result, minimal_config, tmp_path)
        lines = report.records_path.read_text("utf-8").splitlines()
        assert len(lines) == 3
        # Each line is a valid JSON object.
        for line in lines:
            obj = json.loads(line)
            assert "trade_id" in obj

    def test_events_jsonl_one_line_per_event(
        self, tmp_path: Path, minimal_config,
    ) -> None:
        events = (
            _build_minimal_event("e-1"),
            _build_minimal_event("e-2"),
        )
        result = BacktestResult(
            records=(), events=events,
            metadata=_build_minimal_metadata(),
        )
        report = serialize_result(result, minimal_config, tmp_path)
        lines = report.events_path.read_text("utf-8").splitlines()
        assert len(lines) == 2
        for line in lines:
            obj = json.loads(line)
            assert obj["event_type"] == "ORDER_EXECUTED"

    def test_empty_records_produces_empty_file(
        self, tmp_path: Path, minimal_config, empty_result,
    ) -> None:
        report = serialize_result(empty_result, minimal_config, tmp_path)
        # File exists but is empty (0 records).
        assert report.records_path.read_text("utf-8") == ""
        assert report.n_records == 0

    def test_empty_events_produces_empty_file(
        self, tmp_path: Path, minimal_config, empty_result,
    ) -> None:
        report = serialize_result(empty_result, minimal_config, tmp_path)
        assert report.events_path.read_text("utf-8") == ""
        assert report.n_events == 0


class TestSerializeResultMetadataJson:
    def test_metadata_json_is_valid_json(
        self, tmp_path: Path, minimal_config, minimal_result,
    ) -> None:
        report = serialize_result(minimal_result, minimal_config, tmp_path)
        data = json.loads(report.metadata_path.read_text("utf-8"))
        assert data["run_id"] == minimal_result.metadata.run_id
        assert data["universe_size"] == minimal_result.metadata.universe_size
        # date / datetime coerced to ISO strings.
        assert data["universe_snapshot_date"] == "2024-01-02"
        assert data["started_at"].startswith("2024-04-01")

    def test_metadata_json_preserves_n_trades_counters(
        self, tmp_path: Path, minimal_config, minimal_result,
    ) -> None:
        report = serialize_result(minimal_result, minimal_config, tmp_path)
        data = json.loads(report.metadata_path.read_text("utf-8"))
        assert data["n_trades_total"] == 2
        assert data["n_trades_executed"] == 1
        assert data["n_trades_cancelled"] == 1


class TestSerializeResultConfigYaml:
    def test_config_yaml_is_valid_yaml(
        self, tmp_path: Path, minimal_config, minimal_result,
    ) -> None:
        report = serialize_result(minimal_result, minimal_config, tmp_path)
        data = yaml.safe_load(report.config_path.read_text("utf-8"))
        assert data["start_date"] == "2024-01-02"
        assert data["end_date"] == "2024-03-31"
        assert data["warm_up_years"] == 0
        assert data["log_level"] == "INFO"
        assert data["selection_seed"] == 42

    def test_config_yaml_pydantic_dump_mode_json_coerces_paths(
        self, tmp_path: Path, minimal_config, minimal_result,
    ) -> None:
        """L2 lock: config.model_dump(mode='json') coerces Path → str."""
        report = serialize_result(minimal_result, minimal_config, tmp_path)
        data = yaml.safe_load(report.config_path.read_text("utf-8"))
        # universe_source is a str | Path; with model_dump(mode='json')
        # it serialises as a str.
        assert isinstance(data["universe_source"], str)


class TestSerializeResultSha256:
    def test_sha256_matches_file_content(
        self, tmp_path: Path, minimal_config, minimal_result,
    ) -> None:
        report = serialize_result(minimal_result, minimal_config, tmp_path)
        for path, sha in (
            (report.records_path, report.records_sha256),
            (report.events_path, report.events_sha256),
            (report.metadata_path, report.metadata_sha256),
            (report.config_path, report.config_sha256),
        ):
            expected = hashlib.sha256(path.read_bytes()).hexdigest()
            assert sha == expected


class TestSerializeResultAtomicity:
    def test_no_tmp_files_after_success(
        self, tmp_path: Path, minimal_config, minimal_result,
    ) -> None:
        serialize_result(minimal_result, minimal_config, tmp_path)
        # No `.<name>.tmp` files remain.
        tmps = [p for p in tmp_path.iterdir() if p.name.startswith(".")]
        assert tmps == []

    def test_re_serialize_overwrites_existing(
        self, tmp_path: Path, minimal_config, minimal_result,
    ) -> None:
        # First run.
        first = serialize_result(minimal_result, minimal_config, tmp_path)
        first_records_sha = first.records_sha256

        # Modify metadata for a second result to alter content.
        new_metadata = BacktestMetadata(
            run_id="22222222-2222-4222-8222-222222222222",
            config_hash="b" * 64,
            universe_snapshot_date=date(2024, 1, 2),
            universe_size=5,
            start_date=date(2024, 1, 2),
            end_date=date(2024, 3, 31),
            started_at=minimal_result.metadata.started_at,
            completed_at=minimal_result.metadata.completed_at,
            duration_seconds=20.0,
            n_trades_total=5, n_trades_executed=3,
            n_trades_cancelled=2, n_trades_end_of_backtest=0,
        )
        result_v2 = BacktestResult(
            records=minimal_result.records,
            events=minimal_result.events,
            metadata=new_metadata,
        )
        second = serialize_result(result_v2, minimal_config, tmp_path)
        # records.jsonl is the same content ⇒ same hash; metadata changed.
        assert second.records_sha256 == first_records_sha
        assert second.metadata_sha256 != first.metadata_sha256


# ===========================================================================
# Helpers
# ===========================================================================
class TestJsonDefault:
    def test_datetime_to_isoformat(self) -> None:
        dt = datetime(2024, 1, 2, 12, 0, 0, tzinfo=UTC)
        assert _json_default(dt) == dt.isoformat()

    def test_date_to_isoformat(self) -> None:
        d = date(2024, 1, 2)
        assert _json_default(d) == "2024-01-02"

    def test_path_to_str(self) -> None:
        p = Path("a/b/c.txt")
        assert _json_default(p) == str(p)

    def test_unknown_type_raises_type_error(self) -> None:
        with pytest.raises(TypeError, match="not JSON-serialisable"):
            _json_default(complex(1, 2))


class TestSha256File:
    def test_sha256_matches_hashlib(self, tmp_path: Path) -> None:
        target = tmp_path / "x.bin"
        payload = b"hello world\n" * 10
        target.write_bytes(payload)
        expected = hashlib.sha256(payload).hexdigest()
        assert _sha256_file(target) == expected

    def test_sha256_large_file_chunked_read(self, tmp_path: Path) -> None:
        """Force a multi-chunk read (>64KB) to exercise the chunked loop."""
        target = tmp_path / "large.bin"
        payload = b"x" * (128 * 1024)  # 128KB ⇒ 2 chunks
        target.write_bytes(payload)
        expected = hashlib.sha256(payload).hexdigest()
        assert _sha256_file(target) == expected


# ===========================================================================
# Integration roundtrip — serialize then reload via json/yaml parsers
# ===========================================================================
class TestRoundtripIntegration:
    def test_roundtrip_reload_matches_input(
        self, tmp_path: Path, minimal_config, minimal_result,
    ) -> None:
        report = serialize_result(minimal_result, minimal_config, tmp_path)

        # records.jsonl roundtrip.
        records_lines = report.records_path.read_text("utf-8").splitlines()
        loaded_records = [json.loads(line) for line in records_lines]
        assert len(loaded_records) == len(minimal_result.records)
        assert loaded_records[0]["ticker"] == "AAPL"

        # events.jsonl roundtrip.
        events_lines = report.events_path.read_text("utf-8").splitlines()
        loaded_events = [json.loads(line) for line in events_lines]
        assert len(loaded_events) == len(minimal_result.events)
        assert loaded_events[0]["event_type"] == "ORDER_EXECUTED"

        # metadata.json roundtrip.
        loaded_meta = json.loads(report.metadata_path.read_text("utf-8"))
        assert loaded_meta["run_id"] == minimal_result.metadata.run_id

        # config.yaml roundtrip.
        loaded_cfg = yaml.safe_load(report.config_path.read_text("utf-8"))
        assert loaded_cfg["selection_seed"] == minimal_config.selection_seed


# ===========================================================================
# SerializeReport dataclass sanity (smoke from types.py addition)
# ===========================================================================
class TestSerializeReportDataclass:
    def test_serialize_report_is_frozen(self) -> None:
        report = SerializeReport(
            output_dir=Path("x"), records_path=Path("x/r.jsonl"),
            events_path=Path("x/e.jsonl"), metadata_path=Path("x/m.json"),
            config_path=Path("x/c.yaml"),
            n_records=1, n_events=2, bytes_written=100,
            records_sha256="a", events_sha256="b",
            metadata_sha256="c", config_sha256="d",
        )
        from dataclasses import FrozenInstanceError
        with pytest.raises((FrozenInstanceError, AttributeError)):
            report.n_records = 99  # type: ignore[misc]

    def test_serialize_report_has_slots(self) -> None:
        report = SerializeReport(
            output_dir=Path("x"), records_path=Path("x/r.jsonl"),
            events_path=Path("x/e.jsonl"), metadata_path=Path("x/m.json"),
            config_path=Path("x/c.yaml"),
            n_records=0, n_events=0, bytes_written=0,
            records_sha256="", events_sha256="",
            metadata_sha256="", config_sha256="",
        )
        assert hasattr(report, "__slots__")
