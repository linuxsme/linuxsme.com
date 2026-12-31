"""Offline synthetic tests for the Excel Chunk Splitter.

Run from the project root:
    python -m unittest -v test_xlsxsplit

All tests create temporary synthetic workbooks in the system temp folder.
Nothing is sent over the network and no real user data is used.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path

from openpyxl import Workbook, load_workbook

from xlsxsplit import (
    MIN_CHUNK_BYTES,
    SplitCancelled,
    SplitError,
    SplitOptions,
    parse_size,
    split_workbook,
)
from xlsxsplit import cli
from xlsxsplit import writer as W

CAP = 64 * 1024  # minimum supported cap, used to force splits quickly


def _write_xlsx(path: Path, sheets: dict) -> None:
    """sheets: {title: [row, ...]} where each row is a list of values."""
    wb = Workbook()
    wb.remove(wb.active)
    for title, rows in sheets.items():
        ws = wb.create_sheet(title=title)
        for row in rows:
            ws.append(row)
    wb.save(path)


def _read_all_rows(path: Path):
    """Return {sheet_name: [row tuples]} using openpyxl read-only mode."""
    wb = load_workbook(path, read_only=True, data_only=False)
    try:
        out = {}
        for ws in wb.worksheets:
            out[ws.title] = [tuple(r) for r in ws.iter_rows(values_only=True)]
        return out
    finally:
        wb.close()


def _trim(row):
    row = list(row)
    while row and row[-1] is None:
        row.pop()
    return tuple(row)


def _approx_equal(a, b) -> bool:
    if isinstance(a, (dt.datetime, dt.date, dt.time)) and isinstance(b, (dt.datetime, dt.date, dt.time)):
        if type(a) is not type(b):
            # openpyxl may return datetime for a date cell depending on format
            pass
        try:
            return abs(a - b) <= dt.timedelta(milliseconds=5)
        except Exception:
            return False
    return a == b


class ParseSizeTests(unittest.TestCase):
    def test_valid_sizes(self):
        self.assertEqual(parse_size("90MB"), 90 * 1024 * 1024)
        self.assertEqual(parse_size("64kb"), 64 * 1024)
        self.assertEqual(parse_size("90 MiB"), 90 * 1024 * 1024)
        self.assertEqual(parse_size("1.5MB"), int(1.5 * 1024 * 1024))
        self.assertEqual(parse_size("95000000"), 95000000)
        self.assertEqual(parse_size(12345), 12345)

    def test_invalid_sizes(self):
        for bad in ["", "abc", "90XB", "-5MB", "0MB"]:
            with self.assertRaises(SplitError):
                parse_size(bad)


class WriterUnitTests(unittest.TestCase):
    def test_cell_xml_types(self):
        stats = {}
        self.assertEqual(W.serialize_cell(1, 1, None, stats), "")
        self.assertIn('t="b"><v>1</v>', W.serialize_cell(1, 1, True, stats))
        self.assertIn("<v>42</v>", W.serialize_cell(1, 1, 42, stats))
        self.assertIn("<v>1.5</v>", W.serialize_cell(1, 1, 1.5, stats))
        self.assertIn('s="1"', W.serialize_cell(1, 1, dt.datetime(2026, 12, 22, 10, 30), stats))
        self.assertIn('s="2"', W.serialize_cell(1, 1, dt.date(2026, 12, 22), stats))
        self.assertIn('s="4"', W.serialize_cell(1, 1, dt.time(10, 30), stats))
        self.assertIn('s="3"', W.serialize_cell(1, 1, dt.timedelta(hours=30), stats))
        xml = W.serialize_cell(1, 1, " A&B <x> \n", stats)
        self.assertIn("A&amp;B &lt;x&gt;", xml)
        self.assertIn('xml:space="preserve"', xml)

    def test_control_chars_and_nonfinite(self):
        stats = {}
        xml = W.serialize_cell(1, 1, "bad\x01char", stats)
        self.assertNotIn("\x01", xml)
        self.assertIn("badchar", xml)
        self.assertEqual(stats["cells_with_removed_control_chars"], 1)
        xml = W.serialize_cell(1, 1, float("nan"), stats)
        self.assertIn("NaN", xml)
        self.assertEqual(stats["non_finite_numbers_as_text"], 1)

    def test_sheet_title_sanitize(self):
        self.assertEqual(W.sanitize_sheet_title("Sales/Q1[2026]"), "Sales_Q1_2026_")
        long_name = W.sanitize_sheet_title("X" * 40, " (p1)")
        self.assertEqual(len(long_name), 31)
        self.assertTrue(long_name.endswith(" (p1)"))


class ValuesSplitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="xlsxsplit-test-")
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _big_rows(self, n=3000):
        header = ["Order ID", "Customer", "Amount", "Ordered At", "Paid", "Notes"]
        rows = [header]
        for i in range(2, n + 2):
            rows.append([
                i,
                f"Customer {i} & Co <{i % 97}>",
                10.5 + i,
                dt.datetime(2026, 1, 1, 8, 0) + dt.timedelta(minutes=i),
                i % 2 == 0,
                f"note {i} " + ("x" * 40),
            ])
        return rows

    def test_values_split_multiple_chunks(self):
        src = self.root / "orders.xlsx"
        rows = self._big_rows(3000)
        _write_xlsx(src, {"Orders": rows})
        out = self.root / "orders_split"
        events = []
        result = split_workbook(
            src, out, SplitOptions(chunk_size_bytes=CAP, mode="values", header_rows=1),
            progress=events.append,
        )
        self.assertGreater(len(result.chunks), 1)
        self.assertEqual(result.total_data_rows, 3000)
        self.assertIsNotNone(result.verification)
        self.assertTrue(result.verification["passed"], result.verification.get("issues"))
        self.assertEqual(result.verification["rows_compared"], 3000)
        self.assertTrue((out / "split-report.json").exists())
        report = json.loads((out / "split-report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["chunk_count"], len(result.chunks))

        collected = []
        parts_seen = []
        for i, c in enumerate(result.chunks, start=1):
            p = out / c["filename"]
            self.assertTrue(p.exists())
            self.assertLessEqual(p.stat().st_size, CAP)  # under the cap
            self.assertEqual(p.stat().st_size, c["bytes"])
            with zipfile.ZipFile(p) as zf:
                self.assertIsNone(zf.testzip())
            data = _read_all_rows(p)
            self.assertEqual(len(data), 1)
            name, sheet_rows = next(iter(data.items()))
            self.assertIn("Orders (p", name)
            parts_seen.append(name)
            self.assertEqual(list(_trim(sheet_rows[0])), rows[0])  # header repeated
            collected.extend(_trim(r) for r in sheet_rows[1:])
            self.assertEqual(len(sheet_rows) - 1, c["sheets"][0]["data_rows"])
        self.assertEqual(len(collected), 3000)
        for got, expected in zip(collected, rows[1:]):
            self.assertEqual(got[0], expected[0])
            self.assertEqual(got[1], expected[1])
            self.assertEqual(got[2], expected[2])
            self.assertTrue(_approx_equal(got[3], expected[3]), (got[3], expected[3]))
            self.assertEqual(got[4], expected[4])
            self.assertEqual(got[5], expected[5])
        # part numbering is sequential
        self.assertEqual(parts_seen[0], "Orders (p1)")
        self.assertEqual(parts_seen[1], "Orders (p2)")
        self.assertTrue(any(e.get("phase") == "done" for e in events))

    def test_chunks_fill_reasonably_close_to_limit(self):
        import random

        rng = random.Random(11)
        src = self.root / "random_text.xlsx"
        rows = [["id", "payload"]]
        for i in range(4000):
            rows.append([i, "".join(rng.choices("abcdefghijklmnopqrstuvwxyz0123456789", k=48))])
        _write_xlsx(src, {"S": rows})
        out = self.root / "fill_split"
        result = split_workbook(src, out, SplitOptions(chunk_size_bytes=CAP))
        self.assertGreaterEqual(len(result.chunks), 2)
        biggest = max(c["bytes"] for c in result.chunks)
        self.assertGreater(biggest, CAP * 0.6)
        for c in result.chunks:
            self.assertLessEqual(c["bytes"], CAP)

    def test_small_sheets_packed_into_one_chunk(self):
        src = self.root / "three.xlsx"
        _write_xlsx(src, {
            "Alpha": [["A", "B"], [1, "one"], [2, "two"]],
            "Beta": [["X"], ["y"]],
            "Empty": [],
        })
        out = self.root / "three_split"
        result = split_workbook(src, out, SplitOptions(chunk_size_bytes=CAP))
        self.assertEqual(len(result.chunks), 1)
        names = [s["sheet_name"] for s in result.chunks[0]["sheets"]]
        self.assertEqual(names, ["Alpha", "Beta", "Empty"])
        data = _read_all_rows(out / result.chunks[0]["filename"])
        self.assertEqual(list(data.keys()), ["Alpha", "Beta", "Empty"])
        self.assertEqual(_trim(data["Alpha"][1]), (1, "one"))

    def test_header_rows_zero_and_two(self):
        import random

        rng = random.Random(3)
        src = self.root / "heads.xlsx"
        rows = [["K1", "K2"], ["sub1", "sub2"]] + [
            [i, "".join(rng.choices("abcdefghijklmnopqrstuvwxyz0123456789", k=48))]
            for i in range(2000)
        ]
        _write_xlsx(src, {"Data": rows})

        out0 = self.root / "zero"
        r0 = split_workbook(src, out0, SplitOptions(chunk_size_bytes=CAP, header_rows=0))
        collected = []
        for c in r0.chunks:
            sheet = next(iter(_read_all_rows(out0 / c["filename"]).values()))
            collected.extend(_trim(x) for x in sheet)
        self.assertEqual(r0.total_data_rows, 2002)
        self.assertEqual(len(collected), 2002)
        self.assertEqual(collected[0], ("K1", "K2"))

        out2 = self.root / "two"
        r2 = split_workbook(src, out2, SplitOptions(chunk_size_bytes=CAP, header_rows=2))
        self.assertGreater(len(r2.chunks), 1)
        for c in r2.chunks:
            sheet = next(iter(_read_all_rows(out2 / c["filename"]).values()))
            self.assertEqual(list(_trim(sheet[0])), ["K1", "K2"])
            self.assertEqual(list(_trim(sheet[1])), ["sub1", "sub2"])
        self.assertEqual(r2.total_data_rows, 2000)

    def test_small_and_large_sheets_together(self):
        import random

        rng = random.Random(5)
        src = self.root / "mixed.xlsx"
        big = [["id", "text"]] + [
            [i, "".join(rng.choices("abcdefghijklmnopqrstuvwxyz0123456789", k=48))]
            for i in range(1, 2500)
        ]
        _write_xlsx(src, {"First": [["h"], ["small"]], "Big": big, "Last": [["z"], [1]]})
        out = self.root / "mixed_split"
        result = split_workbook(src, out, SplitOptions(chunk_size_bytes=CAP))
        self.assertGreater(len(result.chunks), 1)
        first_sheets = [s["sheet_name"] for s in result.chunks[0]["sheets"]]
        self.assertEqual(first_sheets[0], "First")
        self.assertTrue(first_sheets[1].startswith("Big (p1)"))
        # Last small sheet is packed after the last big-sheet part
        last_sheets = [s["sheet_name"] for s in result.chunks[-1]["sheets"]]
        self.assertIn("Last", last_sheets)

    def test_single_oversized_row_raises(self):
        import random

        src = self.root / "huge_row.xlsx"
        rng = random.Random(1234)
        # Random text does not compress well, so this one row exceeds 64 KB.
        junk = ["".join(rng.choices("abcdefghijklmnopqrstuvwxyz0123456789", k=30000))
                for _ in range(8)]
        _write_xlsx(src, {"S": [["h"], junk]})
        out = self.root / "huge_split"
        with self.assertRaises(SplitError) as cm:
            split_workbook(src, out, SplitOptions(chunk_size_bytes=CAP))
        self.assertIn("too large", str(cm.exception))
        self.assertFalse(out.exists())

    def test_formula_cached_value_behavior(self):
        # openpyxl writes formulas without cached values, so data_only gives None
        src = self.root / "formula.xlsx"
        wb = Workbook()
        ws = wb.active
        ws.append(["a", "b", "sum"])
        ws.append([2, 3, "=A2+B2"])
        wb.save(src)
        out = self.root / "formula_split"
        split_workbook(src, out, SplitOptions(chunk_size_bytes=CAP))
        result = json.loads((out / "split-report.json").read_text(encoding="utf-8"))
        sheet = next(iter(_read_all_rows(out / result["chunks"][0]["filename"]).values()))
        self.assertIsNone(_trim(sheet[1])[2] if len(_trim(sheet[1])) > 2 else None)


class FormattingSplitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="xlsxsplit-fmt-")
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _styled_workbook(self, path: Path, n: int = 1800):
        from openpyxl.styles import Font, PatternFill

        wb = Workbook()
        ws = wb.active
        ws.title = "Report"
        ws.append(["ID", "Name", "Amount", "Double"])
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1D4ED8")
        for i in range(2, n + 2):
            ws.append([i, f"Item {i} " + ("data" * 15), float(i) * 1.25, f"=C{i}*2"])
            ws.cell(row=i, column=3).number_format = "#,##0.00"
        ws.column_dimensions["B"].width = 30
        wb.save(path)

    def test_formatting_mode_split(self):
        src = self.root / "styled.xlsx"
        self._styled_workbook(src)
        out = self.root / "styled_split"
        result = split_workbook(src, out, SplitOptions(chunk_size_bytes=CAP, mode="formatting"))
        self.assertGreater(len(result.chunks), 1)
        total_rows = 0
        for c in result.chunks:
            p = out / c["filename"]
            self.assertLessEqual(p.stat().st_size, CAP)
            wb = load_workbook(p, data_only=False)
            ws = wb.worksheets[0]
            self.assertTrue(ws.cell(row=1, column=1).font.bold)  # header style kept
            self.assertEqual(_trim([c.value for c in ws[1]]), ("ID", "Name", "Amount", "Double"))
            self.assertIn("(p", ws.title)
            if ws.max_row > 1:
                self.assertEqual(str(ws.cell(row=2, column=4).value).startswith("="), True)
                self.assertEqual(ws.cell(row=2, column=3).number_format, "#,##0.00")
                self.assertEqual(ws.column_dimensions["B"].width, 30)
            total_rows += ws.max_row - 1
            wb.close()
        self.assertEqual(total_rows, 1800)
        self.assertEqual(result.total_data_rows, 1800)
        self.assertIsNotNone(result.verification)
        self.assertTrue(result.verification["passed"], result.verification.get("issues"))
        self.assertEqual(result.verification["rows_compared"], 1800)
        self.assertGreater(result.stats.get("formula_cells_copied", 0), 0)


class CliAndValidationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="xlsxsplit-cli-")
        self.root = Path(self.tmp.name)
        self.src = self.root / "data.xlsx"
        _write_xlsx(self.src, {"S": [["k", "v"]] + [[i, "v" * 20 + str(i)] for i in range(1500)]})

    def tearDown(self):
        self.tmp.cleanup()

    def test_cli_end_to_end_and_overwrite_guard(self):
        out = self.root / "cli_out"
        code = cli.main([str(self.src), "-o", str(out), "--chunk-size", "64KB"])
        self.assertEqual(code, 0)
        first = sorted(out.glob("*-part-*.xlsx"))
        self.assertTrue(first)
        self.assertTrue((out / "split-report.json").exists())

        # Second run without --overwrite must fail and keep the files.
        code2 = cli.main([str(self.src), "-o", str(out), "--chunk-size", "64KB"])
        self.assertNotEqual(code2, 0)
        self.assertEqual(sorted(out.glob("*-part-*.xlsx")), first)

        # With --overwrite it succeeds.
        code3 = cli.main([str(self.src), "-o", str(out), "--chunk-size", "64KB", "--overwrite"])
        self.assertEqual(code3, 0)

    def test_cli_invalid_size_returns_2(self):
        self.assertEqual(cli.main([str(self.src), "--chunk-size", "nonsense"]), 2)

    def test_input_validation_errors(self):
        with self.assertRaises(SplitError):
            split_workbook(self.root / "missing.xlsx", self.root / "o1")
        xls = self.root / "legacy.xls"
        xls.write_bytes(b"not really xls")
        with self.assertRaises(SplitError) as cm:
            split_workbook(xls, self.root / "o2")
        self.assertIn(".xls", str(cm.exception))
        fake = self.root / "fake.xlsx"
        fake.write_text("hello", encoding="utf-8")
        with self.assertRaises(SplitError):
            split_workbook(fake, self.root / "o3")
        empty = self.root / "empty.xlsx"
        empty.write_bytes(b"")
        with self.assertRaises(SplitError):
            split_workbook(empty, self.root / "o4")

    def test_cancel_cleans_up(self):
        out = self.root / "cancel_out"
        ev = threading.Event()
        ev.set()
        with self.assertRaises(SplitCancelled):
            split_workbook(self.src, out, SplitOptions(chunk_size_bytes=CAP), cancel_event=ev)
        self.assertFalse(out.exists())

    def test_cancel_midway_removes_created_files(self):
        import random

        rng = random.Random(7)
        big = self.root / "big_random.xlsx"
        rows = [["k", "v"]]
        for i in range(4000):
            rows.append([i, "".join(rng.choices("abcdefghijklmnopqrstuvwxyz0123456789", k=48))])
        _write_xlsx(big, {"S": rows})
        out = self.root / "mid_cancel"
        ev = threading.Event()

        def progress(e):
            if e.get("phase") == "chunk":
                ev.set()

        with self.assertRaises(SplitCancelled):
            split_workbook(big, out, SplitOptions(chunk_size_bytes=CAP),
                           progress=progress, cancel_event=ev)
        leftover = list(out.glob("*-part-*.xlsx")) if out.exists() else []
        self.assertEqual(leftover, [])

    def test_parent_output_dir_created(self):
        out = self.root / "nested" / "out"
        res = split_workbook(self.src, out, SplitOptions(chunk_size_bytes=CAP))
        self.assertTrue(out.is_dir())
        self.assertEqual(res.output_dir, str(out))


class VerificationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="xlsxsplit-verify-")
        self.root = Path(self.tmp.name)
        self.src = self.root / "data.xlsx"
        rows = [["id", "value"]] + [[i, f"row-{i}"] for i in range(1, 400)]
        _write_xlsx(self.src, {"Data": rows})

    def tearDown(self):
        self.tmp.cleanup()

    def test_verification_passes_and_is_reported(self):
        out = self.root / "out"
        result = split_workbook(self.src, out, SplitOptions(chunk_size_bytes=CAP))
        self.assertIsNotNone(result.verification)
        self.assertTrue(result.verification["passed"], result.verification.get("issues"))
        self.assertEqual(result.verification["rows_compared"], 399)
        self.assertEqual(result.verification["chunks_checked"], len(result.chunks))
        report = json.loads((out / "split-report.json").read_text(encoding="utf-8"))
        self.assertTrue(report["verification"]["passed"])

    def test_no_verify_skips_verification(self):
        out = self.root / "out_nv"
        result = split_workbook(self.src, out, SplitOptions(chunk_size_bytes=CAP), verify=False)
        self.assertIsNone(result.verification)
        report = json.loads((out / "split-report.json").read_text(encoding="utf-8"))
        self.assertIsNone(report["verification"])

    def test_verification_detects_tampered_cell(self):
        import hashlib

        from xlsxsplit import verify_output

        rows = [["id", "value"]] + [[i, f"row-{i}"] for i in range(1, 4000)]
        big = self.root / "big.xlsx"
        _write_xlsx(big, {"Data": rows})
        out = self.root / "tampered"
        result = split_workbook(big, out, SplitOptions(chunk_size_bytes=CAP), verify=False)
        self.assertGreaterEqual(len(result.chunks), 1)
        rec = result.chunks[-1]
        chunk_path = out / rec["filename"]
        wb = load_workbook(chunk_path)
        ws = wb.worksheets[0]
        ws.cell(row=min(3, ws.max_row), column=2).value = "TAMPERED"
        wb.save(chunk_path)
        wb.close()
        # Refresh the report's size/hash for that chunk so only the row-by-row
        # comparison can catch the changed value.
        report_path = out / "split-report.json"
        report = json.loads(report_path.read_text(encoding="utf-8"))
        report["chunks"][-1]["bytes"] = chunk_path.stat().st_size
        report["chunks"][-1]["sha256"] = hashlib.sha256(chunk_path.read_bytes()).hexdigest()
        report["total_output_bytes"] = sum(c["bytes"] for c in report["chunks"])
        report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        vres = verify_output(big, out)
        self.assertFalse(vres.passed)
        self.assertTrue(
            any("differs at column" in issue for issue in vres.issues), vres.issues[:5]
        )

    def test_verify_detects_missing_chunk_file(self):
        from xlsxsplit import verify_output

        out = self.root / "missing"
        result = split_workbook(self.src, out, SplitOptions(chunk_size_bytes=CAP))
        (out / result.chunks[0]["filename"]).unlink()
        vres = verify_output(self.src, out)
        self.assertFalse(vres.passed)
        self.assertTrue(any("missing" in issue for issue in vres.issues), vres.issues)

    def test_cli_verify_subcommand_and_exit_codes(self):
        out = self.root / "cli_v"
        code = cli.main([str(self.src), "-o", str(out), "--chunk-size", "64KB", "--no-verify"])
        self.assertEqual(code, 0)
        self.assertEqual(cli.main(["verify", str(self.src), str(out)]), 0)
        chunk = next(out.glob("*-part-*.xlsx"))
        with open(chunk, "ab") as fh:
            fh.write(b"extra")
        self.assertEqual(cli.main(["verify", str(self.src), str(out)]), 1)


class PromptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="xlsxsplit-prompt-")
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _random_rows(self, n=2500):
        import random

        rng = random.Random(21)
        rows = [["Order ID", "Customer", "Amount", "Ordered At", "Paid", "Notes"]]
        for i in range(2, n + 2):
            rows.append([
                i,
                "Cust " + "".join(rng.choices("abcdefghijklmnopqrstuvwxyz", k=24)),
                float(i) * 1.5,
                dt.datetime(2026, 1, 1, 8, 0) + dt.timedelta(minutes=i),
                i % 2 == 0,
                "".join(rng.choices("0123456789abcdef", k=36)),
            ])
        return rows

    def test_prompt_file_written_in_values_mode(self):
        src = self.root / "orders.xlsx"
        _write_xlsx(src, {"Orders": self._random_rows()})
        out = self.root / "orders_split"
        result = split_workbook(
            src, out,
            SplitOptions(chunk_size_bytes=CAP, mode="values", header_rows=1,
                         prompt_goal="Summarise sales by month and list outliers."),
        )
        self.assertGreater(len(result.chunks), 1)
        prompt_path = result.prompt_path
        self.assertEqual(prompt_path, str(out / "chatgpt-prompt.txt"))
        self.assertTrue((out / "chatgpt-prompt.txt").exists())
        text = (out / "chatgpt-prompt.txt").read_text(encoding="utf-8")
        report = json.loads((out / "split-report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["prompt_path"], prompt_path)

        self.assertIn("orders.xlsx", text)
        self.assertIn(f"split into {len(result.chunks)} file(s)", text)
        for c in result.chunks:
            self.assertIn(c["filename"], text)
        self.assertIn('sheet "Orders"', text)
        self.assertIn("source rows 2-", text)
        self.assertIn("data rows)", text)
        self.assertIn(
            "Sheet \"Orders\": Order ID, Customer, Amount, Ordered At, Paid, Notes", text
        )
        self.assertIn("the top header row is repeated at the start of every part", text)
        self.assertIn("Summarise sales by month and list outliers.", text)
        self.assertNotIn("[Replace this line", text)
        self.assertIn("Rules for your answer:", text)
        self.assertIn(f"Note: I have {len(result.chunks)} parts in total.", text)

    def test_prompt_placeholder_and_multirow_header(self):
        src = self.root / "heads.xlsx"
        rows = [["K1", "K2", None], ["sub1", "sub2", None]] + [[i, f"v{i}", None] for i in range(30)]
        _write_xlsx(src, {"Data": rows})
        out = self.root / "heads_split"
        result = split_workbook(
            src, out, SplitOptions(chunk_size_bytes=CAP, header_rows=2),
        )
        text = Path(result.prompt_path).read_text(encoding="utf-8")
        self.assertIn('Sheet "Data": K1 / sub1, K2 / sub2', text)
        self.assertIn("[Replace this line with your request.", text)
        self.assertIn("the top 2 header rows are repeated", text)

        out0 = self.root / "heads_zero"
        result0 = split_workbook(
            src, out0, SplitOptions(chunk_size_bytes=CAP, header_rows=0),
        )
        text0 = Path(result0.prompt_path).read_text(encoding="utf-8")
        self.assertIn("header rows were set to 0", text0)
        self.assertNotIn('Sheet "Data":', text0)

    def test_prompt_lists_every_sheet_and_works_in_formatting_mode(self):
        src = self.root / "multi.xlsx"
        _write_xlsx(src, {
            "Sales": [["Region", "Revenue"], ["North", 100.5], ["South", 200.25]],
            "Returns": [["Ticket", "Reason"], [1, "broken"], [2, "late"]],
        })
        out = self.root / "multi_split"
        result = split_workbook(
            src, out,
            SplitOptions(chunk_size_bytes=CAP, mode="formatting", header_rows=1),
        )
        self.assertEqual(result.mode, "formatting")
        text = Path(result.prompt_path).read_text(encoding="utf-8")
        self.assertIn('Sheet "Sales": Region, Revenue', text)
        self.assertIn('Sheet "Returns": Ticket, Reason', text)
        self.assertIn("best effort", text)
        self.assertEqual(text.count(result.chunks[0]["filename"]), 1)

    def test_cli_prompt_goal_and_overwrite(self):
        src = self.root / "cli_prompt.xlsx"
        _write_xlsx(src, {"S": [["col_a", "col_b"], [1, "x"], [2, "y"]]})
        out = self.root / "cli_prompt_out"
        code = cli.main([
            str(src), "-o", str(out), "--chunk-size", "64KB",
            "--prompt-goal", "Find duplicate rows", "--no-verify",
        ])
        self.assertEqual(code, 0)
        prompt = (out / "chatgpt-prompt.txt").read_text(encoding="utf-8")
        self.assertIn("Find duplicate rows", prompt)
        self.assertIn("col_a, col_b", prompt)
        # --overwrite replaces the prompt with the new goal
        code2 = cli.main([
            str(src), "-o", str(out), "--chunk-size", "64KB",
            "--prompt-goal", "Build a summary table", "--no-verify", "--overwrite",
        ])
        self.assertEqual(code2, 0)
        prompt2 = (out / "chatgpt-prompt.txt").read_text(encoding="utf-8")
        self.assertIn("Build a summary table", prompt2)
        self.assertNotIn("Find duplicate rows", prompt2)

    def test_columns_from_header_rows(self):
        from xlsxsplit import columns_from_header_rows

        self.assertEqual(columns_from_header_rows([["a", "b", None, None]]), ["a", "b"])
        self.assertEqual(
            columns_from_header_rows([["Q1", "Q1", None], ["Sales", "Costs", None]]),
            ["Q1 / Sales", "Q1 / Costs"],
        )
        self.assertEqual(columns_from_header_rows([["Same", "Same"], ["Same", "Other"]]),
                         ["Same", "Same / Other"])
        self.assertEqual(columns_from_header_rows([]), [])
        self.assertEqual(columns_from_header_rows([[None, None]]), [])


class GuiConstructionTests(unittest.TestCase):
    def test_gui_constructs(self):
        try:
            import tkinter as tk
            root = tk.Tk()
        except Exception as exc:  # headless environment
            self.skipTest(f"Tk not available: {exc}")
        try:
            root.withdraw()
            from xlsxsplit.gui import SplitterApp
            app = SplitterApp(root)
            self.assertEqual(app.size_var.get(), "90")
            self.assertIn("Values only", app.mode_var.get())
            self.assertTrue(app.verify_var.get())
            self.assertEqual(app.goal_var.get(), "")
            self.assertEqual(str(app.copy_btn["state"]), "disabled")
            self.assertIsNotNone(app.goal_entry)
            root.update_idletasks()
        finally:
            root.destroy()

    def test_gui_start_splits_and_copies_prompt(self):
        try:
            import tkinter as tk
            root = tk.Tk()
        except Exception as exc:  # headless environment
            self.skipTest(f"Tk not available: {exc}")
        from tkinter import messagebox

        messages = []
        orig = (messagebox.showinfo, messagebox.showwarning, messagebox.showerror)
        messagebox.showinfo = lambda *a, **k: messages.append(("info", a))
        messagebox.showwarning = lambda *a, **k: messages.append(("warning", a))
        messagebox.showerror = lambda *a, **k: messages.append(("error", a))
        try:
            with tempfile.TemporaryDirectory(prefix="xlsxsplit-gui-") as td:
                root_dir = Path(td)
                src = root_dir / "gui.xlsx"
                _write_xlsx(src, {"S": [["a", "b"], [1, "x"], [2, "y"]]})
                out = root_dir / "gui_split"
                root.withdraw()
                from xlsxsplit.gui import SplitterApp

                app = SplitterApp(root)
                app.input_var.set(str(src))
                app.output_var.set(str(out))
                app.size_var.set("1")
                app.headers_var.set("1")
                app.verify_var.set(False)
                app.goal_var.set("Count rows in this GUI test.")
                app.start()
                deadline = time.monotonic() + 60
                while app._last_result is None and time.monotonic() < deadline:
                    root.update()
                    if any(m[0] == "error" for m in messages):
                        break
                    time.sleep(0.02)
                self.assertIsNotNone(app._last_result, messages)
                result = app._last_result
                self.assertIsNone(result.verification)
                self.assertTrue(Path(result.prompt_path).exists())
                prompt = Path(result.prompt_path).read_text(encoding="utf-8")
                self.assertIn("Count rows in this GUI test.", prompt)
                self.assertEqual(str(app.copy_btn["state"]), "normal")
                app.copy_prompt()
                root.update()
                self.assertEqual(root.clipboard_get(), prompt)
                self.assertNotIn("error", [m[0] for m in messages])
                root.update_idletasks()
        finally:
            messagebox.showinfo, messagebox.showwarning, messagebox.showerror = orig
            try:
                root.destroy()
            except Exception:
                pass


if __name__ == "__main__":
    unittest.main(verbosity=2)
