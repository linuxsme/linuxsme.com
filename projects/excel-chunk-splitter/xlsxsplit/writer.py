"""Minimal streaming .xlsx writer used by the values-only split mode.

A .xlsx file is a ZIP archive of XML parts.  Instead of holding a whole
workbook in memory, this module streams rows into temporary XML files while
tracking the *compressed* size with zlib.  That lets the splitter stop adding
rows just before a chunk would cross the size limit.

What is written per chunk:
  - inline strings (no shared-string table, nothing to keep in memory)
  - numbers and booleans as native cells
  - dates / datetimes / times / timedeltas as Excel serial numbers with a
    small fixed set of date number formats (styles 1-4)
  - no styling, formulas, charts, images, merged cells or validations
"""

from __future__ import annotations

import datetime as _dt
import math
import os
import re
import tempfile
import zipfile
import zlib
from decimal import Decimal

from openpyxl.utils import get_column_letter

SHEET_PREFIX = (
    b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    b'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
    b"<sheetData>"
)
SHEET_SUFFIX = b"</sheetData></worksheet>"

STYLES_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
    '<numFmts count="4">'
    '<numFmt numFmtId="164" formatCode="yyyy-mm-dd hh:mm:ss"/>'
    '<numFmt numFmtId="165" formatCode="yyyy-mm-dd"/>'
    '<numFmt numFmtId="166" formatCode="[h]:mm:ss"/>'
    '<numFmt numFmtId="167" formatCode="hh:mm:ss"/>'
    "</numFmts>"
    '<fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>'
    '<fills count="2">'
    '<fill><patternFill patternType="none"/></fill>'
    '<fill><patternFill patternType="gray125"/></fill>'
    "</fills>"
    '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    '<cellXfs count="5">'
    '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
    '<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
    '<xf numFmtId="165" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
    '<xf numFmtId="166" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
    '<xf numFmtId="167" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
    "</cellXfs>"
    '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
    "</styleSheet>"
)

ROOT_RELS_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" '
    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
    'Target="xl/workbook.xml"/>'
    "</Relationships>"
)

# Characters that are not legal in XML 1.0 documents (plus lone surrogates,
# which also cannot be encoded as UTF-8).
_ILLEGAL_XML_RE = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
_SHEET_BAD_CHARS_RE = re.compile(r"[\[\]:*?/\\]")
_XL_EPOCH = _dt.datetime(1899, 12, 30)
MAX_CELL_TEXT = 32767
MAX_SHEET_NAME = 31


def clean_xml_text(value: str) -> str:
    """Remove characters that cannot be stored in an XML 1.0 text node."""
    return _ILLEGAL_XML_RE.sub("", value)


def escape_text(value: str) -> str:
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def escape_attr(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def sanitize_sheet_title(title: str, suffix: str = "") -> str:
    """Return a sheet name that Excel accepts, including an optional suffix."""
    base = _SHEET_BAD_CHARS_RE.sub("_", str(title)).strip()
    base = base.strip("'")
    if not base:
        base = "Sheet"
    room = MAX_SHEET_NAME - len(suffix)
    if room < 1:
        room = 1
    return base[:room] + suffix


def _datetime_to_serial(value: _dt.datetime) -> float:
    if value.tzinfo is not None:
        value = value.replace(tzinfo=None)
    delta = value - _XL_EPOCH
    return delta.days + (delta.seconds + delta.microseconds / 1_000_000) / 86400.0


def _date_to_serial(value: _dt.date) -> float:
    return _datetime_to_serial(_dt.datetime(value.year, value.month, value.day))


def _time_to_fraction(value: _dt.time) -> float:
    if value.tzinfo is not None:
        value = value.replace(tzinfo=None)
    return (
        value.hour * 3600
        + value.minute * 60
        + value.second
        + value.microsecond / 1_000_000
    ) / 86400.0


def serialize_cell(col_index: int, row_index: int, value, stats: dict | None = None) -> str:
    """Return the XML for one cell, or an empty string for an empty cell."""
    if value is None:
        return ""
    ref = f"{get_column_letter(col_index)}{row_index}"

    # bool must be checked before int because bool is a subclass of int.
    if isinstance(value, bool):
        return f'<c r="{ref}" t="b"><v>{"1" if value else "0"}</v></c>'
    if isinstance(value, int):
        return f'<c r="{ref}"><v>{value}</v></c>'
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            if stats is not None:
                stats["non_finite_numbers_as_text"] = (
                    stats.get("non_finite_numbers_as_text", 0) + 1
                )
            text = "NaN" if math.isnan(value) else ("Infinity" if value > 0 else "-Infinity")
            return f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>'
        return f'<c r="{ref}"><v>{value!r}</v></c>'
    if isinstance(value, Decimal):
        if not value.is_finite():
            text = str(value)
            return f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>'
        return f'<c r="{ref}"><v>{value}</v></c>'
    if isinstance(value, _dt.datetime):
        return f'<c r="{ref}" s="1"><v>{_datetime_to_serial(value)!r}</v></c>'
    if isinstance(value, _dt.date):
        return f'<c r="{ref}" s="2"><v>{_date_to_serial(value)!r}</v></c>'
    if isinstance(value, _dt.time):
        return f'<c r="{ref}" s="4"><v>{_time_to_fraction(value)!r}</v></c>'
    if isinstance(value, _dt.timedelta):
        return f'<c r="{ref}" s="3"><v>{value.total_seconds() / 86400.0!r}</v></c>'

    text = value if isinstance(value, str) else str(value)
    cleaned = clean_xml_text(text)
    if stats is not None:
        if cleaned != text:
            stats["cells_with_removed_control_chars"] = (
                stats.get("cells_with_removed_control_chars", 0) + 1
            )
        if len(cleaned) > MAX_CELL_TEXT:
            stats["cells_over_32767_chars"] = stats.get("cells_over_32767_chars", 0) + 1
    return (
        f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">'
        f"{escape_text(cleaned)}</t></is></c>"
    )


def serialize_row(row_number: int, values, stats: dict | None = None) -> bytes:
    """Return the XML for one <row>, as UTF-8 bytes."""
    cells = []
    for col_index, value in enumerate(values, start=1):
        if value is None:
            continue
        cells.append(serialize_cell(col_index, row_number, value, stats))
    if not cells:
        return f'<row r="{row_number}"/>'.encode("utf-8")
    return (f'<row r="{row_number}">' + "".join(cells) + "</row>").encode("utf-8")


def content_types_xml(sheet_count: int) -> str:
    overrides = "".join(
        f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for i in range(1, sheet_count + 1)
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        + overrides
        + '<Override PartName="/xl/styles.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        "</Types>"
    )


def workbook_xml(sheet_names: list[str]) -> str:
    entries = "".join(
        f'<sheet name="{escape_attr(name)}" sheetId="{i}" r:id="rId{i}"/>'
        for i, name in enumerate(sheet_names, start=1)
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f"<sheets>{entries}</sheets></workbook>"
    )


def workbook_rels_xml(sheet_count: int) -> str:
    rels = "".join(
        f'<Relationship Id="rId{i}" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        f'Target="worksheets/sheet{i}.xml"/>'
        for i in range(1, sheet_count + 1)
    )
    styles = (
        f'<Relationship Id="rId{sheet_count + 1}" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
        'Target="styles.xml"/>'
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f"{rels}{styles}</Relationships>"
    )


def fixed_overhead_bytes(sheet_count: int) -> int:
    """Conservative reservation for metadata, ZIP headers and safety margin.

    Metadata parts are tiny, so their *uncompressed* size is used as the
    estimate of their compressed size (always an over-estimate).
    """
    meta_uncompressed = (
        len(content_types_xml(sheet_count))
        + len(ROOT_RELS_XML)
        + len(STYLES_XML)
        + 600  # workbook.xml upper bound incl. sheet names
        + 500 * sheet_count  # workbook rels + XML/ZIP per-sheet overhead
    )
    zip_margin = 512 * sheet_count + 16384
    return meta_uncompressed + len(SHEET_SUFFIX) * sheet_count + zip_margin


class ChunkSheet:
    """One worksheet part inside an in-progress output chunk."""

    def __init__(self, tmp_dir: str, source_title: str, part_no: int):
        fd, self.temp_path = tempfile.mkstemp(prefix="sheet-", suffix=".xml", dir=tmp_dir)
        self._fh = os.fdopen(fd, "wb")
        self.source_title = source_title
        self.part_no = part_no
        self.multi = False
        self.header_rows = 0
        self.data_rows = 0
        self.first_source_row: int | None = None
        self.last_source_row: int | None = None
        # Raw deflate, matching zipfile.ZIP_DEFLATED default compression.
        # The committed compressor is never flushed; to measure how many
        # compressed bytes the stream would have if flushed right now, a copy
        # is flushed (Z_SYNC_FLUSH) and compared before/after a candidate row.
        # That makes the estimate match the continuous deflate stream a real
        # ZIP entry uses, without wasting space on a sync marker per row.
        self._comp = zlib.compressobj(zlib.Z_DEFAULT_COMPRESSION, zlib.DEFLATED, -15)
        self._fh.write(SHEET_PREFIX)
        emitted = self._comp.compress(SHEET_PREFIX)
        probe = self._comp.copy()
        self.compressed_bytes = len(emitted) + len(probe.flush(zlib.Z_SYNC_FLUSH))
        self._closed = False

    def measure_add(self, row_bytes: bytes) -> tuple[int, zlib.compressobj]:
        """Return (extra compressed bytes, new compressor state) for a row."""
        before = self._comp.copy()
        pending_before = len(before.flush(zlib.Z_SYNC_FLUSH))
        trial = self._comp.copy()
        emitted = trial.compress(row_bytes)
        after = trial.copy()
        pending_after = len(after.flush(zlib.Z_SYNC_FLUSH))
        added = max(0, len(emitted) + pending_after - pending_before)
        return added, trial

    def add_serialized_row(self, row_bytes: bytes, comp_state, added: int,
                           data_row: bool, source_row: int | None = None) -> None:
        self._fh.write(row_bytes)
        self._comp = comp_state
        self.compressed_bytes += added
        if data_row:
            self.data_rows += 1
            if self.first_source_row is None:
                self.first_source_row = source_row
            self.last_source_row = source_row

    def finish(self) -> None:
        if self._closed:
            return
        self._fh.write(SHEET_SUFFIX)
        self._fh.close()
        self._closed = True

    def cleanup(self) -> None:
        if not self._closed:
            try:
                self._fh.close()
            except Exception:
                pass
            self._closed = True
        try:
            os.remove(self.temp_path)
        except OSError:
            pass


class ChunkManager:
    """Builds output chunks, respecting the compressed-size limit."""

    def __init__(self, out_dir: str, tmp_dir: str, limit_bytes: int,
                 stem: str, overwrite: bool, created_files: list | None = None):
        self.out_dir = out_dir
        self.tmp_dir = tmp_dir
        self.limit_bytes = limit_bytes
        self.stem = stem
        self.overwrite = overwrite
        self.current: list[ChunkSheet] | None = None
        self.records: list = []  # list of dict records
        self.created_files: list[str] = created_files if created_files is not None else []
        self._chunk_counter = 0

    # -- budget ---------------------------------------------------------
    def chunk_total_after(self, part: ChunkSheet, added: int) -> int:
        current = 0
        for p in self.current or []:
            current += p.compressed_bytes
            if p is part:
                current += added
        sheets_after = len(self.current or []) + (0 if part in (self.current or []) else 1)
        return current + fixed_overhead_bytes(sheets_after)

    def ensure_chunk(self) -> None:
        if self.current is None:
            self.current = []

    def finalize_current(self) -> dict | None:
        if not self.current:
            return None
        parts = self.current
        for p in parts:
            p.finish()
        self._chunk_counter += 1
        filename = f"{self.stem}-part-{self._chunk_counter:03d}.xlsx"
        final_path = os.path.join(self.out_dir, filename)
        tmp_out = os.path.join(self.tmp_dir, f"chunk-{self._chunk_counter:03d}.xlsx")

        # Resolve sheet names (with (pN) suffix when a source sheet is split).
        names: list[str] = []
        used: set[str] = set()
        for p in parts:
            suffix = f" (p{p.part_no})" if p.multi else ""
            name = sanitize_sheet_title(p.source_title, suffix)
            candidate = name
            n = 2
            while candidate.lower() in used:
                extra = f"_{n}"
                candidate = sanitize_sheet_title(p.source_title, suffix + extra)
                n += 1
            used.add(candidate.lower())
            names.append(candidate)

        with zipfile.ZipFile(tmp_out, "w", zipfile.ZIP_DEFLATED) as zf:
            for i, p in enumerate(parts, start=1):
                zf.write(p.temp_path, f"xl/worksheets/sheet{i}.xml")
            zf.writestr("[Content_Types].xml", content_types_xml(len(parts)))
            zf.writestr("_rels/.rels", ROOT_RELS_XML)
            zf.writestr("xl/workbook.xml", workbook_xml(names))
            zf.writestr("xl/_rels/workbook.xml.rels", workbook_rels_xml(len(parts)))
            zf.writestr("xl/styles.xml", STYLES_XML)

        size = os.path.getsize(tmp_out)
        if size > self.limit_bytes:
            # Should not happen thanks to conservative estimates; keep the
            # temp file out of the output folder and fail loudly.
            raise RuntimeError(
                f"Internal size check failed: {filename} would be {size} bytes, "
                f"above the {self.limit_bytes}-byte limit."
            )
        if os.path.exists(final_path) and not self.overwrite:
            raise FileExistsError(final_path)
        os.replace(tmp_out, final_path)
        self.created_files.append(final_path)

        import hashlib
        h = hashlib.sha256()
        with open(final_path, "rb") as fh:
            for block in iter(lambda: fh.read(1024 * 1024), b""):
                h.update(block)

        record = {
            "filename": filename,
            "path": final_path,
            "bytes": size,
            "sha256": h.hexdigest(),
            "sheets": [
                {
                    "source_sheet": p.source_title,
                    "sheet_name": names[i],
                    "part": p.part_no,
                    "header_rows": p.header_rows,
                    "data_rows": p.data_rows,
                    "source_first_row": p.first_source_row,
                    "source_last_row": p.last_source_row,
                }
                for i, p in enumerate(parts)
            ],
        }
        self.records.append(record)
        for p in parts:
            p.cleanup()
        self.current = None
        return record
