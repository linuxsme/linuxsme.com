"""Source-only Windows GUI. Startup changes ONLY authorized PuTTY logging fields.
Run --inspect or --restore instead of normal startup for read-only/rollback modes.
"""
from __future__ import annotations
import argparse
import json
import os
import queue
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk
import log_core as core
import putty_logging as logging
from network_policy import proxy_notice

class App:
    def __init__(self, root, home, startup):
        self.root, self.home, self.startup = root, home, startup
        self.paths, self.report, self.busy = [], "", False
        self.events = queue.Queue()
        root.title("LinuxSME PuTTY logs - local analysis")
        root.geometry("920x700")
        root.minsize(640, 480)
        root.protocol("WM_DELETE_WINDOW", self.close)
        outer = ttk.Frame(root, padding=12)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="PuTTY logging + local log analysis", font=("Segoe UI", 16, "bold")).pack(anchor="w")
        ttk.Label(outer, text=startup, wraplength=850).pack(fill="x", pady=6)
        ttk.Label(outer, text=f"Logs: {home/'logs'}", wraplength=850).pack(fill="x")
        ttk.Label(outer, text=proxy_notice(), wraplength=850).pack(fill="x", pady=4)
        ttk.Label(outer, text="Saved registry settings affect future/reopened sessions only. "
                  "Do not use this on sessions whose output you are not authorized to record.",
                  wraplength=850).pack(fill="x", pady=6)
        bar = ttk.Frame(outer)
        bar.pack(fill="x")
        self.buttons = []
        for text, command in [("Choose logs", self.choose), ("Find managed logs", self.find),
                              ("Analyze logs", self.ask), ("Save TXT report", self.save)]:
            button = ttk.Button(bar, text=text, command=command)
            button.pack(side="left", padx=3, pady=6)
            self.buttons.append(button)
        self.files = tk.Listbox(outer, height=5)
        self.files.pack(fill="x", pady=5)
        self.status = tk.StringVar(value="Choose sessions, then click Analyze logs.")
        ttk.Label(outer, textvariable=self.status, wraplength=850).pack(fill="x", pady=4)
        self.output = scrolledtext.ScrolledText(outer, wrap="word", font=("Consolas", 10))
        self.output.pack(fill="both", expand=True)
        self.root.after(100, self.poll)
    def close(self):
        if self.busy:
            messagebox.showinfo("Analysis running", "Wait for analysis to finish (180-second timeout per local API call).")
            return
        self.root.destroy()
    def update_files(self, paths):
        self.paths = list(paths)
        self.report = ""
        self.output.delete("1.0", "end")
        self.files.delete(0, "end")
        for path in self.paths:
            self.files.insert("end", str(path))
    def choose(self):
        paths = filedialog.askopenfilenames(initialdir=self.home/"logs",
            title="Select authorized PuTTY logs", filetypes=[("Logs/text", "*.log *.txt"), ("All files", "*")])
        if paths:
            self.update_files([Path(p) for p in paths])
    def find(self):
        paths = sorted((self.home/"logs").glob("*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
        self.update_files(paths[:core.MAX_FILES])
        self.status.set(f"Selected {len(self.paths)} most recent logs; review/remove by Choose logs. "
                        "Older files excluded if over 20. No host/time inference performed.")
    def ask(self):
        if not self.paths:
            messagebox.showinfo("No logs", "Select one or more session logs first.")
            return
        dialog = tk.Toplevel(self.root)
        dialog.title("What do you want to analyze?")
        dialog.transient(self.root)
        dialog.grab_set()
        frame = ttk.Frame(dialog, padding=16)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="What would you like to analyze?", font=("Segoe UI", 13, "bold")).pack(anchor="w")
        mode = tk.StringVar(value="Custom question")
        ttk.Combobox(frame, textvariable=mode, values=list(core.MODES), state="readonly", width=40).pack(fill="x", pady=8)
        ttk.Label(frame, text="Your question (required; max 500 characters):").pack(anchor="w")
        question = scrolledtext.ScrolledText(frame, height=5, width=65, wrap="word")
        question.pack(fill="x", pady=6)
        question.focus_set()
        use_ai = tk.BooleanVar(value=True)
        ttk.Checkbutton(frame, text="Use already-installed LOCAL Ollama model (no downloads)", variable=use_ai).pack(anchor="w")
        model = tk.StringVar(value=core.MODEL)
        ttk.Combobox(frame, textvariable=model, values=["qwen2.5:1.5b", "qwen2.5:0.5b"], state="readonly", width=30).pack(anchor="w", pady=6)
        ttk.Label(frame, text="Only bounded, best-effort-redacted excerpts go to 127.0.0.1. "
            "No cloud fallback. An offline evidence report is still possible without AI. "
            "Reports may contain sensitive information; review before sharing.", wraplength=520).pack(fill="x", pady=6)
        def begin():
            q = question.get("1.0", "end").strip()
            if not 1 <= len(q) <= 500:
                messagebox.showerror("Question required", "Enter 1-500 characters.", parent=dialog)
                return
            options = (q, mode.get(), use_ai.get(), model.get(), list(self.paths))
            dialog.destroy()
            self.run(*options)
        ttk.Button(frame, text="Process selected logs", command=begin).pack(pady=8)
    def run(self, question, mode, use_ai, model, paths):
        self.busy = True
        self.report = ""
        self.output.delete("1.0", "end")
        for button in self.buttons:
            button.configure(state="disabled")
        self.status.set("Reading bounded snapshots and selecting evidence. No Linux commands executed.")
        def worker():
            try:
                snaps = core.snapshot(paths)
                evidence, selection = core.select_evidence(snaps, question, mode)
                warnings = []
                interpretation = "Offline evidence selection only. No causal diagnosis or AI interpretation performed."
                ai_status = "Not requested (offline evidence report)"
                if use_ai and evidence:
                    try:
                        interpretation, warnings = core.ai_analysis(question, evidence, model)
                        ai_status = f"Local {model}; unverified interpretation"
                    except Exception as exc:
                        # No external error bodies echoed: may include internal URLs/data.
                        ai_status = "Unavailable/failed; offline evidence report only"
                        warnings.append(f"Local AI failed ({type(exc).__name__}). Check Ollama/model/memory locally. "
                                        "No automatic download or network fallback attempted.")
                elif use_ai:
                    ai_status = "Not called: no selected evidence"
                text = core.report_text(snaps, question, mode, evidence, selection,
                                        interpretation, ai_status, warnings)
                self.events.put(("done", text))
            except Exception as exc:
                self.events.put(("error", f"{type(exc).__name__}: {exc}"))
        threading.Thread(target=worker, daemon=True).start()
    def poll(self):
        # Tk widgets are only touched by the main thread, never by the worker.
        try:
            kind, text = self.events.get_nowait()
        except queue.Empty:
            pass
        else:
            self.busy = False
            for button in self.buttons:
                button.configure(state="normal")
            if kind == "done":
                self.report = text
                self.output.insert("1.0", text)
                self.status.set("Report ready. Review evidence and limitations, then Save TXT report.")
            else:
                self.status.set("Analysis stopped; no report saved.")
                messagebox.showerror("Cannot analyze", text)
        self.root.after(100, self.poll)
    def save(self):
        if not self.report:
            messagebox.showinfo("No report", "Analyze selected logs first.")
            return
        path = filedialog.asksaveasfilename(initialdir=self.home/"reports",
            initialfile="analysis-"+datetime.now().strftime("%Y%m%d-%H%M%S")+".txt",
            defaultextension=".txt", filetypes=[("Text report", "*.txt")])
        if not path:
            return
        try:
            core.save_report(Path(path), self.report, self.paths)
            self.status.set("Saved: "+path)
        except Exception as exc:
            messagebox.showerror("Report not saved", str(exc)+"\nChoose a new filename; existing files are never overwritten.")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--inspect", action="store_true", help="Read logging settings only; no setup")
    group.add_argument("--restore", action="store_true", help="Restore managed logging fields; no GUI/setup")
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("Windows is required for the PuTTY GUI/setup. Core tests are portable.")
    if not os.environ.get("LOCALAPPDATA"):
        parser.error("LOCALAPPDATA missing; refusing guessed storage path.")
    home = Path(os.environ["LOCALAPPDATA"])/"LinuxSME"/"PuttyLogAnalyzer"
    reg = logging.WindowsRegistry()
    if args.inspect:
        print(json.dumps(logging.inspect(reg), indent=2))
        return
    if args.restore:
        print(json.dumps(logging.restore(reg, home/"state"), indent=2))
        return
    # User-run normal startup intentionally enables future-session logging.
    # No elevated privilege, software installer, model pull or PuTTY process launch.
    try:
        result = logging.configure(reg, home/"state", home/"logs")
        startup = (f"Logging settings checked for {result['checked']} profiles; "
                   f"changed {len(result['changed'])}. Read-back verified. "
                   "Actual capture still needs a reopened PuTTY session and log-file check.")
    except Exception as exc:
        startup = f"Logging setup FAILED ({type(exc).__name__}). No capture guarantee. "
        startup += "Check permissions/journal/lock; use --inspect. Existing logs can still be analyzed."
    (home/"reports").mkdir(parents=True, exist_ok=True)
    root = tk.Tk()
    App(root, home, startup)
    root.mainloop()

if __name__ == "__main__":
    main()