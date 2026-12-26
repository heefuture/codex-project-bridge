import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import install


class CliModesTest(unittest.TestCase):
    def test_installed_authorization_across_projects(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            home = root / "user"
            cfg = home / ".codex"
            projects = [root / "项目 one", root / "项目 two"]
            for project in projects:
                project.mkdir()
            script = home / ".agents/skills/codebuddy-delegate/scripts/delegate.py"
            env = {**os.environ, "CODEX_HOME": str(cfg)}
            def status(project):
                args = [sys.executable, "-I", "-B", "-X", "utf8", str(script),
                        "status", "--project", str(project)]
                result = subprocess.run(args, env=env, check=True, capture_output=True, text=True)
                return json.loads(result.stdout)
            install.install(home, cfg)
            before = [status(project) for project in projects]
            install.install(home, cfg, upgrade=True, authorization="strict")
            after = [status(project) for project in projects]
            for mode, statuses, share_quota in (("trusted", before, True), ("strict", after, False)):
                for item in statuses:
                    self.assertEqual(item["release"], "3.2")
                    self.assertEqual(item["settings"]["authorization"], mode)
                    self.assertIs(item["settings"]["share"], share_quota)
                    self.assertIs(item["settings"]["quota"], share_quota)
            self.assertEqual(len({item["projectKey"] for item in before}), 2)
