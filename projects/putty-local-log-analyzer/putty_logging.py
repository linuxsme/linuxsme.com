"""Minimal PuTTY logging registry changes with persisted backup/guarded rollback."""
from __future__ import annotations
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = r"Software\SimonTatham\PuTTY\Sessions"
FIELDS = ("LogType", "LogFileName", "LogFileClash", "LogFlush")
DEFAULT = "Default%20Settings"

class WindowsRegistry:
    def __init__(self):
        import winreg
        self.w = winreg
    def sessions(self):
        try:
            with self.w.OpenKey(self.w.HKEY_CURRENT_USER, ROOT) as key:
                return [self.w.EnumKey(key, i) for i in range(self.w.QueryInfoKey(key)[0])]
        except FileNotFoundError:
            return []
    def read(self, session, field):
        try:
            with self.w.OpenKey(self.w.HKEY_CURRENT_USER, ROOT+"\\"+session) as key:
                value, kind = self.w.QueryValueEx(key, field)
                return {"exists": True, "value": value, "kind": kind}
        except FileNotFoundError:
            return {"exists": False}
    def set(self, session, field, record):
        with self.w.CreateKeyEx(self.w.HKEY_CURRENT_USER, ROOT+"\\"+session,
                                0, self.w.KEY_SET_VALUE) as key:
            if record["exists"]:
                self.w.SetValueEx(key, field, 0, record["kind"], record["value"])
            else:
                try:
                    self.w.DeleteValue(key, field)
                except FileNotFoundError:
                    pass

def write_json(path, obj):
    """Flush journal before registry writes; replace only this owned state file."""
    temp = path.with_name(path.name+"."+uuid.uuid4().hex+".tmp")
    try:
        with temp.open("x", encoding="utf-8") as handle:
            json.dump(obj, handle, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()

def normalized(record):
    result = dict(record)
    # PuTTY LGXF_ASK = -1. winreg reads DWORD as unsigned 0xffffffff.
    if result.get("exists") and result.get("kind") == 4:
        result["value"] &= 0xffffffff
    return result

def desired(log_dir: Path):
    if "&" in str(log_dir) or "%" in str(log_dir):
        raise ValueError("Log directory must not contain & or % (PuTTY macros).")
    # Fresh setup suffix avoids older files. Same-second concurrent sessions can
    # still collide: ASK rather than silently append or overwrite their evidence.
    name = str(log_dir / f"session-&H-&Y&M&D-&T-{uuid.uuid4().hex[:12]}.log")
    return {
      "LogType": {"exists": True, "value": 2, "kind": 4},
      "LogFileName": {"exists": True, "value": name, "kind": 1},
      "LogFileClash": {"exists": True, "value": 0xffffffff, "kind": 4},
      "LogFlush": {"exists": True, "value": 1, "kind": 4},
    }

def inspect(reg):
    """Read logging fields only; do not read proxy/password/SSH key settings."""
    return {s: {f: reg.read(s, f) for f in FIELDS} for s in reg.sessions()}

def configure(reg, state_dir: Path, log_dir: Path):
    """Automatically manage Defaults and all CURRENT user's existing sessions.

    Other session fields are untouched. Already managed sessions are idempotent.
    Saved-session edits do not reconfigure already-open PuTTY windows.
    """
    state_dir.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)
    # Validate macro ambiguity before making any registry change.
    template = desired(log_dir)
    path, lock = state_dir/"logging-journal.json", state_dir/"logging.lock"
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        os.close(fd)
        journal = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {
            "schema": 1, "created_utc": datetime.now(timezone.utc).isoformat(),
            "sessions": {}}
        if journal.get("schema") != 1:
            raise ValueError("Unknown journal; refusing registry changes.")
        names = sorted(set(reg.sessions()) | {DEFAULT})
        changed = []
        for session in names:
            current = {f: reg.read(session, f) for f in FIELDS}
            previous = journal["sessions"].get(session)
            if previous and all(normalized(current[f]) == normalized(previous["desired"][f])
                                for f in FIELDS):
                continue
            wanted = desired(log_dir)
            original = previous["original"] if previous else current
            # Original baseline kept across restarts. This is not a full session
            # export: no private authentication/proxy fields in the journal.
            journal["sessions"][session] = {"original": original, "desired": wanted}
            write_json(path, journal)
            try:
                for field in FIELDS:
                    reg.set(session, field, normalized(wanted[field]))
                if any(normalized(reg.read(session, f)) != normalized(wanted[f]) for f in FIELDS):
                    raise OSError("Registry read-back mismatch.")
            except Exception:
                # Best-effort restore of this session. Earlier sessions may have
                # succeeded; do not claim whole-operation atomicity.
                for field in FIELDS:
                    reg.set(session, field, current[field])
                raise
            changed.append(session)
        return {"checked": len(names), "changed": changed, "journal": str(path),
                "log_directory": str(log_dir)}
    finally:
        lock.unlink(missing_ok=True)

def restore(reg, state_dir: Path):
    """Restore matching managed fields. Stop on conflict; never clobber later edits."""
    path = state_dir/"logging-journal.json"
    if not path.exists():
        return {"restored": [], "conflicts": []}
    lock = state_dir/"logging.lock"
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        os.close(fd)
        journal = json.loads(path.read_text(encoding="utf-8"))
        if journal.get("schema") != 1:
            raise ValueError("Unknown journal.")
        restored, conflicts = [], []
        live = set(reg.sessions())
        for session, record in list(journal["sessions"].items()):
            if session not in live:
                conflicts.append(session+" (deleted; not recreated)")
                continue
            current = {f: reg.read(session, f) for f in FIELDS}
            if any(normalized(current[f]) != normalized(record["desired"][f]) for f in FIELDS):
                conflicts.append(session)
                continue
            for field in FIELDS:
                reg.set(session, field, normalized(record["original"][field]))
            if any(normalized(reg.read(session, f)) != normalized(record["original"][f]) for f in FIELDS):
                raise OSError("Restore read-back failed. Review journal manually.")
            restored.append(session)
            del journal["sessions"][session]
            write_json(path, journal)
        return {"restored": restored, "conflicts": conflicts}
    finally:
        lock.unlink(missing_ok=True)