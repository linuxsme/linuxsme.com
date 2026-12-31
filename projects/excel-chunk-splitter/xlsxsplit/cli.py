"""Command-line interface for the Excel Chunk Splitter."""

from __future__ import annotations

import argparse
import sys

from .core import (
    DEFAULT_CHUNK_SIZE,
    SplitCancelled,
    SplitError,
    SplitOptions,
    parse_size,
    split_workbook,
    __version__,
)

MIB = 1024 * 1024


def _fmt_size(n: int) -> str:
    if n >= MIB:
        return f"{n / MIB:.2f} MB"
    return f"{n / 1024:.1f} KB"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m xlsxsplit",
        description=(
            "Split a large Excel .xlsx/.xlsm workbook into smaller .xlsx files "
            "that stay under a size limit (default 90MB). By default the output "
            "is then verified cell-by-cell against the source."
        ),
        epilog=(
            "Examples:\n"
            "  python -m xlsxsplit big.xlsx\n"
            "  python -m xlsxsplit big.xlsx --chunk-size 90MB --mode values\n"
            "  python -m xlsxsplit big.xlsx -o D:\\splits --mode formatting\n"
            "  python -m xlsxsplit big.xlsx --prompt-goal \"Summarise sales by month\"\n"
            "  python -m xlsxsplit verify big.xlsx big_split\n"
            "  python -m xlsxsplit --gui\n"
            "\nRun without arguments to open the graphical interface.\n"
            "After splitting, a ready-to-paste ChatGPT prompt is written to\n"
            "chatgpt-prompt.txt in the output folder (part list, row ranges and columns)."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("input", nargs="?",
                   help="Input .xlsx or .xlsm file. Omit (or use --gui) for the GUI. "
                        "Use 'verify INPUT OUTPUT_DIR' to verify an existing split.")
    p.add_argument("-o", "--output-dir", default=None,
                   help="Folder for the output chunks. Default: <input name>_split "
                        "next to the input file.")
    p.add_argument("--chunk-size", default=DEFAULT_CHUNK_SIZE,
                   help="Maximum size per output file, e.g. 90MB, 64KB or 95000000. "
                        f"Default: {DEFAULT_CHUNK_SIZE}. MB means 1,048,576 bytes.")
    p.add_argument("--mode", choices=["values", "formatting"], default="values",
                   help="values: fast streaming, keeps data and dates, drops styling/"
                        "formulas (default). formatting: slow best-effort style/formula "
                        "copy that loads the whole workbook in memory.")
    p.add_argument("--header-rows", type=int, default=1,
                   help="How many top rows to repeat in every chunk of a split sheet. "
                        "Default: 1. Use 0 for data with no header row.")
    p.add_argument("--overwrite", action="store_true",
                   help="Replace earlier <name>-part-NNN.xlsx files, split-report.json "
                        "and chatgpt-prompt.txt in the output folder.")
    p.add_argument("--prompt-goal", default="",
                   help="Optional request to put in the generated chatgpt-prompt.txt, e.g. "
                        "\"Summarise sales by month\". Without it the prompt contains a "
                        "placeholder you can edit before pasting into ChatGPT.")
    p.add_argument("--no-verify", action="store_true",
                   help="Skip the post-split verification pass. Verification re-reads "
                        "the source and every chunk to confirm no data was lost; it "
                        "roughly doubles processing time on large files.")
    p.add_argument("--gui", action="store_true", help="Open the graphical interface.")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def _make_progress_printer():
    last_state = {"sheet": None, "verified": False}

    def progress(event: dict) -> None:
        phase = event.get("phase")
        if phase == "sheet":
            sheet = event.get("sheet")
            if sheet != last_state["sheet"]:
                last_state["sheet"] = sheet
                print(
                    f"Reading sheet {event['sheet_index']}/{event['sheet_count']}: "
                    f"{sheet}",
                    flush=True,
                )
        elif phase == "chunk":
            rec = event["record"]
            pieces = []
            for s in rec["sheets"]:
                rows = s["data_rows"]
                pieces.append(f"{s['sheet_name']} ({rows:,} data rows)")
            print(
                f"  wrote {rec['filename']}  {_fmt_size(rec['bytes'])}  "
                + "; ".join(pieces),
                flush=True,
            )
        elif phase == "verify":
            if event.get("message"):
                print(event["message"], flush=True)

    return progress


def print_verification(v: dict) -> None:
    status = "PASSED" if v.get("passed") else "FAILED"
    print(f"Verification: {status}"
          + (f"  ({v.get('mode')} mode, {v.get('elapsed_seconds', 0):.1f} s)" if v.get("mode") else ""))
    print(f"  Chunks checked: {v.get('chunks_checked', 0)}  |  "
          f"Sheets compared: {v.get('sheets_checked', 0)}  |  "
          f"Data rows compared: {v.get('rows_compared', 0):,}")
    for warning in v.get("warnings", []) or []:
        print(f"  Warning: {warning}")
    issues = v.get("issues", []) or []
    for issue in issues:
        print(f"  Issue: {issue}")
    if v.get("error"):
        print(f"  Error: {v['error']}")


def print_result(result) -> None:
    print()
    print("Done.")
    print(f"  Input:        {result.input_path} ({_fmt_size(result.input_bytes)})")
    print(f"  Mode:         {result.mode}"
          + (" (values only)" if result.mode == "values" else " (best effort formatting)"))
    print(f"  Size cap:     {_fmt_size(result.chunk_size_bytes)} per file")
    print(f"  Header rows:  {result.header_rows}")
    print(f"  Output:       {result.output_dir}")
    print(f"  Chunks:       {len(result.chunks)} file(s), "
          f"{_fmt_size(result.total_output_bytes)} total")
    print(f"  Data rows:    {result.total_data_rows:,}")
    print(f"  Elapsed:      {result.elapsed_seconds:.1f} s")
    print()
    for c in result.chunks:
        desc = ", ".join(
            f"{s['source_sheet']}"
            + (f" [p{s['part']}]" if s["part"] > 1 or s["sheet_name"] != s["source_sheet"]
               else "")
            + f" rows "
            + (f"{s['source_first_row']}-{s['source_last_row']}"
               if s["source_first_row"] else "header only")
            for s in c["sheets"]
        )
        print(f"  {c['filename']:<34} {_fmt_size(c['bytes']):>10}  {desc}")
    if result.warnings:
        print()
        for w in result.warnings:
            print(f"Warning: {w}")
    if result.verification:
        print()
        print_verification(result.verification)
    print()
    print(f"Report saved to: {result.report_path}")
    if result.prompt_path:
        print(f"ChatGPT prompt saved to: {result.prompt_path}")
        print("  Open that file, copy its text and paste it into ChatGPT with your first upload.")


def _verify_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m xlsxsplit verify",
        description=(
            "Verify an existing split output folder: re-read the source workbook "
            "and every chunk, compare headers and every data row cell by cell, "
            "and check sizes and SHA-256 hashes against split-report.json."
        ),
    )
    p.add_argument("input", help="Original .xlsx/.xlsm source workbook")
    p.add_argument("output_dir", help="Folder produced by a previous split (contains split-report.json)")
    return p


def _verify_main(argv) -> int:
    from .verify import verify_output

    args = _verify_parser().parse_args(argv)
    try:
        vres = verify_output(args.input, args.output_dir)
    except SplitError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        return 130
    except Exception as exc:
        print(f"Unexpected error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 3
    print_verification(vres.to_dict())
    return 0 if vres.passed else 1


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "verify":
        return _verify_main(argv[1:])

    parser = build_parser()
    args = parser.parse_args(argv)

    if args.gui or args.input is None:
        from .gui import run_gui
        return run_gui()

    try:
        chunk_size = parse_size(args.chunk_size)
        options = SplitOptions(
            chunk_size_bytes=chunk_size,
            mode=args.mode,
            header_rows=args.header_rows,
            overwrite=args.overwrite,
            prompt_goal=args.prompt_goal,
        )
        options.validate()
    except SplitError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    try:
        result = split_workbook(
            args.input,
            output_dir=args.output_dir,
            options=options,
            progress=_make_progress_printer(),
            verify=not args.no_verify,
        )
    except SplitCancelled:
        print("Cancelled.", file=sys.stderr)
        return 130
    except SplitError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        return 130
    except Exception as exc:  # unexpected: still show a concise error
        print(f"Unexpected error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 3

    print_result(result)
    if result.verification is not None and not result.verification.get("passed"):
        print("VERIFICATION FAILED - do not use these chunks until the issues above are resolved.",
              file=sys.stderr)
        return 4
    return 0


if __name__ == "__main__":
    sys.exit(main())
