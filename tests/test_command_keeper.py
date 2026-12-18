"""Unit + CLI tests for command-keeper. Run: python3 -m unittest discover -s tests -v"""

import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "command-keeper"

_loader = importlib.machinery.SourceFileLoader("command_keeper", str(SCRIPT))
_spec = importlib.util.spec_from_loader("command_keeper", _loader)
ck = importlib.util.module_from_spec(_spec)
_loader.exec_module(ck)


class StoreTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = ck.Store(Path(self.tmp.name) / "commands.json")

    def populate(self):
        self.store.add("docker ps -a", ["containers", "list"])
        self.store.add("docker compose logs -f web", ["docker", "logs"])
        self.store.add("git status --short", ["git", "vcs"])
        self.store.add("kubectl get pods -n prod", ["k8s"])


class TestKeywords(StoreTestCase):
    def test_parse_keywords(self):
        self.assertEqual(ck.parse_keywords(" Git, docker  compose;git "),
                         ["git", "docker", "compose"])
        self.assertEqual(ck.parse_keywords(["A,b", "c"]), ["a", "b", "c"])
        self.assertEqual(ck.parse_keywords("#bash .bashrc"), ["bash", ".bashrc"])
        self.assertEqual(ck.parse_keywords(None), [])
        self.assertEqual(ck.parse_keywords(""), [])

    def test_suggest_keywords(self):
        self.assertEqual(ck.suggest_keywords("git checkout -b feature/x"),
                         ["git", "checkout"])
        self.assertEqual(ck.suggest_keywords("sudo docker compose up -d"),
                         ["docker", "compose", "up"])
        self.assertEqual(ck.suggest_keywords("FOO=1 make test"),
                         ["make", "test"])
        sugg = ck.suggest_keywords("/usr/local/bin/kubectl get pods -n prod")
        self.assertEqual(sugg[:3], ["kubectl", "get", "pods"])
        sugg = ck.suggest_keywords("cat app.log | grep error")
        self.assertTrue({"cat", "grep", "error"} <= set(sugg))

    def test_add_and_dedup_merges_keywords(self):
        entry, created = self.store.add("ls -la", ["files"])
        self.assertTrue(created)
        self.assertEqual(entry["id"], 1)
        again, created = self.store.add("  ls -la  ", ["shell,files"])
        self.assertFalse(created)
        self.assertEqual(again["id"], 1)
        self.assertEqual(again["keywords"], ["files", "shell"])
        self.assertEqual(len(self.store.all()), 1)

    def test_empty_command_rejected(self):
        with self.assertRaises(ValueError):
            self.store.add("   ", ["x"])


class TestSearch(StoreTestCase):
    def test_keyword_match_outranks_command_match(self):
        self.populate()
        hits = self.store.search("docker")
        # 'docker compose logs' has docker as a keyword; 'docker ps' only in text.
        self.assertEqual(hits[0]["command"], "docker compose logs -f web")

    def test_search_by_keyword_only(self):
        self.populate()
        hits = self.store.search("containers")
        self.assertEqual([h["command"] for h in hits], ["docker ps -a"])

    def test_multi_token_is_and(self):
        self.populate()
        hits = self.store.search("docker containers")
        self.assertEqual([h["command"] for h in hits], ["docker ps -a"])

    def test_fuzzy_subsequence(self):
        self.populate()
        hits = self.store.search("dps")
        self.assertEqual(hits[0]["command"], "docker ps -a")

    def test_empty_query_returns_all_most_used_first(self):
        self.populate()
        self.store.record_use(3)
        hits = self.store.search("")
        self.assertEqual(hits[0]["id"], 3)
        self.assertEqual(len(hits), 4)


class TestOrganise(StoreTestCase):
    def test_tag_untag_rename_delete(self):
        self.populate()
        entry = self.store.tag(1, ["ps,running"])
        self.assertEqual(entry["keywords"],
                         ["containers", "list", "ps", "running"])
        entry = self.store.untag(1, ["list"])
        self.assertNotIn("list", entry["keywords"])
        changed = self.store.rename_keyword("containers", "docker")
        self.assertEqual(changed, 1)
        self.assertIn("docker", self.store.get(1)["keywords"])
        deleted = self.store.delete([1])
        self.assertEqual(deleted[0]["id"], 1)
        with self.assertRaises(KeyError):
            self.store.get(1)

    def test_ids_are_not_reused_after_delete(self):
        self.populate()
        self.store.delete([4])
        entry, _ = self.store.add("echo hi", [])
        self.assertEqual(entry["id"], 5)

    def test_import_merges_by_command(self):
        self.populate()
        added, merged = self.store.import_data({"commands": [
            {"command": "git status --short", "keywords": ["repo"], "use_count": 9},
            {"command": "echo new", "keywords": ["fresh"]},
        ]})
        self.assertEqual((added, merged), (1, 1))
        git = self.store.get(3)
        self.assertIn("repo", git["keywords"])
        self.assertEqual(git["use_count"], 9)

    def test_corrupt_store_raises_and_backs_up(self):
        path = Path(self.tmp.name) / "commands.json"
        path.write_text("{not json", encoding="utf-8")
        with self.assertRaises(ck.StoreError):
            self.store.all()
        backups = list(Path(self.tmp.name).glob("*.corrupt-*"))
        self.assertEqual(len(backups), 1)


class TestKeyDecoder(unittest.TestCase):
    def test_basic_keys(self):
        dec = ck.KeyDecoder()
        events = dec.feed(b"ab\r\x7f\x13\x14\x10\x0e\x15\x17\x03")
        self.assertEqual(events, [
            ("char", "a"), ("char", "b"), ("enter",), ("backspace",),
            ("save_query",), ("replace",), ("up",), ("down",),
            ("clear_query",), ("delete_word",), ("cancel",),
        ])

    def test_arrow_sequence_split_across_reads(self):
        dec = ck.KeyDecoder()
        self.assertEqual(dec.feed(b"\x1b"), [])
        self.assertEqual(dec.feed(b"["), [])
        self.assertEqual(dec.feed(b"B"), [("down",)])

    def test_lone_escape_flush_is_cancel(self):
        dec = ck.KeyDecoder()
        dec.feed(b"\x1b")
        self.assertEqual(dec.flush(), [("cancel",)])

    def test_utf8_split_across_reads(self):
        dec = ck.KeyDecoder()
        data = "é".encode("utf-8")
        self.assertEqual(dec.feed(data[:1]), [])
        self.assertEqual(dec.feed(data[1:]), [("char", "é")])

    def test_page_keys(self):
        dec = ck.KeyDecoder()
        self.assertEqual(dec.feed(b"\x1b[5~"), [("pageup",)])
        self.assertEqual(dec.feed(b"\x1b[6~"), [("pagedown",)])


class TestPickerLogic(StoreTestCase):
    def test_type_filter_and_select_append(self):
        self.populate()
        picker = ck.Picker(self.store, initial_query="", initial_buffer="echo ")
        for ch in "containers":
            picker._handle(("char", ch))
        self.assertEqual([m["command"] for m in picker.matches], ["docker ps -a"])
        outcome = picker._handle(("enter",))
        self.assertEqual(outcome[0], "append")
        self.assertEqual(outcome[1]["command"], "docker ps -a")
        self.assertEqual(self.store.get(1)["use_count"], 1)

    def test_replace_mode_and_navigation(self):
        self.populate()
        picker = ck.Picker(self.store)
        picker._handle(("down",))
        outcome = picker._handle(("replace",))
        self.assertEqual(outcome[0], "replace")
        self.assertEqual(outcome[1]["command"], "docker compose logs -f web")

    def test_ctrl_s_saves_typed_text(self):
        picker = ck.Picker(self.store)
        for ch in "echo brand-new":
            picker._handle(("char", ch))
        picker._handle(("save_query",))
        self.assertIn("echo brand-new", [e["command"] for e in self.store.all()])
        outcome = picker._handle(("enter",))
        self.assertEqual(outcome[1]["command"], "echo brand-new")


class CliTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = str(Path(self.tmp.name) / "commands.json")

    def run_cli(self, *args, input_text=None):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--store", self.db, *args],
            capture_output=True, text=True, input=input_text, timeout=30)

    def test_save_list_search_tag_flow(self):
        r = self.run_cli("save", "docker ps -a", "--keywords", "containers,list")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Saved #1", r.stdout)
        r = self.run_cli("save", "docker ps -a", "-k", "running")
        self.assertIn("Already saved", r.stdout)
        r = self.run_cli("list", "--json")
        entries = json.loads(r.stdout)
        self.assertEqual(entries[0]["keywords"], ["containers", "list", "running"])
        r = self.run_cli("search", "containers", "--json")
        self.assertEqual(json.loads(r.stdout)[0]["id"], 1)
        r = self.run_cli("tag", "1", "prod")
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.run_cli("keywords", "--json")
        self.assertIn("prod", [d["keyword"] for d in json.loads(r.stdout)])
        r = self.run_cli("rename-keyword", "prod", "production")
        r = self.run_cli("show", "1", "--json")
        self.assertIn("production", json.loads(r.stdout)["keywords"])
        r = self.run_cli("delete", "1", "--yes")
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.run_cli("list", "--json")
        self.assertEqual(json.loads(r.stdout), [])

    def test_save_no_prompt_uses_no_keywords_unless_auto(self):
        r = self.run_cli("save", "git status", "--no-prompt", input_text="")
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.run_cli("show", "1", "--json")
        self.assertEqual(json.loads(r.stdout)["keywords"], [])
        r = self.run_cli("save", "git commit -m x", "--auto-keywords",
                         input_text="")
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.run_cli("show", "2", "--json")
        self.assertEqual(json.loads(r.stdout)["keywords"], ["git", "commit"])

    def test_export_import_roundtrip(self):
        self.run_cli("save", "echo hi", "-k", "greet", "--no-prompt")
        r = self.run_cli("export")
        db2 = str(Path(self.tmp.name) / "other.json")
        exp_path = Path(self.tmp.name) / "export.json"
        exp_path.write_text(r.stdout, encoding="utf-8")
        r2 = subprocess.run([sys.executable, str(SCRIPT), "--store", db2,
                             "import", str(exp_path)],
                            capture_output=True, text=True, timeout=30)
        self.assertEqual(r2.returncode, 0, r2.stderr)
        r3 = subprocess.run([sys.executable, str(SCRIPT), "--store", db2,
                             "list", "--json"],
                            capture_output=True, text=True, timeout=30)
        self.assertEqual(json.loads(r3.stdout)[0]["command"], "echo hi")

    def test_pick_fallback_selects_by_number(self):
        self.run_cli("save", "echo picked", "-k", "pickme", "--no-prompt")
        r = self.run_cli("pick", "pickme", input_text="1\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "echo picked")

    def test_pick_fallback_cancel(self):
        r = self.run_cli("pick", input_text="\n")
        self.assertEqual(r.returncode, 130)

    def test_shell_init_bash(self):
        r = self.run_cli("shell-init", "bash")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("__ck_save_current", r.stdout)
        self.assertIn(r"\C-s", r.stdout)

    def test_unknown_id_errors(self):
        r = self.run_cli("show", "99")
        self.assertNotEqual(r.returncode, 0)


class InstallTestCase(unittest.TestCase):
    @unittest.skipUnless(shutil.which("bash"), "bash required")
    def test_install_and_uninstall(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        env = dict(os.environ)
        env.update({
            "HOME": str(home),
            "XDG_BIN_HOME": str(home / "bin"),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "XDG_DATA_HOME": str(home / "data"),
        })
        # Pre-create a saved-commands file that must survive uninstall (no purge).
        store_file = home / "data" / "command-keeper" / "commands.json"
        store_file.parent.mkdir(parents=True)
        store_file.write_text('{"version":1,"next_id":1,"commands":[]}',
                              encoding="utf-8")

        def run(script):
            return subprocess.run(["bash", str(ROOT / script)],
                                  capture_output=True, text=True, env=env,
                                  timeout=60, cwd=str(ROOT))

        r = run("install.sh")
        self.assertEqual(r.returncode, 0, r.stderr)
        binary = home / "bin" / "command-keeper"
        self.assertTrue(binary.is_file() and os.access(binary, os.X_OK))
        self.assertTrue((home / ".config" / "command-keeper"
                         / "command-keeper.bash").is_file())
        bashrc = (home / ".bashrc").read_text(encoding="utf-8")
        self.assertIn("command-keeper.bash", bashrc)
        # PATH export must be inside the block, before the source line.
        self.assertLess(bashrc.index(f'export PATH="{home}/bin:'),
                        bashrc.index("command-keeper.bash"))

        r = run("install.sh")  # idempotent
        self.assertEqual(r.returncode, 0, r.stderr)
        bashrc2 = (home / ".bashrc").read_text(encoding="utf-8")
        self.assertEqual(bashrc.count(">>> command-keeper >>>"),
                         bashrc2.count(">>> command-keeper >>>"))

        r = subprocess.run([str(binary), "--version"],
                           capture_output=True, text=True, timeout=30)
        self.assertIn("command-keeper", r.stdout)

        r = run("uninstall.sh")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(binary.exists())
        self.assertNotIn("command-keeper.bash",
                         (home / ".bashrc").read_text(encoding="utf-8"))
        self.assertTrue(store_file.is_file(),
                        "saved commands must survive a plain uninstall")


if __name__ == "__main__":
    unittest.main()
