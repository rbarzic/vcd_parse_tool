# Usage: pyvcd capability CLI

## Setup
- Install runtime deps: `pip install -r requirements.txt`
- For tests/dev: `pip install -r requirements-dev.txt`
- Run from repo root: `python cli.py ...`

## Commands (plain output by default)
- List signals: `python cli.py list examples/simple_counter.vcd`
  - Filter by substring: `python cli.py list examples/simple_counter.vcd --filter clk`
- Metadata: `python cli.py meta examples/simple_counter.vcd`
- Extract time/value pairs (time-aligned table):
  - Single signal: `python cli.py extract examples/simple_counter.vcd --signal 'tb.U_CHIP.counter[7:0]'`
  - Multiple signals: repeat `--signal` or use a comma-separated list: `--signal sig_a,sig_b`
  - File-based list: one per line via `--signals-file signals.txt`
  - Time window: `--start 500000 --end 1500000`

## Options
- Logging: `--log-level DEBUG|INFO|WARNING|ERROR`
- Signals file: plain text, one signal per line; empty/comment lines ignored.
- Formatting: plain text by default; add `--pretty` for Rich tables.
- Output: plain output is tab-separated and suitable for piping; add `> out.txt` to save.
- Bus values are rendered in hexadecimal (width padded to signal size).

## Notes
- Processing streams VCD tokens; it does not load the full file into memory.
- Signals must match header names exactly (e.g., `tb.U_CHIP.counter[7:0]`).
- For large files, prefer narrow filters and time windows to minimize work.
