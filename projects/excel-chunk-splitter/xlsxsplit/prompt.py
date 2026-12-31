"""Build a ready-to-paste ChatGPT prompt from a split report.

The generated text already contains everything a user would normally look up
by hand: the ordered list of chunk files, their sizes, sheet names, source row
ranges, data-row counts, and the column headers from the top of each worksheet.
The user can paste it into ChatGPT together with the first uploaded part.
"""

from __future__ import annotations

from pathlib import Path


def _fmt_bytes(n) -> str:
    try:
        n = int(n)
    except (TypeError, ValueError):
        return "unknown size"
    if n >= 1024 * 1024:
        return f"{n / (1024 * 1024):.2f} MB"
    if n >= 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n} bytes"


def columns_from_header_rows(header_rows) -> list[str]:
    """Combine one or more header rows into a list of column names.

    With a single header row the names are the row's non-empty cell values.
    With multiple header rows, values in the same column are joined with " / ".
    Trailing empty columns are dropped.
    """
    if not header_rows:
        return []
    width = max((len(r) for r in header_rows), default=0)
    columns: list[str] = []
    for idx in range(width):
        parts: list[str] = []
        for row in header_rows:
            value = row[idx] if idx < len(row) else None
            if value is None:
                continue
            text = str(value).strip()
            if text and text not in parts:
                parts.append(text)
        columns.append(" / ".join(parts))
    while columns and not columns[-1]:
        columns.pop()
    return columns


def build_chatgpt_prompt(report: dict, headers_by_sheet: dict, goal: str = "") -> str:
    """Return the prompt text for a split result.

    report        -- the split report dict (SplitResult.to_dict())
    headers_by_sheet -- {sheet title: [header row values, ...]} in workbook order
    goal          -- optional user request placed under "What I want you to do"
    """
    chunks = report.get("chunks", []) or []
    header_rows = int(report.get("header_rows", 0) or 0)
    mode = report.get("mode", "values")
    n = len(chunks)

    lines: list[str] = []
    lines.append(
        f"You are analysing an Excel dataset that I split into {n} file(s) so it fits "
        "upload size limits."
    )
    lines.append(
        "The files are consecutive parts of ONE dataset; keep their order in mind when "
        "you reason about it."
    )
    lines.append("")
    source_name = Path(str(report.get("input_path", "workbook.xlsx"))).name
    lines.append(f"Source file: {source_name}")
    if report.get("input_bytes"):
        lines.append(f"Original size: {_fmt_bytes(report['input_bytes'])}")
    if report.get("chunk_size_bytes"):
        lines.append(f"Maximum size per part: {_fmt_bytes(report['chunk_size_bytes'])}")
    if mode == "values":
        lines.append(
            "Split mode: values only (cell styling and formulas were removed; text, "
            "numbers, booleans and dates are kept)"
        )
    else:
        lines.append(
            "Split mode: keep formatting, best effort (cell values, formula text and "
            "styling were copied; formulas spanning parts may not recalculate)"
        )
    lines.append("")
    lines.append("Parts to upload (upload them in this order, one file per message):")
    for i, chunk in enumerate(chunks, start=1):
        bits = []
        for sheet in chunk.get("sheets", []) or []:
            seg = f'sheet "{sheet.get("source_sheet")}"'
            if sheet.get("part", 1) > 1:
                seg += f' [part {sheet["part"]}]'
            first = sheet.get("source_first_row")
            last = sheet.get("source_last_row")
            rows = sheet.get("data_rows", 0)
            if rows and first is not None:
                seg += f", source rows {first}-{last} ({rows:,} data rows)"
            elif rows == 0 and first is None:
                seg += " (headers only, no data rows)"
            else:
                seg += f", {rows:,} data rows"
            bits.append(seg)
        desc = "; ".join(bits) if bits else "no sheets listed"
        lines.append(
            f"  {i}. {chunk.get('filename', 'unknown')} "
            f"({_fmt_bytes(chunk.get('bytes', 0))}) - {desc}"
        )
    lines.append("")

    if header_rows <= 0:
        lines.append(
            "Columns: no header rows were repeated in the chunks (header rows were set "
            "to 0), so column names are not available."
        )
    else:
        if header_rows == 1:
            lines.append(
                "Columns (the top header row is repeated at the start of every part):"
            )
        else:
            lines.append(
                f"Columns (the top {header_rows} header rows are repeated at the start of "
                "every part):"
            )
        for sheet_title, header_values in (headers_by_sheet or {}).items():
            columns = columns_from_header_rows(header_values)
            if columns:
                lines.append(f'  Sheet "{sheet_title}": ' + ", ".join(columns))
            else:
                lines.append(f'  Sheet "{sheet_title}": (header row(s) are empty)')
    lines.append("")

    lines.append("What I want you to do:")
    goal_text = (goal or "").strip()
    if goal_text:
        lines.append(goal_text)
    else:
        lines.append(
            "[Replace this line with your request. Examples: \"Summarise the dataset and "
            "list the main trends.\" \"Find missing values, duplicates and unusual numbers.\" "
            "\"Suggest three charts that would explain this data.\"]"
        )
    lines.append("")
    lines.append("Rules for your answer:")
    lines.append(
        "- Use only the uploaded parts as data; say clearly if something is missing or if "
        "a part has not been uploaded yet."
    )
    lines.append(
        "- When you state totals or counts, mention which part(s) they are based on."
    )
    lines.append(
        "- If you need rows that are not in the files you have, ask me to upload the next part."
    )
    if n > 1:
        lines.append("")
        lines.append(
            f"Note: I have {n} parts in total. Attach them to this conversation in order; "
            "do not assume rows from a part you have not seen."
        )
    return "\n".join(lines) + "\n"
