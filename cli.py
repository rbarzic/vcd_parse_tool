#!/usr/bin/env python3
"""Command-line interface for streaming VCD analysis using pyvcd."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Iterable, List, Sequence

from loguru import logger
from rich.console import Console
from rich.table import Table

from vcd.reader import tokenize
from vcd_utils import (
    TimeValue,
    TimeWindow,
    build_target_map,
    find_nth_occurrence,
    normalize_change_value,
    parse_target_value,
    iter_time_values,
    list_signals,
    load_signal_list,
    read_signals,
    read_signals_with_offset,
    read_vcd_metadata,
)

console = Console()


def configure_logging(level: str) -> None:
    logger.remove()
    logger.add(sys.stderr, level=level.upper())


def _print_signal_list(names: Sequence[str], pretty: bool = False) -> None:
    if pretty:
        table = Table(title="Signals", show_lines=False)
        table.add_column("Name", style="cyan", overflow="fold")
        for name in names:
            table.add_row(name)
        console.print(table)
    else:
        for name in names:
            print(name)


def _print_metadata(meta, pretty: bool = False) -> None:
    timescale = (
        f"{meta.timescale.magnitude.value} {meta.timescale.unit.value}"
        if meta.timescale
        else "n/a"
    )
    if pretty:
        table = Table(title="VCD Metadata", show_lines=False)
        table.add_column("Field", style="cyan", no_wrap=True)
        table.add_column("Value", style="green")
        table.add_row("Signals", str(meta.signal_count))
        table.add_row("Timescale", timescale)
        table.add_row("Start time", str(meta.start_time))
        table.add_row("End time", str(meta.end_time))
        console.print(table)
    else:
        print(f"signals\t{meta.signal_count}")
        print(f"timescale\t{timescale}")
        print(f"start_time\t{meta.start_time}")
        print(f"end_time\t{meta.end_time}")


def _print_time_values(events: Iterable[TimeValue], pretty: bool = False) -> None:
    if pretty:
        table = Table(title="Time/Value Pairs", show_lines=False)
        table.add_column("Signal", style="cyan")
        table.add_column("Time", style="yellow", justify="right")
        table.add_column("Value", style="green")
        for event in events:
            table.add_row(event.signal, str(event.time), str(event.value))
        console.print(table)
    else:
        for event in events:
            print(f"{event.signal}\t{event.time}\t{event.value}")


def handle_list(args: argparse.Namespace) -> None:
    logger.debug("Listing signals from {}", args.vcd)
    signals, _, _ = read_signals(args.vcd)
    names = list_signals(signals, args.filter)
    _print_signal_list(names, pretty=args.pretty)


def handle_meta(args: argparse.Namespace) -> None:
    logger.debug("Reading metadata from {}", args.vcd)
    meta = read_vcd_metadata(args.vcd)
    _print_metadata(meta, pretty=args.pretty)


def _collect_signal_names(args: argparse.Namespace) -> List[str]:
    names: List[str] = []
    if args.signals:
        for entry in args.signals:
            parts = [part.strip() for part in entry.split(",") if part.strip()]
            names.extend(parts)
    if args.signals_file:
        names.extend(load_signal_list(args.signals_file))
    if not names:
        raise SystemExit("At least one --signal or --signals-file entry is required")
    return names


def _format_value_for_signal(value, signal_size: int) -> str:
    if signal_size > 1 and isinstance(value, int):
        width = (signal_size + 3) // 4
        return f"0x{value:0{width}x}"
    return str(value)


def _print_time_aligned(events: Iterable[TimeValue], signal_order: Sequence[str], sizes: dict[str, int], pretty: bool) -> None:
    headers = ["time", *signal_order]
    last_values = {name: "" for name in signal_order}
    current_time = None

    if pretty:
        table = Table(show_lines=False)
        for head in headers:
            table.add_column(head, overflow="fold")
    else:
        print("\t".join(headers))

    def emit_row(time_value: int) -> None:
        row = [str(time_value)] + [last_values[name] for name in signal_order]
        if pretty:
            table.add_row(*row)
        else:
            print("\t".join(row))

    for event in events:
        if current_time is None:
            current_time = event.time
        if event.time != current_time:
            emit_row(current_time)
            current_time = event.time
        size = sizes.get(event.signal, 1)
        last_values[event.signal] = _format_value_for_signal(event.value, size)

    if current_time is not None:
        emit_row(current_time)
    if pretty:
        console.print(table)


def handle_extract(args: argparse.Namespace) -> None:
    logger.debug(
        "Extracting values from {} for {} signals (window {}-{})",
        args.vcd,
        len(args.signals or []) + (1 if args.signals_file else 0),
        args.start,
        args.end,
    )
    window = TimeWindow(start=args.start, end=args.end)
    names = _collect_signal_names(args)

    signals, index, _timescale, body_offset = read_signals_with_offset(args.vcd)
    target_map, missing = build_target_map(index, names)
    if missing:
        raise SystemExit(f"Signals not found in VCD: {', '.join(missing)}")

    sizes = {sig.name: sig.size for sig in signals}
    signal_order = list(names)

    with Path(args.vcd).open("rb") as fh:
        fh.seek(body_offset)
        events = iter_time_values(tokenize(fh), target_map, window)
        _print_time_aligned(events, signal_order, sizes, pretty=args.pretty)


def handle_find(args: argparse.Namespace) -> None:
    if args.occurrence < 1:
        raise SystemExit("--occurrence must be >= 1")

    signal_names = [part.strip() for part in args.signal.split(",") if part.strip()]
    if len(signal_names) != 1:
        raise SystemExit("Provide exactly one signal for find (no comma-separated lists).")
    signal_name = signal_names[0]

    window = TimeWindow(start=args.start, end=args.end)
    try:
        parsed_value = parse_target_value(args.value)
        event, size_bits = find_nth_occurrence(
            args.vcd, signal_name, parsed_value, occurrence=args.occurrence, window=window
        )
    except KeyError as exc:
        raise SystemExit(str(exc)) from exc
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc

    if event is None:
        raise SystemExit("No matching occurrence found in the specified window.")

    formatted_value = _format_value_for_signal(event.value, size_bits)
    headers = ["time", signal_name]
    row = [str(event.time), formatted_value]
    if args.pretty:
        table = Table(show_lines=False)
        for head in headers:
            table.add_column(head, overflow="fold")
        table.add_row(*row)
        console.print(table)
    else:
        print("\t".join(headers))
        print("\t".join(row))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Stream VCD files with pyvcd; each subcommand takes a VCD filepath as its first argument.",
        epilog=(
            "Examples:\n"
            "  python cli.py list examples/simple_counter.vcd\n"
            "  python cli.py meta examples/simple_counter.vcd\n"
            "  python cli.py extract examples/simple_counter.vcd --signal 'tb.U_CHIP.counter[7:0]' --start 0 --end 500000"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        help="Logging level (e.g. INFO, DEBUG, WARNING).",
    )
    parser.add_argument(
        "--pretty",
        action="store_true",
        help="Render outputs as Rich tables instead of plain tab-separated text.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    list_parser = subparsers.add_parser(
        "list",
        help="List signals declared in a VCD header.",
        description="List all signals found in the provided VCD file.",
    )
    list_parser.add_argument("vcd", type=Path, metavar="VCD", help="Path to the VCD file to inspect.")
    list_parser.add_argument("--filter", help="Substring filter applied to signal names.")
    list_parser.set_defaults(func=handle_list)

    meta_parser = subparsers.add_parser(
        "meta",
        help="Show start/end time, timescale, and signal count for a VCD.",
        description="Print basic metadata for the given VCD file.",
    )
    meta_parser.add_argument("vcd", type=Path, metavar="VCD", help="Path to the VCD file to inspect.")
    meta_parser.set_defaults(func=handle_meta)

    extract_parser = subparsers.add_parser(
        "extract",
        help="Extract (time, value) pairs for specific signals.",
        description="Stream selected signals from a VCD file; emits time/value pairs within an optional window.",
    )
    extract_parser.add_argument("vcd", type=Path, metavar="VCD", help="Path to the VCD file to read.")
    extract_parser.add_argument(
        "--signal",
        dest="signals",
        action="append",
        help="Signal name to extract (repeatable).",
        default=[],
    )
    extract_parser.add_argument(
        "--signals-file",
        type=Path,
        help="Text file with one signal name per line.",
    )
    extract_parser.add_argument("--start", type=int, help="Start time (inclusive).")
    extract_parser.add_argument("--end", type=int, help="End time (inclusive).")
    extract_parser.set_defaults(func=handle_extract)

    find_parser = subparsers.add_parser(
        "find",
        help="Find the Nth time a signal reaches a given value.",
        description="Locate the Nth occurrence of a signal equaling a target value within an optional time window.",
    )
    find_parser.add_argument("vcd", type=Path, metavar="VCD", help="Path to the VCD file to read.")
    find_parser.add_argument("--signal", required=True, help="Signal to watch (quote or escape bracketed bus names).")
    find_parser.add_argument("--value", required=True, help="Target value to match (digits or 'z').")
    find_parser.add_argument(
        "--occurrence",
        "--occurence",
        dest="occurrence",
        type=int,
        default=1,
        help="Which occurrence to return (default: 1).",
    )
    find_parser.add_argument("--start", type=int, help="Start time (inclusive).")
    find_parser.add_argument("--end", type=int, help="End time (inclusive).")
    find_parser.set_defaults(func=handle_find)

    return parser


def main(argv: Sequence[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    configure_logging(args.log_level)
    args.func(args)


if __name__ == "__main__":
    main()
