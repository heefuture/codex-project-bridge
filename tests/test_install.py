import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import install


class Install(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.skills = self.home / '.agents/skills'
        self.codex = self.home / 'custom config'
        self.codex.mkdir()
        self.guide = self.codex / 'AGENTS.md'
        self.rule = (ROOT / 'default-instructions.md').read_text(encoding='utf-8').strip()
        self.delegate = self.skills / 'codebuddy-delegate'
        self.bootstrap = self.skills / 'project-bootstrap'

    def legacy(self):
        # Build a recognized synthetic release without git history or a user's home.
        files = {f: ('old ' + f).encode() for f in install.SKILLS['codebuddy-delegate']}
        for name, data in files.items():
            path = self.delegate / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(data)
        old = self.rule.splitlines()[0] + '\n\nold instructions'
        self.guide.write_bytes(b'\xef\xbb\xbfkeep\r\n' + old.replace('\n', '\r\n').encode() + b'\r\nend')
        previous = patch.dict(install.PREVIOUS, {'codebuddy-delegate': {install.fingerprint(files)}})
        guide = patch.object(install, 'OLD_GUIDE', hashlib.sha256(old.encode()).hexdigest())
        for change in (previous, guide):
            change.start()
            self.addCleanup(change.stop)

    def upgrade(self):
        return install.install(self.home, self.codex, upgrade=True)

    def test_cli_custom_codex_home(self):
        env = dict(os.environ, USERPROFILE=str(self.home), HOME=str(self.home), CODEX_HOME=str(self.codex))
        for args in [[], ['--upgrade']]:
            subprocess.run([sys.executable, '-I', ROOT / 'install.py', *args], env=env, check=True)
        self.assertFalse((self.home / '.codex').exists())
        self.assertEqual(self.guide.read_text(encoding='utf-8').strip(), self.rule)
        self.assertFalse((self.codex / 'workflow-backups').exists())
        for skill, files in install.SKILLS.items():
            for name in files:
                self.assertEqual((self.skills / skill / name).read_bytes(), (ROOT / skill / name).read_bytes())

    def test_upgrade_preserves_extras_and_creates_recoverable_backup(self):
        self.legacy()
        original = self.guide.read_bytes()
        note = self.delegate / 'scripts/notes.txt'
        note.write_bytes(b'personal')
        with self.assertRaisesRegex(SystemExit, '--upgrade'):
            install.install(self.home, self.codex)
        self.assertFalse(self.bootstrap.exists())
        saved = self.upgrade()
        self.assertEqual((saved / 'AGENTS.md').read_bytes(), original)
        self.assertEqual((saved / 'skills/codebuddy-delegate/SKILL.md').read_bytes(), b'old SKILL.md')
        added = json.loads((saved / 'added.json').read_bytes())
        self.assertCountEqual(added, ['skills/project-bootstrap/' + f for f in install.SKILLS['project-bootstrap']])
        self.assertEqual(note.read_bytes(), b'personal')
        expected = b'\xef\xbb\xbfkeep\r\n' + self.rule.replace('\n', '\r\n').encode() + b'\r\nend'
        self.assertEqual(self.guide.read_bytes(), expected)
        self.assertIsNone(self.upgrade())
        self.assertEqual(self.guide.read_bytes(), expected)

    def test_unknown_skill_stops_before_any_write(self):
        self.legacy()
        self.bootstrap.mkdir()
        custom = self.bootstrap / 'SKILL.md'
        custom.write_bytes(b'custom')
        with self.assertRaises(SystemExit):
            self.upgrade()
        self.assertEqual(custom.read_bytes(), b'custom')
        self.assertEqual((self.delegate / 'SKILL.md').read_bytes(), b'old SKILL.md')
        self.assertFalse((self.codex / 'workflow-backups').exists())

    def test_edit_in_otherwise_recognized_tree(self):
        self.legacy()
        custom = self.delegate / 'scripts/delegate.py'
        custom.write_bytes(b'custom')
        with self.assertRaisesRegex(SystemExit, 'unknown'):
            self.upgrade()
        self.assertEqual(custom.read_bytes(), b'custom')
        self.assertFalse(self.bootstrap.exists())

    def test_custom_and_duplicate_guides(self):
        for text in ['$project-bootstrap', '$codebuddy-delegate', self.rule + ' edited',
                     self.rule + '\n\n' + self.rule]:
            self.guide.write_bytes(text.encode())
            with self.assertRaises(SystemExit):
                self.upgrade()
            self.assertEqual(self.guide.read_bytes(), text.encode())
            self.assertFalse(self.skills.exists())

    def test_hardlink(self):
        self.guide.write_bytes(b'personal')
        os.link(self.guide, self.home / 'other')
        with self.assertRaisesRegex(SystemExit, 'unlinked'):
            self.upgrade()
        self.assertFalse(self.skills.exists())

    def link_directory(self, alias):
        other = self.home / 'other'
        other.mkdir()
        if os.name == 'nt':
            subprocess.run(['cmd.exe', '/d', '/c', 'mklink', '/J', alias.relative_to(self.home), 'other'],
                           cwd=self.home, check=True)
        else:
            alias.symlink_to(other, target_is_directory=True)
        return other

    def test_linked_parent(self):
        other = self.link_directory(self.home / '.agents')
        with self.assertRaisesRegex(SystemExit, 'Linked path'):
            self.upgrade()
        self.assertEqual(list(other.iterdir()), [])

    def test_linked_backup_directory(self):
        self.legacy()
        other = self.link_directory(self.codex / 'workflow-backups')
        with self.assertRaisesRegex(SystemExit, 'Linked path'):
            self.upgrade()
        self.assertEqual(list(other.iterdir()), [])
        self.assertFalse(self.bootstrap.exists())

    def test_write_failure_rolls_back_new_and_replaced_files(self):
        self.legacy()
        guide = self.guide.read_bytes()
        real_replace = os.replace

        def fail_on_guide(src, dest):
            if dest == self.guide:
                raise OSError('simulated write failure')
            real_replace(src, dest)

        with patch.object(install.os, 'replace', side_effect=fail_on_guide):
            with self.assertRaisesRegex(OSError, 'simulated'):
                self.upgrade()
        self.assertEqual(self.guide.read_bytes(), guide)
        self.assertFalse(self.bootstrap.exists())
        for name in install.SKILLS['codebuddy-delegate']:
            self.assertEqual((self.delegate / name).read_bytes(), ('old ' + name).encode())


if __name__ == '__main__':
    unittest.main()
