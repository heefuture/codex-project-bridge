import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "codebuddy-delegate" / "scripts"))
import policy

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = {
    "version": 3,
    "authorization": "trusted",
    "mode": "economy",
    "timeoutSeconds": 900,
    "maxRevisions": 2,
    "maxCalls": 6,
    "projects": {},
}


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.codex_home = Path(self.tmp.name) / "codex"
        self.codex_home.mkdir()
        env = patch.dict(os.environ, {"CODEX_HOME": str(self.codex_home)})
        env.start()
        self.addCleanup(env.stop)
        self.project = Path(self.tmp.name) / "project"
        self.project.mkdir()
        self.config_dir = policy.home()
        self.config_dir.mkdir()
        self.project_key = policy.key(self.project)

    def write_config(self, data):
        (self.config_dir / "config.json").write_text(json.dumps(data), encoding="utf-8")

    def settings_for(self, entry=None, **globals_):
        data = {"version": 3, **globals_, "projects": {}}
        if entry is not None:
            data["projects"][self.project_key] = entry
        self.write_config(data)
        return policy.settings(self.project)

    def test_default_and_home_key(self):
        raw = json.loads(
            (ROOT / "codebuddy-delegate/references/config.default.json").read_text(encoding="utf-8")
        )
        self.assertEqual(raw, DEFAULT_CONFIG)
        expected = {
            field: value for field, value in DEFAULT_CONFIG.items() if field != "projects"
        }
        expected.update(
            {
                "authorization": "strict",
                "share": False,
                "quota": False,
                "worktree": False,
                "tests": False,
                "read": [],
                "write": [],
                "deny": [],
            }
        )
        self.assertEqual(policy.settings(self.project), expected)
        normalized = os.path.normcase(str(self.project.resolve())).encode("utf-8")
        self.assertEqual(self.project_key, hashlib.sha256(normalized).hexdigest())
        self.assertTrue(policy.home().is_absolute())
        self.assertEqual(policy.home(), self.config_dir)

    def test_missing_config_does_not_create_files(self):
        self.config_dir.rmdir()
        cfg = policy.settings(self.project)
        self.assertEqual(cfg["mode"], "economy")
        self.assertFalse(self.config_dir.exists())

    def test_trusted_install_and_legacy_config(self):
        self.write_config(DEFAULT_CONFIG)
        cfg = policy.settings(self.project)
        self.assertEqual(cfg["authorization"], "trusted")
        for field in ("share", "quota", "worktree", "tests"):
            self.assertIs(cfg[field], True)
        self.assertEqual((cfg["read"], cfg["write"], cfg["deny"]), (["**"], ["**"], []))
        task = {"read": ["README.md"], "write": ["lib/nested/app.py"]}
        policy.enforce(cfg, task, "worktree", allow_tests=True)
        for options in ({}, {"authorization": "strict"}):
            with self.subTest(options=options):
                cfg = self.settings_for(**options)
                self.assertEqual(cfg["authorization"], "strict")
                with self.assertRaises(ValueError):
                    policy.enforce(cfg, task, "candidate")
                policy.enforce(cfg, task, "worktree", once=True, allow_tests=True)

    def test_volume_spelling_preserves_project_restrictions(self):
        self.settings_for({"mode":"solo"}, authorization="trusted")
        alias = self.project.parent / "PROJECT"
        with patch.object(policy, "_physical_name", return_value=self.project.resolve()):
            self.assertEqual(policy.key(alias), self.project_key)
            self.assertEqual(policy.settings(alias)["mode"], "solo")

    def test_global_trust_does_not_expand_project_grants(self):
        for entry in ({}, {"mode": "smart"}, {"authorization": "strict"}, {"read": ["app/**"]}):
            with self.subTest(entry=entry):
                cfg = self.settings_for(entry, authorization="trusted")
                self.assertEqual(cfg["authorization"], "strict")
                self.assertFalse(cfg["share"])
                self.assertEqual(cfg["read"], entry.get("read", []))
                self.assertEqual(cfg["write"], [])
                self.assertEqual(policy.settings(self.project.parent)["authorization"], "trusted")

    def test_trusted_grants_respect_explicit_false(self):
        for field in ("share", "quota", "worktree", "tests"):
            cfg = self.settings_for({"authorization": "trusted", field: False}, authorization="strict")
            self.assertEqual(cfg["authorization"], "trusted")
            self.assertIs(cfg[field], False)
            for once in (True, False):
                with self.subTest(field=field, once=once), self.assertRaises(ValueError):
                    policy.enforce(cfg, {"write": ["a.py"]}, "worktree", once=once, allow_tests=True)
            if field in ("worktree", "tests"):
                policy.enforce(cfg, {"write": ["a.py"]}, "candidate")

    def test_trusted_allowlists_deny_and_solo(self):
        read_only = self.settings_for({"authorization": "trusted", "read": ["src/**"]})
        write_only = self.settings_for({"authorization": "trusted", "write": ["out/**"]})
        denied = self.settings_for({"authorization": "trusted", "deny": ["private/**"]})
        solo = self.settings_for({"authorization": "trusted", "mode": "smart"}, mode="solo")
        self.assertEqual(read_only["write"], [])
        self.assertEqual(write_only["read"], [])
        policy.enforce(read_only, {"read": ["src/main.py"]}, "candidate")
        policy.enforce(write_only, {"read": ["out/a"], "write": ["out/b"]}, "candidate")
        policy.enforce(denied, {"write": ["out/data"]}, "candidate")
        for cfg, task in (
            (read_only, {"write": ["src/main.py"]}),
            (write_only, {"read": ["src/main.py"]}),
            (denied, {"write": ["private/data"]}),
            (denied, {"read": ["PRIVATE/data"]}),
            (solo, {"write": ["out/data"]}),
        ):
            for once in (True, False):
                with self.subTest(task=task, once=once), self.assertRaises(ValueError):
                    policy.enforce(cfg, task, "candidate", once=once)

    def test_empty_allowlists_are_explicit_restrictions(self):
        for authorization in ("strict", "trusted"):
            for lists in ({"read": []}, {"write": []}, {"read": [], "write": []}):
                cfg = self.settings_for({"authorization": authorization, **lists})
                self.assertTrue(cfg["pathsRestricted"])
                self.assertEqual((cfg["read"], cfg["write"]), ([], []))
                for field in ("read", "write"):
                    with self.subTest(cfg=cfg, field=field), self.assertRaises(ValueError):
                        policy.enforce(cfg, {field: ["a.py"]}, "candidate", once=True)

    def test_config_parser_and_authorization_validation(self):
        raw = json.dumps(DEFAULT_CONFIG).encode("utf-8-sig")
        self.assertEqual(policy.parse_config(raw, require_all=True), DEFAULT_CONFIG)
        with self.assertRaises(ValueError):
            policy.parse_config(b'{"version":3}', require_all=True)
        for raw in (b'{"authorization":"strict","authorization":"trusted"}',
                    b'{"version":NaN}', b'\xff', b'{}' + b' ' * (1 << 20)):
            with self.assertRaises(ValueError):
                policy.parse_config(raw, require_all=False)
        for value in (True, None, "TRUSTED", "auto", "", [], {}):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    self.settings_for(authorization=value)
                with self.assertRaises(ValueError):
                    self.settings_for({"authorization": value})

    def test_global_merge_and_selected_project_only(self):
        other_key = "0" * 64
        self.write_config(
            {
                "version": 3,
                "mode": "smart",
                "timeoutSeconds": 120,
                "maxRevisions": 1,
                "maxCalls": 4,
                "projects": {
                    self.project_key: {
                        "mode": "economy",
                        "timeoutSeconds": 60,
                        "maxRevisions": 0,
                        "maxCalls": 2,
                        "share": True,
                        "quota": True,
                        "worktree": True,
                        "tests": True,
                        "read": ["src/**"],
                        "write": ["out/**"],
                        "deny": ["**/.env"],
                    },
                    other_key: {
                        "mode": "solo",
                        "share": True,
                        "read": ["**"],
                    },
                },
            }
        )
        cfg = policy.settings(self.project)
        self.assertEqual(cfg["version"], 3)
        self.assertEqual(cfg["mode"], "economy")
        self.assertEqual(cfg["timeoutSeconds"], 60)
        self.assertEqual(cfg["maxRevisions"], 0)
        self.assertEqual(cfg["maxCalls"], 2)
        self.assertTrue(cfg["share"])
        self.assertTrue(cfg["quota"])
        self.assertTrue(cfg["worktree"])
        self.assertTrue(cfg["tests"])
        self.assertEqual(cfg["read"], ["src/**"])
        self.assertEqual(cfg["write"], ["out/**"])
        self.assertEqual(cfg["deny"], ["**/.env"])
        self.assertNotIn("projects", cfg)

    def test_modes(self):
        with self.assertRaises(ValueError):
            policy.enforce(self.settings_for({"mode": "economy"}, mode="solo"),
                           {"write": ["a.py"]}, "candidate", once=True)
        with self.assertRaises(ValueError):
            policy.enforce(self.settings_for({"read": ["docs/**"]}),
                           {"write": ["a.py"]}, "candidate", once=True)
        for mode in ("economy", "smart"):
            cfg = self.settings_for(None, mode=mode)
            self.assertEqual(cfg["mode"], mode)
        cfg = self.settings_for({"mode": "solo"})
        self.assertEqual(cfg["mode"], "solo")
        with self.assertRaises(ValueError):
            policy.enforce(cfg, {"read": [], "write": []}, "candidate", once=True)
        self.write_config({"version": 3, "mode": "fast", "projects": {}})
        with self.assertRaises(ValueError):
            policy.settings(self.project)

    def test_timeout_validation(self):
        for good in (10, 1800):
            self.write_config({"version": 3, "timeoutSeconds": good, "projects": {}})
            self.assertEqual(policy.settings(self.project)["timeoutSeconds"], good)
        for bad in (9, 1801, True, False, "900", 900.5):
            with self.subTest(bad=bad):
                self.write_config({"version": 3, "timeoutSeconds": bad, "projects": {}})
                with self.assertRaises(ValueError):
                    policy.settings(self.project)

    def test_grants_and_allowlists(self):
        cfg = self.settings_for(
            {
                "share": True,
                "quota": True,
                "read": ["src/**"],
                "write": ["out/**"],
            }
        )
        task = {"read": ["src/App.py"], "write": ["out/result.txt"]}
        policy.enforce(cfg, task, "candidate")
        with self.assertRaises(ValueError):
            policy.enforce(
                cfg,
                {"read": ["src/App.py"], "write": ["src/out.txt"]},
                "candidate",
            )
        with self.assertRaises(ValueError):
            policy.enforce(cfg, {"read": ["docs/readme.md"], "write": []}, "candidate")
        for field in ("share", "quota"):
            entry = {"share": True, "quota": True, "read": ["**"], "write": ["**"]}
            entry[field] = False
            cfg = self.settings_for(entry)
            with self.subTest(field=field):
                with self.assertRaises(ValueError):
                    policy.enforce(cfg, {"read": ["a.txt"], "write": ["b.txt"]}, "candidate")
                policy.enforce(
                    cfg,
                    {"read": ["a.txt"], "write": ["b.txt"]},
                    "candidate",
                    once=True,
                )

    def test_read_matched_by_read_or_write(self):
        cfg = self.settings_for(
            {"share": True, "quota": True, "read": [], "write": ["shared/**"]}
        )
        policy.enforce(
            cfg,
            {"read": ["shared/a.txt"], "write": ["shared/b.txt"]},
            "candidate",
        )
        with self.assertRaises(ValueError):
            policy.enforce(cfg, {"read": ["src/a.py"], "write": []}, "candidate")

    def test_once_enforces_allowlists_and_denies(self):
        cfg = self.settings_for(
            {
                "read": ["SRC/**"],
                "write": ["Out/**"],
                "deny": ["Secrets/**", "**/*.key"],
            }
        )
        policy.enforce(cfg, {"read": ["src/A.py"], "write": []}, "candidate", once=True)
        policy.enforce(cfg, {"read": [], "write": ["OUT/a.txt"]}, "candidate", once=True)
        with self.assertRaises(ValueError):
            policy.enforce(cfg, {"read": ["docs/a.md"], "write": []}, "candidate", once=True)
        with self.assertRaises(ValueError):
            policy.enforce(cfg, {"read": [], "write": ["src/a.py"]}, "candidate", once=True)
        with self.assertRaises(ValueError):
            policy.enforce(cfg, {"read": ["secrets/Key.txt"], "write": []}, "candidate", once=True)
        with self.assertRaises(ValueError):
            policy.enforce(cfg, {"read": ["secrets\\Key.txt"], "write": []}, "candidate", once=True)
        with self.assertRaises(ValueError):
            policy.enforce(cfg, {"read": [], "write": ["out/private.KEY"]}, "candidate")
        no_lists = self.settings_for({})
        policy.enforce(
            no_lists,
            {"read": ["any/File.txt"], "write": ["any/out.txt"]},
            "candidate",
            once=True,
        )

    def test_worktree_and_tests_grants(self):
        cfg = self.settings_for(
            {"share": True, "quota": True, "read": ["**"], "write": ["**"]}
        )
        task = {"read": [], "write": []}
        policy.enforce(cfg, task, "candidate")
        with self.assertRaises(ValueError):
            policy.enforce(cfg, task, "worktree")
        with self.assertRaises(ValueError):
            policy.enforce(cfg, task, "candidate", allow_tests=True)
        policy.enforce(cfg, task, "worktree", once=True)
        policy.enforce(cfg, task, "candidate", allow_tests=True, once=True)
        cfg = self.settings_for(
            {
                "share": True,
                "quota": True,
                "worktree": True,
                "tests": True,
                "read": ["**"],
                "write": ["**"],
            }
        )
        policy.enforce(cfg, task, "worktree", allow_tests=True)

    def test_invalid_config_values(self):
        bad_configs = [
            None,
            {"version": 2, "projects": {}},
            {"version": True, "projects": {}},
            {"version": 3, "unknown": 1, "projects": {}},
            {"version": 3, "share": True, "projects": {}},
            {"version": 3, "mode": "fast", "projects": {}},
            {"version": 3, "mode": 1, "projects": {}},
            {"version": 3, "maxCalls": 0, "projects": {}},
            {"version": 3, "maxCalls": 31, "projects": {}},
            {"version": 3, "maxCalls": True, "projects": {}},
            {"version": 3, "maxRevisions": -1, "projects": {}},
            {"version": 3, "maxRevisions": 3, "projects": {}},
            {"version": 3, "maxRevisions": True, "projects": {}},
            {"version": 3, "projects": []},
            {"version": 3, "projects": {"bad": {}}},
            {"version": 3, "projects": {"A" * 64: {}}},
            {"version": 3, "projects": {self.project_key: []}},
            {"version": 3, "projects": {self.project_key: {"extra": 1}}},
            {"version": 3, "projects": {self.project_key: {"share": 1}}},
            {"version": 3, "projects": {self.project_key: {"quota": "yes"}}},
            {"version": 3, "projects": {self.project_key: {"mode": "fast"}}},
            {"version": 3, "projects": {self.project_key: {"maxCalls": True}}},
            {"version": 3, "projects": {self.project_key: {"maxRevisions": 3}}},
            {"version": 3, "projects": {self.project_key: {"read": "src"}}},
            {"version": 3, "projects": {self.project_key: {"read": ["/abs"]}}},
            {"version": 3, "projects": {self.project_key: {"read": ["C:/abs"]}}},
            {"version": 3, "projects": {self.project_key: {"read": ["src\\a"]}}},
            {"version": 3, "projects": {self.project_key: {"read": ["src/../x"]}}},
            {"version": 3, "projects": {self.project_key: {"deny": [1]}}},
            {"version": 3, "projects": {self.project_key: {"deny": [""]}}},
        ]
        for data in bad_configs:
            with self.subTest(data=data):
                self.write_config(data)
                with self.assertRaises(ValueError):
                    policy.settings(self.project)

    def test_invalid_task_paths_and_engine(self):
        cfg = self.settings_for(
            {"share": True, "quota": True, "read": ["**"], "write": ["**"]}
        )
        for task in (
            {"read": ["../secret"]},
            {"read": ["/etc/passwd"]},
            {"read": ["C:/secret"]},
            {"read": "src/a.py"},
            {"write": [1]},
        ):
            with self.subTest(task=task), self.assertRaises(ValueError):
                policy.enforce(cfg, task, "candidate")
        with self.assertRaises(ValueError):
            policy.enforce(cfg, {}, "shell")

    def test_malformed_oversized_and_hardlinked_config(self):
        path = self.config_dir / "config.json"
        path.write_text("{bad", encoding="utf-8")
        with self.assertRaises(ValueError):
            policy.settings(self.project)
        valid = json.dumps({"version": 3, "projects": {}})
        path.write_text(valid + " " * (2 * 1024 * 1024), encoding="utf-8")
        with self.assertRaises(ValueError):
            policy.settings(self.project)
        path.write_text(valid, encoding="utf-8")
        hard = self.config_dir / "hard.json"
        try:
            os.link(path, hard)
        except (OSError, NotImplementedError):
            self.skipTest("hardlinks are not available")
        with self.assertRaises(ValueError):
            policy.settings(self.project)

    def test_symlinked_config_rejected(self):
        target = Path(self.tmp.name) / "target.json"
        target.write_text(json.dumps({"version": 3, "projects": {}}), encoding="utf-8")
        path = self.config_dir / "config.json"
        try:
            path.symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks are not available")
        with self.assertRaises(ValueError):
            policy.settings(self.project)
