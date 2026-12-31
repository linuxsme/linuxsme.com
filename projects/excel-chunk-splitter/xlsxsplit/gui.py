"""Tkinter desktop interface for the Excel Chunk Splitter."""

from __future__ import annotations

import os
import queue
import threading
import sys

from .core import (
    SplitCancelled,
    SplitError,
    SplitOptions,
    parse_size,
    split_workbook,
    __version__,
)

MIB = 1024 * 1024
MODE_VALUES = "Values only - fast (recommended for GPT)"
MODE_FORMATTING = "Keep formatting - slow, best effort"


def _fmt_size(n: int) -> str:
    if n >= MIB:
        return f"{n / MIB:.2f} MB"
    return f"{n / 1024:.1f} KB"


class SplitterApp:
    def __init__(self, root):
        import tkinter as tk
        from tkinter import ttk

        self.tk = tk
        self.root = root
        root.title(f"Excel Chunk Splitter {__version__}")
        root.minsize(760, 560)

        self.input_var = tk.StringVar()
        self.output_var = tk.StringVar()
        self.size_var = tk.StringVar(value="90")
        self.mode_var = tk.StringVar(value=MODE_VALUES)
        self.headers_var = tk.StringVar(value="1")
        self.overwrite_var = tk.BooleanVar(value=False)
        self.verify_var = tk.BooleanVar(value=True)
        self.goal_var = tk.StringVar(value="")
        self.status_var = tk.StringVar(value="Choose a large .xlsx file to begin.")
        self._queue: "queue.Queue[dict]" = queue.Queue()
        self._worker: threading.Thread | None = None
        self._cancel = threading.Event()
        self._polling = False
        self._last_result = None
        self._last_prompt_text: str | None = None

        pad = {"padx": 10, "pady": 6}
        frame = ttk.Frame(root, padding=12)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)

        ttk.Label(frame, text="Excel file (.xlsx / .xlsm):").grid(row=0, column=0, sticky="w", **pad)
        self.input_entry = ttk.Entry(frame, textvariable=self.input_var)
        self.input_entry.grid(row=0, column=1, sticky="ew", **pad)
        self.browse_in_btn = ttk.Button(frame, text="Browse...", command=self.browse_input)
        self.browse_in_btn.grid(row=0, column=2, **pad)

        ttk.Label(frame, text="Output folder:").grid(row=1, column=0, sticky="w", **pad)
        self.output_entry = ttk.Entry(frame, textvariable=self.output_var)
        self.output_entry.grid(row=1, column=1, sticky="ew", **pad)
        self.browse_out_btn = ttk.Button(frame, text="Browse...", command=self.browse_output)
        self.browse_out_btn.grid(row=1, column=2, **pad)

        opts = ttk.LabelFrame(frame, text="Options", padding=10)
        opts.grid(row=2, column=0, columnspan=3, sticky="ew", padx=10, pady=10)
        opts.columnconfigure(1, weight=1)

        ttk.Label(opts, text="Max size per output file (MB):").grid(row=0, column=0, sticky="w", padx=6, pady=4)
        self.size_spin = ttk.Spinbox(opts, from_=1, to=99, increment=1, width=8,
                                     textvariable=self.size_var)
        self.size_spin.grid(row=0, column=1, sticky="w", padx=6, pady=4)
        ttk.Label(opts, text="Default 90 MB keeps files safely below a 100 MB upload limit.").grid(
            row=0, column=2, sticky="w", padx=6, pady=4)

        ttk.Label(opts, text="Mode:").grid(row=1, column=0, sticky="w", padx=6, pady=4)
        self.mode_box = ttk.Combobox(
            opts, textvariable=self.mode_var, state="readonly",
            values=[MODE_VALUES, MODE_FORMATTING],
        )
        self.mode_box.grid(row=1, column=1, columnspan=2, sticky="ew", padx=6, pady=4)

        ttk.Label(opts, text="Header rows to repeat:").grid(row=2, column=0, sticky="w", padx=6, pady=4)
        self.headers_spin = ttk.Spinbox(opts, from_=0, to=20, increment=1, width=8,
                                        textvariable=self.headers_var)
        self.headers_spin.grid(row=2, column=1, sticky="w", padx=6, pady=4)

        self.overwrite_check = ttk.Checkbutton(
            opts, text="Overwrite earlier split files in the output folder",
            variable=self.overwrite_var,
        )
        self.overwrite_check.grid(row=3, column=0, columnspan=3, sticky="w", padx=6, pady=4)

        self.verify_check = ttk.Checkbutton(
            opts, text="Verify after splitting: re-read source and chunks to confirm no data was lost (adds time)",
            variable=self.verify_var,
        )
        self.verify_check.grid(row=4, column=0, columnspan=3, sticky="w", padx=6, pady=4)

        ttk.Label(opts, text="Your goal for ChatGPT (optional):").grid(
            row=5, column=0, sticky="w", padx=6, pady=4)
        self.goal_entry = ttk.Entry(opts, textvariable=self.goal_var)
        self.goal_entry.grid(row=5, column=1, columnspan=2, sticky="ew", padx=6, pady=4)
        ttk.Label(
            opts,
            text="Used in chatgpt-prompt.txt, e.g. \"Summarise sales by month\". Leave empty to edit a placeholder later.",
            foreground="#4b5563",
        ).grid(row=6, column=0, columnspan=3, sticky="w", padx=6, pady=(0, 2))

        self.progress = ttk.Progressbar(frame, mode="indeterminate")
        self.progress.grid(row=3, column=0, columnspan=3, sticky="ew", padx=10, pady=(4, 2))

        self.status_label = ttk.Label(frame, textvariable=self.status_var)
        self.status_label.grid(row=4, column=0, columnspan=3, sticky="w", padx=10, pady=(0, 6))

        btns = ttk.Frame(frame)
        btns.grid(row=5, column=0, columnspan=3, sticky="ew", padx=10, pady=4)
        self.start_btn = ttk.Button(btns, text="Split file", command=self.start)
        self.start_btn.pack(side="left")
        self.cancel_btn = ttk.Button(btns, text="Cancel", command=self.cancel, state="disabled")
        self.cancel_btn.pack(side="left", padx=6)
        self.open_btn = ttk.Button(btns, text="Open output folder", command=self.open_output,
                                   state="disabled")
        self.open_btn.pack(side="left", padx=6)
        self.copy_btn = ttk.Button(btns, text="Copy ChatGPT prompt", command=self.copy_prompt,
                                   state="disabled")
        self.copy_btn.pack(side="left", padx=6)
        self.close_btn = ttk.Button(btns, text="Close", command=self.close)
        self.close_btn.pack(side="right")

        log_frame = ttk.LabelFrame(frame, text="Log", padding=6)
        log_frame.grid(row=6, column=0, columnspan=3, sticky="nsew", padx=10, pady=(6, 4))
        frame.rowconfigure(6, weight=1)
        log_frame.rowconfigure(0, weight=1)
        log_frame.columnconfigure(0, weight=1)
        self.log_text = tk.Text(log_frame, height=10, wrap="word", state="disabled")
        self.log_text.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(log_frame, command=self.log_text.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.log_text.configure(yscrollcommand=scroll.set)

        root.protocol("WM_DELETE_WINDOW", self.close)

    # -- helpers ---------------------------------------------------------
    def log(self, message: str) -> None:
        self.log_text.configure(state="normal")
        self.log_text.insert("end", message + "\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def browse_input(self) -> None:
        from tkinter import filedialog

        path = filedialog.askopenfilename(
            title="Choose an Excel file",
            filetypes=[("Excel workbooks", "*.xlsx *.xlsm"), ("All files", "*.*")],
        )
        if path:
            self.input_var.set(path)
            if not self.output_var.get().strip():
                base = os.path.splitext(path)[0]
                self.output_var.set(base + "_split")

    def browse_output(self) -> None:
        from tkinter import filedialog

        path = filedialog.askdirectory(title="Choose an output folder")
        if path:
            self.output_var.set(path)

    def _selected_mode(self) -> str:
        return "formatting" if self.mode_var.get() == MODE_FORMATTING else "values"

    def start(self) -> None:
        from tkinter import messagebox

        if self._worker is not None and self._worker.is_alive():
            return
        input_path = self.input_var.get().strip().strip('"')
        if not input_path:
            messagebox.showwarning("Missing file", "Choose the Excel file you want to split.")
            return
        try:
            size_mb = float(self.size_var.get().strip())
            if size_mb <= 0:
                raise ValueError
            chunk_bytes = int(size_mb * MIB)
        except ValueError:
            messagebox.showwarning("Invalid size", "Enter the maximum size in MB as a number, e.g. 90.")
            return
        try:
            header_rows = int(self.headers_var.get().strip())
        except ValueError:
            messagebox.showwarning("Invalid header rows", "Header rows must be 0 or a whole number.")
            return
        options = SplitOptions(
            chunk_size_bytes=chunk_bytes,
            mode=self._selected_mode(),
            header_rows=header_rows,
            overwrite=bool(self.overwrite_var.get()),
            prompt_goal=self.goal_var.get().strip(),
        )
        try:
            options.validate()
        except SplitError as exc:
            messagebox.showwarning("Invalid options", str(exc))
            return

        output_dir = self.output_var.get().strip().strip('"') or None
        if output_dir is None:
            output_dir = os.path.splitext(input_path)[0] + "_split"
            self.output_var.set(output_dir)

        self._last_result = None
        self._last_prompt_text = None
        self._cancel = threading.Event()
        self.start_btn.configure(state="disabled")
        self.cancel_btn.configure(state="normal")
        self.open_btn.configure(state="disabled")
        self.copy_btn.configure(state="disabled")
        self.progress.start(12)
        self.status_var.set("Starting...")
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")
        self.log(f"Input: {input_path}")
        self.log(f"Output folder: {output_dir}")
        self.log(f"Limit: {size_mb:g} MB per file | Mode: {options.mode} | Header rows: {header_rows}")
        verify_flag = bool(self.verify_var.get())
        self.log(f"Verify after splitting: {'yes' if verify_flag else 'no'}")
        if options.prompt_goal:
            self.log(f"ChatGPT prompt goal: {options.prompt_goal}")

        def worker():
            try:
                result = split_workbook(
                    input_path,
                    output_dir=output_dir,
                    options=options,
                    progress=lambda ev: self._queue.put({"type": "event", "event": ev}),
                    cancel_event=self._cancel,
                    verify=verify_flag,
                )
                self._queue.put({"type": "done", "result": result})
            except SplitCancelled:
                self._queue.put({"type": "cancelled"})
            except SplitError as exc:
                self._queue.put({"type": "error", "message": str(exc)})
            except Exception as exc:  # unexpected
                self._queue.put({"type": "error", "message": f"{type(exc).__name__}: {exc}"})

        self._worker = threading.Thread(target=worker, daemon=True)
        self._worker.start()
        if not self._polling:
            self._polling = True
            self.root.after(100, self._poll)

    def cancel(self) -> None:
        if self._worker is not None and self._worker.is_alive():
            self._cancel.set()
            self.status_var.set("Cancelling after the current row...")
            self.cancel_btn.configure(state="disabled")

    def copy_prompt(self) -> None:
        from tkinter import messagebox

        text = self._last_prompt_text
        if not text:
            messagebox.showwarning(
                "No prompt yet",
                "Finish a split first; chatgpt-prompt.txt is written when splitting completes.",
            )
            return
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self.root.update()
        except Exception as exc:
            self.log(f"Could not copy prompt: {exc}")
            messagebox.showerror("Copy failed", str(exc))
            return
        self.status_var.set("ChatGPT prompt copied to the clipboard - paste it with your first upload.")
        self.log("ChatGPT prompt copied to the clipboard.")

    def open_output(self) -> None:
        if self._last_result is not None:
            try:
                if sys.platform.startswith("win"):
                    os.startfile(self._last_result.output_dir)  # type: ignore[attr-defined]
                return
            except Exception as exc:
                self.log(f"Could not open folder: {exc}")

    def close(self) -> None:
        if self._worker is not None and self._worker.is_alive():
            self._cancel.set()
        self.root.destroy()

    # -- queue polling ----------------------------------------------------
    def _poll(self) -> None:
        try:
            while True:
                msg = self._queue.get_nowait()
                kind = msg.get("type")
                if kind == "event":
                    self._handle_event(msg["event"])
                elif kind == "done":
                    self._finish_done(msg["result"])
                elif kind == "error":
                    self._finish_error(msg["message"])
                elif kind == "cancelled":
                    self._finish_cancelled()
        except queue.Empty:
            pass
        if self._worker is not None and self._worker.is_alive():
            self.root.after(100, self._poll)
        else:
            # Drain anything posted just before the thread exited.
            try:
                while True:
                    msg = self._queue.get_nowait()
                    kind = msg.get("type")
                    if kind == "done":
                        self._finish_done(msg["result"])
                    elif kind == "error":
                        self._finish_error(msg["message"])
                    elif kind == "cancelled":
                        self._finish_cancelled()
            except queue.Empty:
                pass
            self._polling = False

    def _handle_event(self, ev: dict) -> None:
        phase = ev.get("phase")
        if phase == "sheet":
            rows = ev.get("rows", 0)
            self.status_var.set(
                f"Sheet {ev['sheet_index']}/{ev['sheet_count']}: {ev['sheet']} - "
                f"{rows:,} rows processed, {ev['chunks']} chunk(s) written"
            )
        elif phase == "chunk":
            rec = ev["record"]
            desc = "; ".join(
                f"{s['source_sheet']} ({s['data_rows']:,} data rows)" for s in rec["sheets"]
            )
            self.log(f"Wrote {rec['filename']} - {_fmt_size(rec['bytes'])} - {desc}")
        elif phase == "verify":
            if ev.get("message"):
                self.status_var.set(ev["message"])
            elif ev.get("sheet"):
                self.status_var.set(
                    f"Verifying: {ev['sheet']} - {ev.get('rows', 0):,} rows compared so far"
                )

    def _finish_done(self, result) -> None:
        from tkinter import messagebox

        self.progress.stop()
        self.start_btn.configure(state="normal")
        self.cancel_btn.configure(state="disabled")
        self.open_btn.configure(state="normal")
        self._last_result = result
        total = _fmt_size(result.total_output_bytes)
        verification = result.verification or {}
        verified = verification.get("passed")
        status_tail = ""
        if verification:
            status_tail = " - verification PASSED" if verified else " - VERIFICATION FAILED"
        self.status_var.set(
            f"Done: {len(result.chunks)} chunk(s), {result.total_data_rows:,} data rows, "
            f"{total} total in {result.elapsed_seconds:.1f} s{status_tail}"
        )
        self.log("")
        self.log(f"Finished in {result.elapsed_seconds:.1f} s")
        self.log(f"Output folder: {result.output_dir}")
        for c in result.chunks:
            self.log(f"  {c['filename']}  {_fmt_size(c['bytes'])}")
        for w in result.warnings:
            self.log(f"Warning: {w}")
        if verification:
            vstatus = "PASSED" if verified else "FAILED"
            self.log(f"Verification: {vstatus} - {verification.get('rows_compared', 0):,} rows "
                     f"compared across {verification.get('chunks_checked', 0)} chunk(s)")
            for issue in (verification.get("issues") or [])[:10]:
                self.log(f"  Issue: {issue}")
        self.log(f"Report: {result.report_path}")
        if result.prompt_path:
            self.log(f"ChatGPT prompt: {result.prompt_path}")
            try:
                with open(result.prompt_path, encoding="utf-8") as fh:
                    self._last_prompt_text = fh.read()
            except OSError:
                self._last_prompt_text = None
            if self._last_prompt_text:
                self.copy_btn.configure(state="normal")
                self.log("Click 'Copy ChatGPT prompt' to copy it, then paste it into ChatGPT "
                         "with your first uploaded part.")
        if verification and not verified:
            messagebox.showwarning(
                "Split finished, but verification FAILED",
                f"Wrote {len(result.chunks)} chunk(s) to:\n{result.output_dir}\n\n"
                "Verification reported issues - see the log and split-report.json "
                "before using these chunks."
                + ("\nA ChatGPT prompt was still written to chatgpt-prompt.txt." if result.prompt_path else ""),
            )
        else:
            messagebox.showinfo(
                "Split complete",
                f"Wrote {len(result.chunks)} chunk(s) to:\n{result.output_dir}\n\n"
                f"Each file is at most {_fmt_size(result.chunk_size_bytes)}."
                + ("\nVerification passed: no data loss detected." if verified else "")
                + ("\n\nA ready-to-paste ChatGPT prompt is in chatgpt-prompt.txt "
                   "(button: Copy ChatGPT prompt)." if result.prompt_path else ""),
            )

    def _finish_error(self, message: str) -> None:
        from tkinter import messagebox

        self.progress.stop()
        self.start_btn.configure(state="normal")
        self.cancel_btn.configure(state="disabled")
        self.copy_btn.configure(state="disabled")
        self.status_var.set("Failed - see log")
        self.log(f"Error: {message}")
        messagebox.showerror("Split failed", message)

    def _finish_cancelled(self) -> None:
        self.progress.stop()
        self.start_btn.configure(state="normal")
        self.cancel_btn.configure(state="disabled")
        self.copy_btn.configure(state="disabled")
        self.status_var.set("Cancelled. Partial output files were removed.")
        self.log("Cancelled. Partial output files were removed.")


def run_gui() -> int:
    import tkinter as tk

    root = tk.Tk()
    try:
        root.call("tk", "scaling", 1.15)
    except Exception:
        pass
    SplitterApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(run_gui())
