# Plan: pyvcd Capability Evaluator CLI

## Objectives
- Build a Python CLI that evaluates and showcases `pyvcd` for debugging and analysis of simulation results (coverage, property checks).
- Provide VCD utilities: list signals (with filters or GTKW selection), find start/end times, extract (time, value) pairs for signals with optional time windows and signal lists from files.
- Keep performance central: avoid loading full VCDs, stream where possible, and keep memory predictable.

## Constraints and Principles
- Favor functional style: pure functions on data structures, immutable where practical, clear type hints.
- Separate I/O and logic: file → data structure → processing → data structure → file/console.
- Modules to use: `pyvcd`, `argparse`, `loguru`, `typing`, `rich`. Avoid extra deps.
- Handle large VCDs efficiently; avoid whole-file decoding.

## Deliverables
- `main.py` (or `cli.py`): argparse-driven CLI with subcommands for listing, metadata, extraction.
- `vcd_utils.py`: pure helpers for streaming VCD reads, filters, time-window slicing.
- `gtkw.py` (optional helper): parse `.gtkw` to extract signal lists.
- `tests/` or lightweight scripts using `examples/simple_counter.vcd` et al. to validate functionality.
- Documentation in `README.md` or `USAGE.md` describing commands and examples.

## Research Tasks
- Review `pyvcd` API for streaming iteration (e.g., `VCDReader`, `ValueChangeIterator`) and time range handling.
- Inspect sample files in `examples/` to understand signal naming and depth; note file sizes for performance baselines.
- Confirm GTKW format essentials for signal extraction; scope minimal parser if needed.

## Functional Architecture
- Data structures (typed):
  - `SignalRef` (name/path string), `TimeValue` (time: int, value: str), `TimeWindow` (start: Optional[int], end: Optional[int]).
  - `VcdMeta` (start_time, end_time, signal_count, timescale).
- Pure functions (logic-only):
  - `list_signals(reader, filter_fn) -> list[str]`
  - `compute_meta(reader) -> VcdMeta`
  - `iter_time_values(reader, signals, window) -> Iterator[TimeValue]`
  - `load_signal_list(path) -> list[str]`
  - `load_gtkw_signals(path) -> list[str]` (optional)
- I/O wrappers:
  - Open file handles, parse args, route to logic, serialize to stdout/file with `rich` formatting.

## CLI Design (argparse)
- Subcommands:
  - `list`: list signals; options `--filter PATTERN`, `--gtkw FILE`, `--signals-file FILE`.
  - `meta`: print start/end time, timescale, signal count.
  - `extract`: output (time, value) pairs; options `--signal SIG` (repeatable) or `--signals-file/--gtkw`, `--start`, `--end`, `--output FILE` (defaults stdout), `--format plain|rich`.
- Global flags: `--log-level`, `--quiet`, `--version`.
- Use `rich` for pretty tables where appropriate; fall back to plain for piping.

## Performance Considerations
- Use streaming iteration from `pyvcd`; avoid building full waveform dicts.
- Short-circuit parsing when end time/window exceeded.
- Allow early signal filtering to minimize work.
- Benchmark on `examples/gpio_test.vcd` or larger sample; log elapsed time if `--verbose`.

## Error Handling and Logging
- Validate requested signals exist; warn if missing.
- Clear messages for unreadable files, malformed GTKW, empty results.
- Use `loguru` for structured logging with configurable level.

## Testing and Validation
- Smoke tests/scripts:
  - `meta` on `examples/simple_counter.vcd` returns correct start/end.
  - `list` finds expected signals (e.g., `dut.clk`, `dut.counter`).
  - `extract` for a signal within a window matches known values.
- Add regression test stubs (pytest or simple assertions) focusing on pure functions.
- Note performance checks (manual timing) on larger VCDs.

## Milestones
1) Research `pyvcd` streaming APIs and sample VCD structure.
2) Define data models/types; scaffold `vcd_utils.py` with pure logic.
3) Implement CLI entry with subcommands wired to pure functions.
4) Add GTKW/signal-file support and rich/plain outputs.
5) Validate with example VCDs; capture findings in docs and TODOs.
