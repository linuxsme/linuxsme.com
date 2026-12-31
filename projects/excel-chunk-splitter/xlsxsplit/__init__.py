"""Excel Chunk Splitter: split large .xlsx workbooks into smaller files.

Typical use:
    python -m xlsxsplit --gui
    python -m xlsxsplit "big-report.xlsx" --chunk-size 90MB
    python -m xlsxsplit verify "big-report.xlsx" "big-report_split"
"""

from .core import (
    DEFAULT_CHUNK_SIZE,
    MIN_CHUNK_BYTES,
    SplitCancelled,
    SplitError,
    SplitOptions,
    SplitResult,
    parse_size,
    split_workbook,
    __version__,
)
from .verify import VerificationResult, verify_output
from .prompt import build_chatgpt_prompt, columns_from_header_rows

__all__ = [
    "DEFAULT_CHUNK_SIZE",
    "MIN_CHUNK_BYTES",
    "SplitCancelled",
    "SplitError",
    "SplitOptions",
    "SplitResult",
    "VerificationResult",
    "build_chatgpt_prompt",
    "columns_from_header_rows",
    "parse_size",
    "split_workbook",
    "verify_output",
    "__version__",
]
