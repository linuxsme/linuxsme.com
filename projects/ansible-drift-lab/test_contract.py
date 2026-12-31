"""Offline contract tests, NOT an Ansible runtime or Linux recovery test."""
import copy
import hashlib
from pathlib import Path
import re
import tempfile
import unittest
import yaml
from jinja2 import Environment, StrictUndefined
from prepare_lab import CONTENT, baseline

HERE = Path(__file__).parent
PLAY = yaml.safe_load((HERE / "drift.yml").read_text(encoding="utf-8"))[0]
ENV = Environment(undefined=StrictUndefined)
ENV.tests["match"] = lambda value, pattern: isinstance(value, str) and re.match(pattern, value) is not None

def passes(task, context):
    for expression in task["ansible.builtin.assert"]["that"]:
        if not ENV.compile_expression(expression)(**context):
            return False
    return True

class ContractTests(unittest.TestCase):
    def context(self):
        return dict(inventory_hostname="localhost", ansible_connection="local", **baseline("/tmp/linuxsme-drift.abc123"))
    def observation(self):
        return {"config_info": {"stat": {"exists": True, "isreg": True, "islnk": False, "checksum": hashlib.sha256(CONTENT).hexdigest(), "mode": "0640"}}, **self.context()}
    def test_valid_scope(self): self.assertTrue(passes(PLAY["tasks"][0], self.context()))
    def test_remote_rejected(self):
        c=self.context();c["ansible_connection"]="ssh";self.assertFalse(passes(PLAY["tasks"][0],c))
    def test_other_host_rejected(self):
        c=self.context();c["inventory_hostname"]="production";self.assertFalse(passes(PLAY["tasks"][0],c))
    def test_wrong_roots_rejected(self):
        for root in ["/etc", "/tmp/linuxsme-drift.x/../etc", "/tmp/linuxsme-drift.", "/tmp/linuxsme-drift.a/b"]:
            with self.subTest(root=root):
                c=self.context();c["drift_root"]=root;self.assertFalse(passes(PLAY["tasks"][0],c))
    def test_missing_root_rejected(self):
        c=self.context();del c["drift_root"];self.assertFalse(passes(PLAY["tasks"][0],c))
    def test_nonstring_root_rejected(self):
        c=self.context();c["drift_root"]=9;self.assertFalse(passes(PLAY["tasks"][0],c))
    def test_bad_hash_rejected(self):
        for value in ["", "abc", "G"*64, 123]:
            with self.subTest(value=value):
                c=self.context();c["expected_sha256"]=value;self.assertFalse(passes(PLAY["tasks"][0],c))
    def test_valid_directory(self): self.assertTrue(passes(PLAY["tasks"][2],{"root_info":{"stat":{"exists":True,"isdir":True,"islnk":False}}}))
    def test_bad_directory(self):
        for state in [{},{"exists":False},{"exists":True,"isdir":False},{"exists":True,"isdir":True,"islnk":True}]:
            with self.subTest(state=state): self.assertFalse(passes(PLAY["tasks"][2],{"root_info":{"stat":state}}))
    def test_matching_file(self): self.assertTrue(passes(PLAY["tasks"][4],self.observation()))
    def test_content_drift(self):
        c=self.observation();c["config_info"]["stat"]["checksum"]="0"*64;self.assertFalse(passes(PLAY["tasks"][4],c))
    def test_mode_drift(self):
        c=self.observation();c["config_info"]["stat"]["mode"]="0600";self.assertFalse(passes(PLAY["tasks"][4],c))
    def test_missing_file(self):
        c=self.observation();c["config_info"]["stat"]={"exists":False};self.assertFalse(passes(PLAY["tasks"][4],c))
    def test_symlink(self):
        c=self.observation();c["config_info"]["stat"].update(isreg=False,islnk=True);self.assertFalse(passes(PLAY["tasks"][4],c))
    def test_missing_checksum(self):
        c=self.observation();del c["config_info"]["stat"]["checksum"];self.assertFalse(passes(PLAY["tasks"][4],c))
    def test_task_allowlist(self):
        for task in PLAY["tasks"]:
            module=[k for k in task if k.startswith("ansible.builtin.")];self.assertEqual(len(module),1);self.assertIn(module[0], ["ansible.builtin.stat", "ansible.builtin.assert"])
        self.assertFalse(PLAY["become"]);self.assertFalse(PLAY["gather_facts"])
        for task in PLAY["tasks"]:
            self.assertNotIn("ignore_errors",task);self.assertNotIn("failed_when",task)
    def test_stat_flags(self):
        for task in PLAY["tasks"]:
            if "ansible.builtin.stat" in task:
                p=task["ansible.builtin.stat"];self.assertFalse(p["follow"]);self.assertFalse(p["get_mime"]);self.assertFalse(p["get_attributes"])
        self.assertEqual(PLAY["tasks"][3]["ansible.builtin.stat"]["checksum_algorithm"],"sha256")
    def test_baseline_bytes(self):
        with tempfile.TemporaryDirectory(prefix="linuxsme-drift-test-") as name:
            path=Path(name)/"app.conf";path.write_bytes(CONTENT)
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),baseline(name)["expected_sha256"])
            path.write_bytes(CONTENT+b"unexpected=true\n")
            self.assertNotEqual(hashlib.sha256(path.read_bytes()).hexdigest(),baseline(name)["expected_sha256"])

if __name__ == "__main__": unittest.main(verbosity=2)
