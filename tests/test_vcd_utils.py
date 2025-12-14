import sys
from pathlib import Path

# Make project root importable when running tests from within tests/ directly.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest
from vcd.reader import tokenize

import vcd_utils as vu


pytest.importorskip("vcd")

VCD_PATH = Path(__file__).parent.parent / "examples" / "simple_counter.vcd"


def test_parse_header_counts_signals_and_timescale() -> None:
    with VCD_PATH.open("rb") as fh:
        tokens = tokenize(fh)
        signals, timescale = vu.parse_header(tokens)
    assert len(signals) == 19
    assert timescale is not None
    assert timescale.magnitude.value == 1
    assert timescale.unit.value == "ps"


def test_list_signals_filtering() -> None:
    with VCD_PATH.open("rb") as fh:
        tokens = tokenize(fh)
        signals, _ = vu.parse_header(tokens)
    clk_names = vu.list_signals(signals, "clk")
    assert set(clk_names) == {
        "tb.clk",
        "tb.U_CHIP.clk",
        "tb.U_CLK_GEN.clk",
        "tb.U_RESET_GEN.clk",
    }


def test_metadata_bounds() -> None:
    meta = vu.read_vcd_metadata(VCD_PATH)
    assert meta.signal_count == 19
    assert meta.start_time == 0
    assert meta.end_time == 4_450_000


def test_extract_time_values_respects_window() -> None:
    window = vu.TimeWindow(end=550_000)
    events = list(
        vu.extract_time_values_from_file(
            VCD_PATH, ["tb.U_CHIP.counter[7:0]"], window
        )
    )
    assert [(e.time, e.value) for e in events] == [
        (0, 0),
        (250_000, 1),
        (350_000, 2),
        (450_000, 3),
        (550_000, 4),
    ]


def test_parses_scopes_with_special_characters() -> None:
    big_vcd = Path(__file__).parent.parent / "examples" / "printf_test.vcd"
    signals, _, _ = vu.read_signals(big_vcd)
    names = vu.list_signals(signals, "$ivl_for_loop0")
    assert any("$ivl_for_loop0" in name for name in names)


def test_find_nth_occurrence_scalar_and_vector() -> None:
    event, size = vu.find_nth_occurrence(VCD_PATH, "tb.clk", "1", occurrence=1)
    assert event is not None
    assert event.time == 50_000
    assert size == 1

    window = vu.TimeWindow(end=600_000)
    event, size = vu.find_nth_occurrence(
        VCD_PATH, "tb.U_CHIP.counter[7:0]", "3", window=window
    )
    assert event is not None
    assert event.time == 450_000
    assert size == 8
