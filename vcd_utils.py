"""Functional helpers for streaming VCD analysis with pyvcd."""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Sequence, Tuple, Union

from vcd.common import VarType
from vcd.reader import (
    Token,
    TokenKind,
    Timescale,
    VarDecl,
    tokenize,
)


ChangeValue = Union[int, float, str]


def normalize_change_value(value: ChangeValue) -> str:
    """Normalize change values for comparison."""
    if isinstance(value, int):
        return str(value)
    return str(value).lower()


def parse_target_value(raw: str) -> Union[int, str]:
    """Parse user-supplied value (decimal, 0x hex, or literal digits/z)."""
    text = raw.strip().lower()
    if text.startswith("0x"):
        try:
            return int(text, 16)
        except ValueError:
            pass
    if text.isdigit():
        return int(text, 10)
    # fall back to string (could be z, x, etc.)
    return text


@dataclass(frozen=True)
class Signal:
    """Describe a signal found in the VCD header."""

    name: str
    id_code: str
    size: int
    type_: VarType
    scope: Tuple[str, ...]


@dataclass(frozen=True)
class SignalIndex:
    """Index signals for quick lookup by name or id_code."""

    by_id: Dict[str, Tuple[Signal, ...]]
    by_name: Dict[str, Signal]

    @classmethod
    def build(cls, signals: Sequence[Signal]) -> "SignalIndex":
        by_id: Dict[str, List[Signal]] = {}
        by_name: Dict[str, Signal] = {}
        for sig in signals:
            by_id.setdefault(sig.id_code, []).append(sig)
            if sig.name in by_name:
                raise ValueError(f"Duplicate signal name detected: {sig.name}")
            by_name[sig.name] = sig
        return cls(
            by_id={k: tuple(v) for k, v in by_id.items()},
            by_name=by_name,
        )


@dataclass(frozen=True)
class VcdMeta:
    """Basic metadata derived from a VCD file."""

    timescale: Optional[Timescale]
    signal_count: int
    start_time: int
    end_time: int


@dataclass(frozen=True)
class TimeWindow:
    start: Optional[int] = None
    end: Optional[int] = None

    def contains(self, time: int) -> bool:
        if self.start is not None and time < self.start:
            return False
        if self.end is not None and time > self.end:
            return False
        return True


@dataclass(frozen=True)
class TimeValue:
    signal: str
    time: int
    value: ChangeValue


CHANGE_KINDS = {
    TokenKind.CHANGE_SCALAR,
    TokenKind.CHANGE_VECTOR,
    TokenKind.CHANGE_REAL,
    TokenKind.CHANGE_STRING,
}


def tokenize_file(path: Union[str, Path]) -> Iterator[Token]:
    """Stream tokens from a VCD file."""
    with Path(path).open("rb") as fh:
        yield from tokenize(fh)


def _resolve_full_name(scope: Sequence[str], var: VarDecl) -> str:
    bit_index = var.bit_index
    if bit_index is None:
        ref = var.reference
    elif isinstance(bit_index, tuple):
        ref = f"{var.reference}[{bit_index[0]}:{bit_index[1]}]"
    else:
        ref = f"{var.reference}[{bit_index}]"
    return ".".join([*scope, ref])


def parse_header(tokens: Iterator[Token]) -> Tuple[List[Signal], Optional[Timescale]]:
    """Parse header declarations into signal definitions and timescale.

    Consumes tokens up to and including ENDDEFINITIONS; the iterator
    continues after the header for further streaming use.
    """
    scope: List[str] = []
    signals: List[Signal] = []
    timescale: Optional[Timescale] = None

    for token in tokens:
        if token.kind is TokenKind.SCOPE:
            scope.append(token.scope.ident)
        elif token.kind is TokenKind.UPSCOPE:
            if scope:
                scope.pop()
        elif token.kind is TokenKind.TIMESCALE:
            timescale = token.timescale
        elif token.kind is TokenKind.VAR:
            var = token.var
            signals.append(
                Signal(
                    name=_resolve_full_name(scope, var),
                    id_code=var.id_code,
                    size=var.size,
                    type_=var.type_,
                    scope=tuple(scope),
                )
            )
        elif token.kind is TokenKind.ENDDEFINITIONS:
            break

    return signals, timescale


def list_signals(signals: Sequence[Signal], name_filter: Optional[str] = None) -> List[str]:
    """Return signal names, optionally filtered by substring."""
    names = [sig.name for sig in signals]
    if name_filter:
        names = [name for name in names if name_filter in name]
    return names


def compute_time_bounds(tokens: Iterator[Token]) -> Tuple[int, int]:
    """Compute earliest and latest timestamps from a token stream."""
    current_time = 0
    start_time: Optional[int] = None
    end_time: Optional[int] = None

    for token in tokens:
        if token.kind is TokenKind.CHANGE_TIME:
            current_time = token.time_change
            if start_time is None:
                start_time = current_time
            end_time = current_time
        elif token.kind in CHANGE_KINDS:
            if start_time is None:
                start_time = current_time
            end_time = current_time

    if start_time is None:
        start_time = 0
    if end_time is None:
        end_time = start_time
    return start_time, end_time


def read_vcd_metadata(path: Union[str, Path]) -> VcdMeta:
    """Read signals and time bounds from a VCD file."""
    signals, _, timescale, body_offset = read_signals_with_offset(path)
    with Path(path).open("rb") as fh:
        fh.seek(body_offset)
        start, end = compute_time_bounds(tokenize(fh))
    return VcdMeta(
        timescale=timescale,
        signal_count=len(signals),
        start_time=start,
        end_time=end,
    )


def load_signal_list(path: Union[str, Path]) -> List[str]:
    """Load signal names from a text file."""
    content = Path(path).read_text()
    return [line.strip() for line in content.splitlines() if line.strip()]


def _extract_change_id_and_value(token: Token) -> Tuple[str, ChangeValue]:
    if token.kind is TokenKind.CHANGE_SCALAR:
        change = token.scalar_change
        return change.id_code, change.value
    if token.kind is TokenKind.CHANGE_VECTOR:
        change = token.vector_change
        return change.id_code, change.value
    if token.kind is TokenKind.CHANGE_REAL:
        change = token.real_change
        return change.id_code, change.value
    if token.kind is TokenKind.CHANGE_STRING:
        change = token.string_change
        return change.id_code, change.value
    raise ValueError(f"Unsupported token kind for change extraction: {token.kind}")


def _select_target_map(
    index: SignalIndex, targets: Sequence[str]
) -> Tuple[Dict[str, Tuple[str, ...]], List[str]]:
    missing: List[str] = []
    mapping: Dict[str, List[str]] = {}
    for name in targets:
        sig = index.by_name.get(name)
        if sig is None:
            missing.append(name)
            continue
        mapping.setdefault(sig.id_code, []).append(sig.name)
    return {k: tuple(v) for k, v in mapping.items()}, missing


def iter_time_values(
    tokens: Iterator[Token],
    target_map: Dict[str, Tuple[str, ...]],
    window: Optional[TimeWindow] = None,
) -> Iterator[TimeValue]:
    """Yield (time, value) pairs for target signals from a token stream."""
    current_time = 0
    window = window or TimeWindow()

    for token in tokens:
        if token.kind is TokenKind.CHANGE_TIME:
            current_time = token.time_change
            if window.end is not None and current_time > window.end:
                break
        elif token.kind in CHANGE_KINDS:
            id_code, value = _extract_change_id_and_value(token)
            target_names = target_map.get(id_code)
            if not target_names:
                continue
            if not window.contains(current_time):
                if window.end is not None and current_time > window.end:
                    break
                continue
            for name in target_names:
                yield TimeValue(signal=name, time=current_time, value=value)


def read_signals(path: Union[str, Path]) -> Tuple[List[Signal], SignalIndex, Optional[Timescale]]:
    """Read and index signals from a VCD file header."""
    signals, index, timescale, _ = read_signals_with_offset(path)
    return signals, index, timescale


def extract_time_values_from_file(
    path: Union[str, Path],
    targets: Sequence[str],
    window: Optional[TimeWindow] = None,
) -> Iterator[TimeValue]:
    """Stream time-value pairs for requested signals from a VCD file."""
    signals, index, _timescale, body_offset = read_signals_with_offset(path)
    target_map, missing = _select_target_map(index, targets)
    if missing:
        missing_list = ", ".join(missing)
        raise KeyError(f"Signals not found in VCD: {missing_list}")

    with Path(path).open("rb") as fh:
        fh.seek(body_offset)
        yield from iter_time_values(tokenize(fh), target_map, window)


def _read_header_bytes(path: Union[str, Path]) -> Tuple[bytes, int]:
    """Read raw header bytes and return offset where the body begins."""
    header_lines: List[bytes] = []
    with Path(path).open("rb") as fh:
        for line in fh:
            header_lines.append(line)
            if b"$enddefinitions" in line:
                break
        else:
            raise ValueError("Missing $enddefinitions marker in VCD file.")
        body_offset = fh.tell()
    return b"".join(header_lines), body_offset


def _sanitize_header(header_bytes: bytes) -> bytes:
    """Relax header to tolerate scope names with special characters by escaping them."""
    text = header_bytes.decode("ascii", errors="ignore")
    sanitized: List[str] = []

    def needs_escape(ident: str) -> bool:
        if ident.startswith("\\"):
            return False
        if not ident:
            return False
        allowed_ident_chars = set(
            "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_$()."
        )
        starts_ok = ident[0].isalpha() or ident[0] == "_"
        if not starts_ok:
            return True
        return any(ch not in allowed_ident_chars for ch in ident)

    for line in text.splitlines(keepends=True):
        stripped = line.lstrip()
        if stripped.startswith("$scope "):
            parts = stripped.split()
            if len(parts) >= 4 and parts[0] == "$scope":
                ident = parts[2]
                if needs_escape(ident):
                    ident = ident if ident.startswith("\\") else "\\" + ident
                parts[2] = ident
                newline = "\n" if line.endswith("\n") else ""
                prefix_len = len(line) - len(stripped)
                prefix = line[:prefix_len]
                line = prefix + " ".join(parts[:4]) + newline
        sanitized.append(line)
    return "".join(sanitized).encode("ascii")


def read_signals_with_offset(
    path: Union[str, Path]
) -> Tuple[List[Signal], SignalIndex, Optional[Timescale], int]:
    """Parse header signals and provide file offset to start streaming data."""
    header_bytes, body_offset = _read_header_bytes(path)
    sanitized_header = _sanitize_header(header_bytes)
    tokens = tokenize(BytesIO(sanitized_header))
    signals, timescale = parse_header(tokens)
    index = SignalIndex.build(signals)
    return signals, index, timescale, body_offset


def build_target_map(index: SignalIndex, targets: Sequence[str]) -> Tuple[Dict[str, Tuple[str, ...]], List[str]]:
    """Public wrapper to map signal names to id_codes for extraction."""
    return _select_target_map(index, targets)


def find_nth_occurrence(
    path: Union[str, Path],
    signal: str,
    target_value: str,
    occurrence: int = 1,
    window: Optional[TimeWindow] = None,
) -> Tuple[Optional[TimeValue], int]:
    """Find the Nth occurrence of a signal reaching a target value.

    Returns a tuple of (TimeValue | None, signal_size_bits).
    """
    if occurrence < 1:
        raise ValueError("occurrence must be >= 1")

    signals, index, _timescale, body_offset = read_signals_with_offset(path)
    size_map = {sig.name: sig.size for sig in signals}
    target_map, missing = build_target_map(index, [signal])
    if missing:
        raise KeyError(f"Signal not found in VCD: {missing[0]}")

    normalized_target = normalize_change_value(target_value)
    count = 0
    result: Optional[TimeValue] = None

    with Path(path).open("rb") as fh:
        fh.seek(body_offset)
        for event in iter_time_values(tokenize(fh), target_map, window):
            if normalize_change_value(event.value) == normalized_target:
                count += 1
                if count == occurrence:
                    result = event
                    break

    return result, size_map.get(signal, 1)
