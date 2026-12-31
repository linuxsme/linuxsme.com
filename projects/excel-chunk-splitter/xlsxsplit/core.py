"""Core splitting logic for the Excel Chunk Splitter.

Two modes:
  values      Streaming reader + minimal writer.  Low memory, fast, keeps
              sheet names, header rows, and cell values/types.  Formulas are
              replaced by their cached values; styling, charts and images are
              not kept.
  formatting  Best-effort mode that loads the whole workbook with openpyxl
              and copies cells with their styles and formula text.  It needs
              much more RAM, is slower, and formulas that reference rows or
              sheets moved to another chunk will not recalculate correctly.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import shutil
import tempfile
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from . import writer as _writer

__version__ = "1.2.2"

DEFAULT_CHUNK_SIZE = "90MB"
MIN_CHUNK_BYTES = 64 * 1024
MIB = 1024 * 1024
GPT_EXCEL_LIMIT_BYTES = 100 * MIB  # 100 MiB is the cautious reading of "100 MB"
MAX_DATA_ROWS_PER_SHEET = 1_048_576


class SplitError(Exception):
    """A user-facing problem with the input, options or output location."""


class SplitCancelled(Exception):
    """Raised when the caller cancels a running split."""


# ---------------------------------------------------------------------------
# Options and helpers
# ---------------------------------------------------------------------------

@dataclass
class SplitOptions:
    chunk_size_bytes: int = 90 * MIB
    mode: str = "values"  # "values" | "formatting"
    header_rows: int = 1
    overwrite: bool = False
    prompt_goal: str = ""  # optional request placed in chatgpt-prompt.txt

    def validate(self) -> None:
        if self.mode not in ("values", "formatting"):
            raise SplitError(f"Unknown mode: {self.mode!r}. Use 'values' or 'formatting'.")
        if not isinstance(self.chunk_size_bytes, int) or self.chunk_size_bytes < MIN_CHUNK_BYTES:
            raise SplitError(
                f"Chunk size must be at least {MIN_CHUNK_BYTES // 1024} KB "
                f"({MIN_CHUNK_BYTES} bytes)."
            )
        if not isinstance(self.header_rows, int) or self.header_rows < 0:
            raise SplitError("Header rows must be 0 or a positive whole number.")
        if self.prompt_goal is None:
            self.prompt_goal = ""
        if not isinstance(self.prompt_goal, str):
            raise SplitError("Prompt goal must be text.")


@dataclass
class SplitResult:
    input_path: str
    output_dir: str
    mode: str
    chunk_size_bytes: int
    header_rows: int
    chunks: list = field(default_factory=list)
    input_bytes: int = 0
    total_data_rows: int = 0
    total_output_bytes: int = 0
    warnings: list = field(default_factory=list)
    stats: dict = field(default_factory=dict)
    elapsed_seconds: float = 0.0
    report_path: str | None = None
    verification: dict | None = None
    prompt_path: str | None = None

    def to_dict(self) -> dict:
        return {
            "tool": "xlsxsplit",
            "version": __version__,
            "created_utc": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
            "input_path": self.input_path,
            "input_bytes": self.input_bytes,
            "output_dir": self.output_dir,
            "mode": self.mode,
            "chunk_size_bytes": self.chunk_size_bytes,
            "header_rows": self.header_rows,
            "chunk_count": len(self.chunks),
            "total_data_rows": self.total_data_rows,
            "total_output_bytes": self.total_output_bytes,
            "elapsed_seconds": round(self.elapsed_seconds, 3),
            "warnings": self.warnings,
            "stats": self.stats,
            "chunks": self.chunks,
            "verification": self.verification,
            "prompt_path": self.prompt_path,
        }


_SIZE_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*([a-zA-Z]*)\s*$")
_SIZE_UNITS = {
    "": 1,
    "b": 1,
    "k": 1024,
    "kb": 1024,
    "kib": 1024,
    "m": MIB,
    "mb": MIB,
    "mib": MIB,
    "g": 1024 * MIB,
    "gb": 1024 * MIB,
    "gib": 1024 * MIB,
}


def parse_size(text) -> int:
    """Parse a size such as '90MB', '64kb' or '95000000' into bytes.

    KB/MB/GB are treated as binary multiples (1024-based) so that a configured
    '90MB' stays below a 100 MB upload limit under either interpretation.
    """
    if isinstance(text, int):
        return text
    m = _SIZE_RE.match(str(text))
    if not m:
        raise SplitError(
            f"Could not understand size {text!r}. Use examples like 90MB, 64KB or 95000000."
        )
    number = float(m.group(1))
    unit = m.group(2).lower()
    if unit not in _SIZE_UNITS:
        raise SplitError(f"Unknown size unit {m.group(2)!r}. Use KB, MB or GB.")
    value = int(number * _SIZE_UNITS[unit])
    if value <= 0:
        raise SplitError("Size must be greater than zero.")
    return value


def _safe_stem(stem: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]', "_", stem).strip(" .")
    return cleaned or "workbook"


def _validate_input(input_path: Path) -> None:
    if not input_path.exists():
        raise SplitError(f"Input file does not exist: {input_path}")
    if not input_path.is_file():
        raise SplitError(f"Input path is not a file: {input_path}")
    suffix = input_path.suffix.lower()
    if suffix == ".xls":
        raise SplitError(
            "Legacy .xls files are not supported. Open the file in Excel and "
            "save it as .xlsx first."
        )
    if suffix not in (".xlsx", ".xlsm"):
        raise SplitError(
            f"Unsupported file type {input_path.suffix!r}. Use a .xlsx or .xlsm workbook."
        )
    if input_path.stat().st_size == 0:
        raise SplitError("Input file is empty (0 bytes).")
    if not zipfile.is_zipfile(input_path):
        raise SplitError(
            "Input is not a readable .xlsx/.xlsm workbook (it is not a ZIP container). "
            "It may be damaged, encrypted or renamed from another format."
        )


def _prepare_output_dir(out_dir: Path, safe_stem: str, overwrite: bool) -> None:
    if out_dir.exists():
        if not out_dir.is_dir():
            raise SplitError(f"Output path exists and is not a folder: {out_dir}")
        if not overwrite:
            existing = sorted(
                p.name
                for p in out_dir.glob(f"{safe_stem}-part-*.xlsx")
                if p.is_file()
            )
            if existing or (out_dir / "split-report.json").exists():
                raise SplitError(
                    f"Output folder already contains split files ({existing[:3]}...). "
                    "Choose another folder or enable overwrite."
                )
        else:
            # Overwrite mode only removes files this tool generates for this stem.
            for p in out_dir.glob(f"{safe_stem}-part-*.xlsx"):
                if p.is_file():
                    p.unlink()
            report = out_dir / "split-report.json"
            if report.exists() and report.is_file():
                report.unlink()
            prompt_file = out_dir / "chatgpt-prompt.txt"
            if prompt_file.exists() and prompt_file.is_file():
                prompt_file.unlink()
    else:
        out_dir.mkdir(parents=True, exist_ok=False)


def _default_output_dir(input_path: Path) -> Path:
    return input_path.with_name(input_path.stem + "_split")


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def split_workbook(
    input_path,
    output_dir=None,
    options: SplitOptions | None = None,
    progress=None,
    cancel_event=None,
    verify: bool = True,
) -> SplitResult:
    """Split a workbook into smaller .xlsx files.

    By default the finished output is verified straight away (see verify.py):
    the source and every chunk are re-read and compared cell by cell, and the
    result is stored in the report and in ``result.verification``.  Pass
    verify=False to skip that extra pass.

    Raises SplitError for user-facing problems and SplitCancelled if the
    cancel_event was set.
    """
    started = time.monotonic()
    options = options or SplitOptions()
    options.validate()

    in_path = Path(input_path).expanduser()
    _validate_input(in_path)
    out_path = Path(output_dir).expanduser() if output_dir else _default_output_dir(in_path)
    safe_stem = _safe_stem(in_path.stem)

    # Warnings shown in CLI/GUI/report.
    warnings: list[str] = []

    if options.mode == "formatting":
        warnings.append(
            "Formatting mode is best effort: it loads the whole workbook into memory, "
            "keeps styles and formula text, but formulas that point to rows or sheets "
            "moved to another chunk will not recalculate correctly."
        )
    else:
        warnings.append(
            "Values-only mode keeps cell values and types (dates stay dates), but drops "
            "styling, charts, images, merged cells and formulas (Excel's cached formula "
            "values are used when present; uncached formula cells are written as blank)."
        )
    if options.chunk_size_bytes > GPT_EXCEL_LIMIT_BYTES:
        warnings.append(
            f"The chosen chunk size ({options.chunk_size_bytes / MIB:.1f} MB) is above "
            "100 MB. Output files may be rejected by upload limits."
        )

    out_existed = out_path.exists()
    _prepare_output_dir(out_path, safe_stem, options.overwrite)
    tmp_dir = tempfile.mkdtemp(prefix=".xlsxsplit-tmp-", dir=str(out_path))
    mode = options.mode
    created_files: list[str] = []
    try:
        if mode == "values":
            chunks, total_rows, stats, headers_by_sheet = _split_values(
                in_path, out_path, tmp_dir, safe_stem, options, progress, cancel_event,
                created_files,
            )
        else:
            chunks, total_rows, stats, headers_by_sheet = _split_formatting(
                in_path, out_path, tmp_dir, safe_stem, options, progress, cancel_event,
                created_files,
            )

        result = SplitResult(
            input_path=str(in_path),
            output_dir=str(out_path),
            mode=mode,
            chunk_size_bytes=options.chunk_size_bytes,
            header_rows=options.header_rows,
            chunks=chunks,
            input_bytes=in_path.stat().st_size,
            total_data_rows=total_rows,
            total_output_bytes=sum(c["bytes"] for c in chunks),
            warnings=warnings,
            stats=stats,
            elapsed_seconds=time.monotonic() - started,
        )

        # Extra warnings discovered while reading.
        if stats.get("non_finite_numbers_as_text"):
            result.warnings.append(
                f"{stats['non_finite_numbers_as_text']} NaN/Infinity number(s) were written "
                "as text because Excel cells cannot store them."
            )
        if stats.get("cells_with_removed_control_chars"):
            result.warnings.append(
                f"{stats['cells_with_removed_control_chars']} cell(s) contained control "
                "characters that XML cannot store; those characters were removed."
            )
        if stats.get("cells_over_32767_chars"):
            result.warnings.append(
                f"{stats['cells_over_32767_chars']} cell(s) contain more than Excel's "
                "32,767-character cell limit. They were kept intact but Excel may warn "
                "when opening those files."
            )
        if stats.get("formula_cells_copied"):
            result.warnings.append(
                f"{stats['formula_cells_copied']} formula cell(s) were copied as formula "
                "text. Recalculate values and check cross-row/cross-sheet references."
            )

        report_path = out_path / "split-report.json"
        result.report_path = str(report_path)
        report_path.write_text(
            json.dumps(result.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8"
        )

        if verify:
            from .verify import verify_output

            try:
                vres = verify_output(
                    in_path, out_path, report=result.to_dict(),
                    progress=progress, cancel_event=cancel_event,
                )
                result.verification = vres.to_dict()
            except SplitCancelled:
                raise
            except Exception as exc:
                # Keep the chunks and report for inspection; record the failure.
                result.verification = {
                    "passed": False,
                    "mode": result.mode,
                    "chunks_checked": 0,
                    "sheets_checked": 0,
                    "rows_compared": 0,
                    "issue_count": 1,
                    "issues": [f"Verification could not run: {type(exc).__name__}: {exc}"],
                    "warnings": [],
                    "elapsed_seconds": 0.0,
                    "checked_utc": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
                }
            report_path.write_text(
                json.dumps(result.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8"
            )

        # Ready-to-paste ChatGPT prompt (part list, sheets, row ranges, columns).
        from .prompt import build_chatgpt_prompt

        prompt_text = build_chatgpt_prompt(
            result.to_dict(), headers_by_sheet, goal=options.prompt_goal
        )
        prompt_file = out_path / "chatgpt-prompt.txt"
        prompt_file.write_text(prompt_text, encoding="utf-8")
        created_files.append(str(prompt_file))
        result.prompt_path = str(prompt_file)
        report_path.write_text(
            json.dumps(result.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8"
        )

        _emit(progress, phase="done", result=result)
        return result
    except BaseException:
        # Remove only files this run created so a failed/cancelled run does
        # not leave a confusing half-set of chunks behind.
        for p in created_files:
            try:
                os.remove(p)
            except OSError:
                pass
        raise
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        if not out_existed:
            try:
                out_path.rmdir()  # only removes it if empty
            except OSError:
                pass


def _emit(progress, **event) -> None:
    if progress is not None:
        try:
            progress(event)
        except Exception:
            pass  # progress callbacks must never break the split itself


def _check_cancel(cancel_event) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise SplitCancelled()


# ---------------------------------------------------------------------------
# Values mode
# ---------------------------------------------------------------------------

def _load_input_workbook(input_path: Path, read_only: bool, data_only: bool):
    from openpyxl import load_workbook

    try:
        return load_workbook(input_path, read_only=read_only, data_only=data_only)
    except Exception as exc:  # openpyxl raises several different types
        raise SplitError(
            f"Could not open the workbook with openpyxl: {exc}. "
            "If the file is password-protected, remove the password in Excel first."
        ) from exc


def _split_values(in_path: Path, out_path: Path, tmp_dir: str, safe_stem: str,
                  options: SplitOptions, progress, cancel_event, created_files: list):
    wb = _load_input_workbook(in_path, read_only=True, data_only=True)
    stats: dict = {}
    limit = options.chunk_size_bytes
    header_count = options.header_rows
    mgr = _writer.ChunkManager(str(out_path), tmp_dir, limit, safe_stem,
                               options.overwrite, created_files)
    total_rows = 0
    headers_by_sheet: dict[str, list[list]] = {}
    try:
        worksheets = list(wb.worksheets)
        if not worksheets:
            raise SplitError("Workbook contains no worksheets to split.")
        sheet_count = len(worksheets)
        parts_by_sheet: dict[int, list[_writer.ChunkSheet]] = {}

        def note_part(sheet_index: int, part: _writer.ChunkSheet) -> None:
            lst = parts_by_sheet.setdefault(sheet_index, [])
            lst.append(part)
            if len(lst) > 1:
                for p in lst:
                    p.multi = True

        for s_idx, ws in enumerate(worksheets, start=1):
            _check_cancel(cancel_event)
            title = ws.title
            _emit(progress, phase="sheet", sheet=title, sheet_index=s_idx,
                  sheet_count=sheet_count, rows=0, chunks=len(mgr.records))

            row_iter = ws.iter_rows(values_only=True)
            header_xml: list[bytes] = []
            header_values: list[list] = []
            for h in range(header_count):
                try:
                    row = next(row_iter)
                except StopIteration:
                    break
                header_xml.append(_writer.serialize_row(h + 1, row, stats))
                header_values.append(list(row))
            actual_headers = len(header_xml)
            headers_by_sheet[title] = header_values

            # Create the first part for this sheet (headers only at first).
            mgr.ensure_chunk()
            part_no = 1
            part = _writer.ChunkSheet(tmp_dir, title, part_no)
            need_new_chunk = False
            header_bytes = b"".join(header_xml)
            if header_bytes:
                added, comp_state = part.measure_add(header_bytes)
                if mgr.chunk_total_after(part, added) > limit:
                    part.cleanup()
                    if not mgr.current:
                        raise SplitError(
                            f"Header rows of sheet {title!r} are too large for the chunk "
                            f"size limit ({limit} bytes). Increase the chunk size."
                        )
                    mgr.finalize_current()
                    mgr.ensure_chunk()
                    part = _writer.ChunkSheet(tmp_dir, title, part_no)
                    added, comp_state = part.measure_add(header_bytes)
                    if mgr.chunk_total_after(part, added) > limit:
                        part.cleanup()
                        raise SplitError(
                            f"Header rows of sheet {title!r} are too large for the chunk "
                            f"size limit ({limit} bytes). Increase the chunk size."
                        )
                else:
                    part.add_serialized_row(header_bytes, comp_state, added, data_row=False)
            part.header_rows = actual_headers
            mgr.current.append(part)
            note_part(s_idx, part)

            data_index = 0
            while True:
                _check_cancel(cancel_event)
                try:
                    row = next(row_iter)
                except StopIteration:
                    break
                data_index += 1
                source_row = actual_headers + data_index
                out_row_no = actual_headers + part.data_rows + 1
                row_bytes = _writer.serialize_row(out_row_no, row, stats)
                added, comp_state = part.measure_add(row_bytes)
                if mgr.chunk_total_after(part, added) <= limit:
                    part.add_serialized_row(row_bytes, comp_state, added,
                                            data_row=True, source_row=source_row)
                else:
                    if part.data_rows == 0:
                        part.cleanup()
                        raise SplitError(
                            f"Row {source_row} of sheet {title!r} is too large to fit in "
                            f"a chunk of {limit} bytes. Increase the chunk size."
                        )
                    # Close the current chunk and start a continuation part.
                    part.multi = True
                    record = mgr.finalize_current()
                    if record:
                        _emit(progress, phase="chunk", record=record,
                              chunks=len(mgr.records))
                    mgr.ensure_chunk()
                    part_no += 1
                    part = _writer.ChunkSheet(tmp_dir, title, part_no)
                    if header_bytes:
                        added, comp_state = part.measure_add(header_bytes)
                        if mgr.chunk_total_after(part, added) > limit:
                            part.cleanup()
                            raise SplitError(
                                f"Header rows plus row {source_row} of sheet {title!r} do "
                                f"not fit in a chunk of {limit} bytes. Increase the chunk size."
                            )
                        part.add_serialized_row(header_bytes, comp_state, added, data_row=False)
                    part.header_rows = actual_headers
                    out_row_no = actual_headers + 1
                    row_bytes = _writer.serialize_row(out_row_no, row, stats)
                    added, comp_state = part.measure_add(row_bytes)
                    if mgr.chunk_total_after(part, added) > limit:
                        part.cleanup()
                        raise SplitError(
                            f"Row {source_row} of sheet {title!r} is too large to fit with "
                            f"the headers in a chunk of {limit} bytes."
                        )
                    part.add_serialized_row(row_bytes, comp_state, added,
                                            data_row=True, source_row=source_row)
                    mgr.current.append(part)
                    note_part(s_idx, part)

                total_rows += 1
                if data_index % 5000 == 0:
                    _emit(progress, phase="sheet", sheet=title, sheet_index=s_idx,
                          sheet_count=sheet_count, rows=data_index,
                          chunks=len(mgr.records))

            _emit(progress, phase="sheet", sheet=title, sheet_index=s_idx,
                  sheet_count=sheet_count, rows=data_index, chunks=len(mgr.records))

        last = mgr.finalize_current()
        if last:
            _emit(progress, phase="chunk", record=last, chunks=len(mgr.records))
    finally:
        try:
            wb.close()
        except Exception:
            pass
        if mgr.current:
            for p in mgr.current:
                p.cleanup()

    return mgr.records, total_rows, stats, headers_by_sheet


# ---------------------------------------------------------------------------
# Formatting mode (best effort)
# ---------------------------------------------------------------------------

def _copy_row(ws, src_row: int, out_ws, out_row: int, stats: dict) -> None:
    from copy import copy

    for cell in ws[src_row]:
        if cell.value is None and not cell.has_style:
            continue
        new_cell = out_ws.cell(row=out_row, column=cell.column, value=cell.value)
        if cell.has_style:
            # Copy style aspects individually so they get registered in the
            # new workbook's style tables (raw _style indexes would not).
            new_cell.font = copy(cell.font)
            new_cell.fill = copy(cell.fill)
            new_cell.border = copy(cell.border)
            new_cell.alignment = copy(cell.alignment)
            new_cell.protection = copy(cell.protection)
            new_cell.number_format = cell.number_format
        if isinstance(cell.value, str) and cell.value.startswith("="):
            stats["formula_cells_copied"] = stats.get("formula_cells_copied", 0) + 1


def _build_formatting_chunk(ws, header_n: int, start: int, end: int,
                            sheet_name: str, tmp_file: str, stats: dict) -> None:
    from openpyxl import Workbook

    out_wb = Workbook()
    out_ws = out_wb.active
    out_ws.title = sheet_name
    # Best-effort column widths.
    try:
        for key, dim in ws.column_dimensions.items():
            if dim.width:
                out_ws.column_dimensions[key].width = dim.width
    except Exception:
        pass

    out_row = 1
    for r in range(1, header_n + 1):
        _copy_row(ws, r, out_ws, out_row, stats)
        out_row += 1
    for r in range(start, end + 1):
        _copy_row(ws, r, out_ws, out_row, stats)
        out_row += 1
    out_wb.save(tmp_file)


def _split_formatting(in_path: Path, out_path: Path, tmp_dir: str, safe_stem: str,
                      options: SplitOptions, progress, cancel_event, created_files: list):
    from openpyxl import load_workbook

    try:
        wb = load_workbook(in_path, data_only=False)
    except MemoryError as exc:
        raise SplitError(
            "Not enough memory to load the whole workbook for formatting mode. "
            "Use values-only mode instead."
        ) from exc
    except Exception as exc:
        raise SplitError(
            f"Could not open the workbook with openpyxl: {exc}. "
            "If the file is password-protected, remove the password in Excel first."
        ) from exc

    limit = options.chunk_size_bytes
    header_count = options.header_rows
    stats: dict = {}
    records: list = []
    total_rows = 0
    chunk_no = 0
    headers_by_sheet: dict[str, list[list]] = {}

    try:
        sheets = list(wb.worksheets)
        if not sheets:
            raise SplitError("Workbook contains no worksheets to split.")
        sheet_count = len(sheets)
        for s_idx, ws in enumerate(sheets, start=1):
            _check_cancel(cancel_event)
            title = ws.title
            max_row = ws.max_row or 0
            header_n = min(header_count, max_row)
            first_data = header_n + 1
            last_data = max_row
            header_values: list[list] = []
            for r in range(1, header_n + 1):
                try:
                    header_values.append([c.value for c in ws[r]])
                except Exception:
                    header_values.append([])
            headers_by_sheet[title] = header_values
            _emit(progress, phase="sheet", sheet=title, sheet_index=s_idx,
                  sheet_count=sheet_count, rows=0, chunks=len(records))

            if last_data < first_data:
                # Sheet has only headers (or is empty): one output file.
                chunk_no += 1
                name = _writer.sanitize_sheet_title(title)
                tmp_file = os.path.join(tmp_dir, f"fmt-{chunk_no:03d}.xlsx")
                _build_formatting_chunk(ws, header_n, 1, 0, name, tmp_file, stats)
                size = os.path.getsize(tmp_file)
                if size > limit:
                    raise SplitError(
                        f"Sheet {title!r} cannot fit in a chunk of {limit} bytes even "
                        "without data rows. Increase the chunk size."
                    )
                records.append(_commit_formatting_chunk(
                    tmp_file, out_path, safe_stem, chunk_no, size, name, title,
                    1, header_n, 0, None, None, created_files))
                continue

            cur = first_data
            est_rows = 1000
            part_no = 0
            while cur <= last_data:
                _check_cancel(cancel_event)
                part_no += 1
                n = min(max(1, est_rows), last_data - cur + 1)
                while True:
                    _check_cancel(cancel_event)
                    end = cur + n - 1
                    multi = (end < last_data) or (part_no > 1)
                    suffix = f" (p{part_no})" if multi else ""
                    name = _writer.sanitize_sheet_title(title, suffix)
                    tmp_file = os.path.join(tmp_dir, f"fmt-{chunk_no + 1:03d}-try.xlsx")
                    _build_formatting_chunk(ws, header_n, cur, end, name, tmp_file, stats)
                    size = os.path.getsize(tmp_file)
                    if size <= limit:
                        break
                    try:
                        os.remove(tmp_file)
                    except OSError:
                        pass
                    if n == 1:
                        raise SplitError(
                            f"Row {cur} of sheet {title!r} is too large to fit in a chunk "
                            f"of {limit} bytes. Increase the chunk size."
                        )
                    n = max(1, int(n * (limit / size) * 0.92))
                    if n >= end - cur + 1:
                        n = max(1, (end - cur + 1) - 1)
                chunk_no += 1
                final_tmp = os.path.join(tmp_dir, f"fmt-{chunk_no:03d}.xlsx")
                os.replace(tmp_file, final_tmp)
                data_rows = end - cur + 1
                records.append(_commit_formatting_chunk(
                    final_tmp, out_path, safe_stem, chunk_no, size, name, title,
                    part_no, header_n, data_rows, cur, end, created_files))
                total_rows += data_rows
                _emit(progress, phase="chunk", record=records[-1], chunks=len(records))
                cur = end + 1
                # Adapt the next chunk size to how full this one was.
                est_rows = max(1, int(n * (limit / max(size, 1)) * 0.92))
                est_rows = min(est_rows, 50000)
            _emit(progress, phase="sheet", sheet=title, sheet_index=s_idx,
                  sheet_count=sheet_count, rows=total_rows, chunks=len(records))
    finally:
        try:
            wb.close()
        except Exception:
            pass
    return records, total_rows, stats, headers_by_sheet


def _commit_formatting_chunk(tmp_file: str, out_path: Path, safe_stem: str, chunk_no: int,
                             size: int, sheet_name: str, source_title: str,
                             part_no: int, header_n: int, data_rows: int, first_row,
                             last_row, created_files: list) -> dict:
    filename = f"{safe_stem}-part-{chunk_no:03d}.xlsx"
    final_path = out_path / filename
    os.replace(tmp_file, final_path)
    created_files.append(str(final_path))
    h = hashlib.sha256()
    with open(final_path, "rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(block)
    return {
        "filename": filename,
        "path": str(final_path),
        "bytes": size,
        "sha256": h.hexdigest(),
        "sheets": [
            {
                "source_sheet": source_title,
                "sheet_name": sheet_name,
                "part": part_no,
                "header_rows": header_n,
                "data_rows": data_rows,
                "source_first_row": first_row,
                "source_last_row": last_row,
            }
        ],
    }
