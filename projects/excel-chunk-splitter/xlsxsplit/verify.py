"""Post-split verification for xlsxsplit.

verify_output() re-reads the source workbook and every generated chunk and
compares them row by row, cell by cell, in order:

  - chunk file size and SHA-256 match split-report.json and the size cap
  - every chunk opens as a workbook
  - header rows are repeated correctly in every part
  - every data row from the source appears exactly once, in the same order,
    with equal cell values (values mode follows that mode's documented
    conversions, e.g. dates kept as dates, cached formula values)
  - no chunk contains extra rows and no source rows are left over

Formatting mode verification compares cell values and formula text; it does
not attempt to verify visual styling.

A full verification reads the source and all output chunks a second time, so
it roughly doubles total processing time for large workbooks.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import math
import time
from dataclasses import dataclass, field
from pathlib import Path

from .core import SplitCancelled, SplitError, _check_cancel, _emit

_MAX_ISSUES = 50
_SENTINEL = object()
_EXCEL_EPOCH = _dt.datetime(1899, 12, 30)
# One millisecond expressed in Excel day units; absorbs float rounding when
# dates/times are stored as serial numbers.
_DATE_TOLERANCE_DAYS = 0.001 / 86400.0


def _sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


@dataclass
class VerificationResult:
    passed: bool = False
    mode: str = ""
    chunks_checked: int = 0
    sheets_checked: int = 0
    rows_compared: int = 0
    issues: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    elapsed_seconds: float = 0.0
    checked_utc: str = ""
    issue_count: int = 0

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "mode": self.mode,
            "chunks_checked": self.chunks_checked,
            "sheets_checked": self.sheets_checked,
            "rows_compared": self.rows_compared,
            "issue_count": self.issue_count,
            "issues": self.issues,
            "warnings": self.warnings,
            "elapsed_seconds": round(self.elapsed_seconds, 3),
            "checked_utc": self.checked_utc,
        }


def _trim(row) -> list:
    values = list(row) if row is not None else []
    while values and values[-1] is None:
        values.pop()
    return values


def _to_serial(value):
    """Convert date/time-like values to Excel serial float, or None."""
    if isinstance(value, _dt.datetime):
        if value.tzinfo is not None:
            value = value.replace(tzinfo=None)
        delta = value - _EXCEL_EPOCH
        return delta.days + (delta.seconds + delta.microseconds / 1_000_000) / 86400.0
    if isinstance(value, _dt.date):
        return _to_serial(_dt.datetime(value.year, value.month, value.day))
    if isinstance(value, _dt.time):
        if value.tzinfo is not None:
            value = value.replace(tzinfo=None)
        return (value.hour * 3600 + value.minute * 60 + value.second
                + value.microsecond / 1_000_000) / 86400.0
    if isinstance(value, _dt.timedelta):
        return value.total_seconds() / 86400.0
    return None


def _values_equal(a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    # bool is a subclass of int: require both sides to be bool.
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        if isinstance(a, float) and math.isnan(a):
            return isinstance(b, float) and math.isnan(b)
        if isinstance(b, float) and math.isnan(b):
            return False
        return a == b
    if isinstance(a, float) and isinstance(b, str):
        if math.isnan(a):
            return b == "NaN"
        if math.isinf(a):
            return b == ("Infinity" if a > 0 else "-Infinity")
        return False
    if isinstance(a, str) and isinstance(b, float):
        return _values_equal(b, a)
    sa, sb = _to_serial(a), _to_serial(b)
    if sa is not None and sb is not None:
        return abs(sa - sb) <= _DATE_TOLERANCE_DAYS
    return a == b


def _rows_equal(source_row, chunk_row) -> bool:
    a = _trim(source_row)
    b = _trim(chunk_row)
    if len(a) != len(b):
        return False
    return all(_values_equal(x, y) for x, y in zip(a, b))


def _first_difference(source_row, chunk_row):
    a = _trim(source_row)
    b = _trim(chunk_row)
    for i in range(max(len(a), len(b))):
        x = a[i] if i < len(a) else None
        y = b[i] if i < len(b) else None
        if not _values_equal(x, y):
            return i + 1, x, y
    return None


def _add_issue(result: VerificationResult, message: str) -> None:
    result.issue_count += 1
    if len(result.issues) < _MAX_ISSUES:
        result.issues.append(message)


def verify_output(input_path, output_dir=None, report: dict | None = None,
                  progress=None, cancel_event=None) -> VerificationResult:
    """Verify an existing split output against its source workbook.

    output_dir must contain split-report.json (unless report is supplied).
    Returns a VerificationResult; raises SplitError if the report or input
    cannot be read.
    """
    started = time.monotonic()
    in_path = Path(input_path).expanduser()
    if not in_path.is_file():
        raise SplitError(f"Input file does not exist: {in_path}")
    out_path = Path(output_dir).expanduser() if output_dir else None

    if report is None:
        if out_path is None:
            raise SplitError("Output folder is required to locate split-report.json.")
        report_file = out_path / "split-report.json"
        if not report_file.is_file():
            raise SplitError(f"split-report.json not found in {out_path}")
        try:
            report = json.loads(report_file.read_text(encoding="utf-8"))
        except Exception as exc:
            raise SplitError(f"Could not read split-report.json: {exc}") from exc

    mode = report.get("mode", "values")
    header_rows = int(report.get("header_rows", 0))
    chunk_size_bytes = int(report.get("chunk_size_bytes", 0))
    chunks = report.get("chunks", [])

    result = VerificationResult(mode=mode)
    _emit(progress, phase="verify", message="Verifying output against source...")

    # --- File-level checks -------------------------------------------------
    parts_by_sheet: dict[str, list] = {}
    seen_parts: dict[str, set] = {}
    total_reported_rows = 0
    for chunk_idx, rec in enumerate(chunks):
        filename = rec.get("filename", "")
        chunk_path = (out_path / filename) if out_path else Path(rec.get("path", ""))
        if not chunk_path.is_file():
            _add_issue(result, f"Chunk file missing: {filename}")
            continue
        actual_bytes = chunk_path.stat().st_size
        if actual_bytes != rec.get("bytes"):
            _add_issue(
                result,
                f"{filename}: size on disk {actual_bytes} differs from report {rec.get('bytes')}",
            )
        if chunk_size_bytes and actual_bytes > chunk_size_bytes:
            _add_issue(
                result,
                f"{filename}: {actual_bytes} bytes exceeds the cap {chunk_size_bytes}",
            )
        actual_sha = _sha256(chunk_path)
        if actual_sha != rec.get("sha256"):
            _add_issue(result, f"{filename}: SHA-256 differs from split-report.json")
        for sheet_pos, srec in enumerate(rec.get("sheets", [])):
            source_title = srec.get("source_sheet")
            part = srec.get("part", 1)
            key = (source_title, part)
            seen = seen_parts.setdefault(source_title, set())
            if part in seen:
                _add_issue(result, f"Duplicate part {part} reported for sheet {source_title!r}")
            seen.add(part)
            parts_by_sheet.setdefault(source_title, []).append({
                "chunk_idx": chunk_idx,
                "chunk_path": chunk_path,
                "filename": filename,
                "sheet_pos": sheet_pos,
                "part": part,
                "header_rows": int(srec.get("header_rows", 0)),
                "data_rows": int(srec.get("data_rows", 0)),
                "source_first_row": srec.get("source_first_row"),
                "source_last_row": srec.get("source_last_row"),
            })
            total_reported_rows += int(srec.get("data_rows", 0))
        result.chunks_checked += 1

    if total_reported_rows != report.get("total_data_rows"):
        _add_issue(
            result,
            f"Sum of chunk data_rows ({total_reported_rows}) differs from "
            f"report total_data_rows ({report.get('total_data_rows')})",
        )

    # --- Row-by-row comparison --------------------------------------------
    from openpyxl import load_workbook

    data_only_source = (mode == "values")
    src_wb = None
    open_chunks: dict[int, object] = {}
    try:
        try:
            src_wb = load_workbook(in_path, read_only=True, data_only=data_only_source)
        except Exception as exc:
            raise SplitError(f"Could not open source workbook for verification: {exc}") from exc

        source_titles = []
        for s_idx, ws in enumerate(src_wb.worksheets, start=1):
            _check_cancel(cancel_event)
            title = ws.title
            source_titles.append(title)
            _emit(progress, phase="verify", sheet=title, sheet_index=s_idx,
                  sheet_count=len(src_wb.worksheets), rows=result.rows_compared)
            parts = parts_by_sheet.get(title)
            if not parts:
                _add_issue(result, f"Source sheet {title!r} has no chunk parts in the report")
                continue
            result.sheets_checked += 1
            # Parts must be sequential 1..N in report order.
            for expected_no, p in enumerate(parts, start=1):
                if p["part"] != expected_no:
                    _add_issue(
                        result,
                        f"Sheet {title!r}: expected part {expected_no}, report has {p['part']}",
                    )

            rows_iter = ws.iter_rows(values_only=True)
            source_headers = []
            for _ in range(header_rows):
                try:
                    source_headers.append(next(rows_iter))
                except StopIteration:
                    break

            next_source_row_no = len(source_headers) + 1
            data_iter = rows_iter
            source_rows_seen = 0

            for part in parts:
                _check_cancel(cancel_event)
                if part["header_rows"] != len(source_headers):
                    _add_issue(
                        result,
                        f"{part['filename']}: sheet {title!r} reports "
                        f"{part['header_rows']} header row(s); source has "
                        f"{len(source_headers)}",
                    )

                # Open chunk workbook lazily (kept open until the end).
                if part["chunk_idx"] not in open_chunks:
                    try:
                        open_chunks[part["chunk_idx"]] = load_workbook(
                            part["chunk_path"], read_only=True, data_only=False
                        )
                    except Exception as exc:
                        _add_issue(
                            result,
                            f"{part['filename']}: could not be opened: {exc}",
                        )
                        open_chunks[part["chunk_idx"]] = None
                cwb = open_chunks[part["chunk_idx"]]
                if cwb is None:
                    continue
                if part["sheet_pos"] >= len(cwb.worksheets):
                    _add_issue(
                        result,
                        f"{part['filename']}: missing worksheet #{part['sheet_pos'] + 1}",
                    )
                    continue
                cws = cwb.worksheets[part["sheet_pos"]]
                chunk_iter = cws.iter_rows(values_only=True)

                # Header rows.
                for h_idx, src_header in enumerate(source_headers):
                    crow = next(chunk_iter, _SENTINEL)
                    if crow is _SENTINEL:
                        _add_issue(
                            result,
                            f"{part['filename']}: sheet {title!r} ended before header row "
                            f"{h_idx + 1}",
                        )
                        break
                    if not _rows_equal(src_header, crow):
                        _add_issue(
                            result,
                            f"{part['filename']}: header row {h_idx + 1} of sheet "
                            f"{title!r} differs from the source",
                        )

                # Report row-range fields.
                if part["data_rows"] > 0:
                    expected_first = next_source_row_no
                    expected_last = expected_first + part["data_rows"] - 1
                    if part["source_first_row"] != expected_first or \
                            part["source_last_row"] != expected_last:
                        _add_issue(
                            result,
                            f"{part['filename']}: sheet {title!r} claims source rows "
                            f"{part['source_first_row']}-{part['source_last_row']}, "
                            f"expected {expected_first}-{expected_last}",
                        )
                elif part["source_first_row"] is not None:
                    _add_issue(
                        result,
                        f"{part['filename']}: sheet {title!r} has 0 data rows but a "
                        "source row range in the report",
                    )

                # Data rows.
                for k in range(part["data_rows"]):
                    _check_cancel(cancel_event)
                    src_row = next(data_iter, _SENTINEL)
                    if src_row is _SENTINEL:
                        _add_issue(
                            result,
                            f"{part['filename']}: sheet {title!r} claims {part['data_rows']} "
                            f"data rows but the source ended early (row {next_source_row_no})",
                        )
                        break
                    crow = next(chunk_iter, _SENTINEL)
                    if crow is _SENTINEL:
                        _add_issue(
                            result,
                            f"{part['filename']}: sheet {title!r} ended at data row "
                            f"{k + 1} of {part['data_rows']} (source row {next_source_row_no})",
                        )
                        source_rows_seen += 1
                        next_source_row_no += 1
                        continue
                    if not _rows_equal(src_row, crow):
                        diff = _first_difference(src_row, crow)
                        col, sv, cv = diff if diff else (0, None, None)
                        _add_issue(
                            result,
                            f"{part['filename']}: sheet {title!r} source row "
                            f"{next_source_row_no} differs at column {col} "
                            f"(source={sv!r}, chunk={cv!r})",
                        )
                    result.rows_compared += 1
                    source_rows_seen += 1
                    next_source_row_no += 1

                # No extra rows allowed in this chunk sheet.
                extra = next(chunk_iter, _SENTINEL)
                if extra is not _SENTINEL and _trim(extra):
                    _add_issue(
                        result,
                        f"{part['filename']}: sheet {title!r} has unexpected extra data "
                        "after the reported rows",
                    )

                if result.rows_compared and result.rows_compared % 100000 == 0:
                    _emit(progress, phase="verify", sheet=title, sheet_index=s_idx,
                          sheet_count=len(src_wb.worksheets), rows=result.rows_compared)

            # Any leftover source rows are unaccounted for.
            leftover = 0
            for _row in data_iter:
                leftover += 1
            if leftover:
                _add_issue(
                    result,
                    f"Source sheet {title!r} has {leftover} data row(s) not present in any "
                    f"chunk (starting at source row {next_source_row_no})",
                )
            if source_rows_seen != sum(p["data_rows"] for p in parts):
                _add_issue(
                    result,
                    f"Sheet {title!r}: compared {source_rows_seen} data rows but the report "
                    f"lists {sum(p['data_rows'] for p in parts)}",
                )

        for title in parts_by_sheet:
            if title not in source_titles:
                _add_issue(result, f"Report references sheet {title!r} not found in the source")
    finally:
        if src_wb is not None:
            try:
                src_wb.close()
            except Exception:
                pass
        for wb in open_chunks.values():
            if wb is not None:
                try:
                    wb.close()
                except Exception:
                    pass

    if result.issue_count > len(result.issues):
        result.issues.append(
            f"... and {result.issue_count - len(result.issues)} more issue(s)"
        )
    result.passed = (result.issue_count == 0)
    result.elapsed_seconds = time.monotonic() - started
    result.checked_utc = _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")
    _emit(progress, phase="verified", passed=result.passed,
          rows=result.rows_compared, issues=result.issue_count)
    return result
