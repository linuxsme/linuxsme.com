"""Synthetic offline tests. No real registry, Ollama, PuTTY or internet calls."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import log_core as c
import putty_logging as p

class FakeRegistry:
    def __init__(self):
        self.data = {"server-a": {"HostName": {"exists": True, "kind": 1, "value": "example.invalid"}}}
        self.writes = []
    def sessions(self):
        return list(self.data)
    def read(self, session, field):
        return dict(self.data.get(session, {}).get(field, {"exists": False}))
    def set(self, session, field, record):
        self.writes.append((session, field))
        self.data.setdefault(session, {})
        if record["exists"]:
            self.data[session][field] = dict(record)
        else:
            self.data[session].pop(field, None)

class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.path = self.root/"synthetic.log"
        self.path.write_bytes(b"demo$ systemctl status nginx\nnginx failed\nerror: permission denied\npassword=fictional\n")
    def tearDown(self):
        self.tmp.cleanup()
    def test_snapshot_preserves_bytes(self):
        before = self.path.read_bytes()
        s = c.snapshot([self.path])[0]
        self.assertEqual(self.path.read_bytes(), before)
        self.assertNotIn("fictional", "\n".join(s.lines))
    def test_hash(self):
        import hashlib
        s = c.snapshot([self.path])[0]
        self.assertEqual(s.sha256, hashlib.sha256(self.path.read_bytes()).hexdigest())
    def test_duplicate(self):
        with self.assertRaises(ValueError): c.snapshot([self.path, self.path])
    def test_empty(self):
        with self.assertRaises(ValueError): c.snapshot([])
    def test_max_files(self):
        with self.assertRaises(ValueError): c.snapshot([self.path]*21)
    def test_file_limit(self):
        with patch.object(c, "MAX_FILE", 5):
            with self.assertRaises(ValueError): c.snapshot([self.path])
    def test_total_limit(self):
        with patch.object(c, "MAX_TOTAL", 5):
            with self.assertRaises(ValueError): c.snapshot([self.path])
    def test_line_limit(self):
        with patch.object(c, "MAX_LINES", 2):
            with self.assertRaises(ValueError): c.snapshot([self.path])
    def test_encoding(self):
        self.path.write_bytes(b"caf\xe9")
        self.assertIn("CP1252", c.snapshot([self.path])[0].encoding)
    def test_controls(self):
        self.assertEqual(c.readable("\x1b[31merror\x1b[0m"), "error")
        self.assertIn("[CR]", c.readable("100%\r200%"))
    def test_key_line_mapping(self):
        self.path.write_text("a\n-----BEGIN PRIVATE KEY-----\nfictional\n-----END PRIVATE KEY-----\nz", encoding="utf-8")
        s = c.snapshot([self.path])[0]
        self.assertEqual(s.lines[4], "z")
        self.assertNotIn("fictional", "".join(s.lines))
    def test_retrieve(self):
        ev, sel = c.select_evidence(c.snapshot([self.path]), "Why nginx failed?", "Services")
        self.assertTrue(ev)
        self.assertGreater(sel["matching_lines"], 0)
        self.assertLessEqual(sel["evidence_characters"], c.EVIDENCE_BUDGET)
    def test_no_evidence(self):
        ev, _ = c.select_evidence(c.snapshot([self.path]), "xyzunique", "Custom question")
        self.assertEqual(ev, [])
    def test_unknown_mode(self):
        with self.assertRaises(ValueError): c.select_evidence([], "q", "unknown")
    def test_question_required(self):
        with self.assertRaises(ValueError): c.select_evidence([], "", "Services")
    def test_summary_sample(self):
        ev, sel = c.select_evidence(c.snapshot([self.path]), "summary", "Session summary")
        self.assertTrue(ev)
        self.assertIn("Representative", sel["scope"])
    def test_report_exclusive(self):
        out = self.root/"report.txt"
        c.save_report(out, "synthetic", [self.path])
        with self.assertRaises(FileExistsError): c.save_report(out, "replacement", [])
        self.assertEqual(out.read_text(), "synthetic")
    def test_report_raw_protection(self):
        raw = self.root/"raw.txt"
        raw.write_text("original")
        with self.assertRaises(ValueError): c.save_report(raw, "replacement", [raw])
        self.assertEqual(raw.read_text(), "original")
    def test_endpoint_allowlist(self):
        with self.assertRaises(ValueError): c.local_json("https://example.invalid")
    def test_redirect_refused(self):
        with self.assertRaises(ValueError): c.NoRedirect().redirect_request(None, None, 302, "", {}, "http://example.invalid")
    def test_model_missing_no_chat(self):
        with patch.object(c, "local_json", return_value={"models": []}) as mock:
            with self.assertRaises(ValueError): c.ai_analysis("q", [{"id":"E1"}], c.MODEL)
            self.assertEqual(mock.call_count, 1)
    def test_ai_payload_and_unknown_id(self):
        responses = [{"models": [{"name": c.MODEL}]},
                     {"done": True, "message": {"content": "Hypothesis [E99]"}}]
        with patch.object(c, "local_json", side_effect=responses) as mock:
            _, notes = c.ai_analysis("why?", [{"id":"E1", "text":"fictional failed"}], c.MODEL)
            payload = mock.call_args_list[1].args[1]
            self.assertFalse(payload["stream"])
            self.assertEqual(payload["keep_alive"], 0)
            self.assertEqual(payload["options"]["num_ctx"], 4096)
            self.assertTrue(any("unknown" in n for n in notes))
    def test_ai_empty_response(self):
        responses = [{"models":[{"name":c.MODEL}]}, {"done":True,"message":{"content":""}}]
        with patch.object(c, "local_json", side_effect=responses):
            with self.assertRaises(ValueError): c.ai_analysis("q", [{"id":"E1"}], c.MODEL)
    def test_ai_size_guard(self):
        with patch.object(c, "local_json", return_value={"models":[{"name":c.MODEL}]}) as mock:
            with self.assertRaises(ValueError): c.ai_analysis("q", [{"id":"E1","text":"x"*9000}], c.MODEL)
            self.assertEqual(mock.call_count, 1)

class LoggingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.reg = FakeRegistry()
    def tearDown(self): self.tmp.cleanup()
    def setup_logging(self): return p.configure(self.reg, self.root/"state", self.root/"logs")
    def test_enable_and_preserve_ssh(self):
        result = self.setup_logging()
        self.assertEqual(result["checked"], 2)
        self.assertEqual(self.reg.read("server-a","LogType")["value"], 2)
        self.assertEqual(self.reg.read("server-a","HostName")["value"], "example.invalid")
        self.assertTrue(all(f in p.FIELDS for _, f in self.reg.writes))
    def test_ask_not_overwrite(self):
        self.setup_logging()
        self.assertEqual(self.reg.read("server-a","LogFileClash")["value"], 0xffffffff)
    def test_idempotence(self):
        self.setup_logging()
        self.reg.writes.clear()
        self.assertEqual(self.setup_logging()["changed"], [])
        self.assertEqual(self.reg.writes, [])
    def test_restore(self):
        self.setup_logging()
        result = p.restore(self.reg, self.root/"state")
        self.assertIn("server-a", result["restored"])
        self.assertFalse(self.reg.read("server-a","LogType")["exists"])
    def test_restore_conflict(self):
        self.setup_logging()
        self.reg.set("server-a","LogType",{"exists":True,"kind":4,"value":1})
        result = p.restore(self.reg, self.root/"state")
        self.assertIn("server-a", result["conflicts"])
        self.assertEqual(self.reg.read("server-a","LogType")["value"], 1)
    def test_restore_deleted(self):
        self.setup_logging()
        del self.reg.data["server-a"]
        p.restore(self.reg, self.root/"state")
        self.assertNotIn("server-a", self.reg.sessions())
    def test_macro_path_guard(self):
        with self.assertRaises(ValueError): p.desired(self.root/"bad&name")
    def test_signed_unsigned(self):
        self.assertEqual(p.normalized({"exists":True,"kind":4,"value":-1})["value"], 0xffffffff)
    def test_lock_refused(self):
        state = self.root/"state"
        state.mkdir()
        (state/"logging.lock").write_text("owned test lock")
        with self.assertRaises(FileExistsError): self.setup_logging()
        self.assertEqual(self.reg.writes, [])
    def test_inspect_no_writes(self):
        p.inspect(self.reg)
        self.assertEqual(self.reg.writes, [])

if __name__ == "__main__": unittest.main(verbosity=2)