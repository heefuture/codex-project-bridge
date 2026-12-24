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

OLD_DELEGATE_FILES = (
    'SKILL.md',
    'agents/openai.yaml',
    'references/dispatch.md',
    'scripts/Invoke-CodeBuddy.ps1',
    'scripts/delegate.py',
)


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
        self.heading = self.rule.splitlines()[0]
        self.delegate = self.skills / 'codebuddy-delegate'
        self.bootstrap = self.skills / 'project-bootstrap'
        self.config = self.codex / 'project-bridge/config.json'
        self.default_config = ROOT / 'codebuddy-delegate/references/config.default.json'

    def write_files(self, root, files):
        for name, data in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

    def legacy(self):
        # Build a recognized synthetic release without git history or a user's home.
        files = {f: ('old ' + f).encode() for f in OLD_DELEGATE_FILES}
        self.write_files(self.delegate, files)
        old = self.heading + '\n\nold instructions'
        self.guide.write_bytes(b'\xef\xbb\xbfkeep\r\n' +
                               old.replace('\n', '\r\n').encode() + b'\r\nend')
        previous = patch.dict(install.PREVIOUS, {'codebuddy-delegate': {install.fingerprint(files)}})
        guide = patch.object(install, 'OLD_GUIDE', hashlib.sha256(old.encode()).hexdigest())
        for change in (previous, guide):
            change.start()
            self.addCleanup(change.stop)

    def upgrade(self):
        return install.install(self.home, self.codex, upgrade=True)

    def test_known_release_digests_preserved(self):
        self.assertTrue({
            '28897be7f481925b829b86c0759839830f2b492ac3f0867a5d1f107cf18623bc',
            'c84c253a838ea889303e0dffd2835f7af5f1d353b88527afac8a66db616c52f1',
            'bfc8befafba681c7f6d6460cb920b5350b7938119ed6bbffa4927ea8f7203df9',
        }.issubset(install.PREVIOUS['codebuddy-delegate']))
        self.assertIn('20c1756059b395b983fab14c4cb3e40f6f547fd46cac3dbf1082251ea1386ff1',
                      install.PREVIOUS['project-bootstrap'])
        self.assertEqual(install.OLD_GUIDE,
                         '4f4082e8fef0b44220652f1fa19b52b0dda9980c4634433b4bf6cab5e24acad4')
        self.assertEqual(install.PREVIOUS_GUIDE,
                         '96848f4cc1afe28b3647c6156062fecd555f329f8144d50bb504092eb9978da8')

    def test_cli_custom_codex_home(self):
        env = dict(os.environ, USERPROFILE=str(self.home), HOME=str(self.home), CODEX_HOME=str(self.codex))
        for args in [[], ['--upgrade']]:
            subprocess.run([sys.executable, '-I', ROOT / 'install.py', *args], env=env, check=True)
        self.assertFalse((self.home / '.codex').exists())
        self.assertEqual(self.guide.read_text(encoding='utf-8').strip(), self.rule)
        self.assertEqual(self.config.read_bytes(), self.default_config.read_bytes())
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
        self.assertFalse(self.config.exists())
        saved = self.upgrade()
        self.assertEqual((saved / 'AGENTS.md').read_bytes(), original)
        self.assertEqual((saved / 'skills/codebuddy-delegate/SKILL.md').read_bytes(), b'old SKILL.md')
        for name in OLD_DELEGATE_FILES:
            self.assertEqual((saved / 'skills/codebuddy-delegate' / name).read_bytes(),
                             ('old ' + name).encode())
        added = json.loads((saved / 'added.json').read_bytes())
        new_delegate = [f for f in install.SKILLS['codebuddy-delegate'] if f not in OLD_DELEGATE_FILES]
        expected_added = (
            ['skills/codebuddy-delegate/' + f for f in new_delegate] +
            ['skills/project-bootstrap/' + f for f in install.SKILLS['project-bootstrap']] +
            ['project-bridge/config.json']
        )
        self.assertCountEqual(added, expected_added)
        self.assertFalse((saved / 'project-bridge/config.json').exists())
        self.assertEqual(note.read_bytes(), b'personal')
        self.assertEqual(self.config.read_bytes(), self.default_config.read_bytes())
        expected = b'\xef\xbb\xbfkeep\r\n' + self.rule.replace('\n', '\r\n').encode() + b'\r\nend'
        self.assertEqual(self.guide.read_bytes(), expected)
        for skill, files in install.SKILLS.items():
            for name in files:
                self.assertEqual((self.skills / skill / name).read_bytes(), (ROOT / skill / name).read_bytes())
        self.assertIsNone(self.upgrade())
        self.assertEqual(self.guide.read_bytes(), expected)
        self.assertEqual(len(list((self.codex / 'workflow-backups').iterdir())), 1)

    def test_old_release_with_bootstrap_and_existing_config_backup(self):
        delegate_files = {f: ('old delegate ' + f).encode() for f in OLD_DELEGATE_FILES}
        bootstrap_files = {f: ('old bootstrap ' + f).encode()
                           for f in install.SKILLS['project-bootstrap']}
        self.write_files(self.delegate, delegate_files)
        self.write_files(self.bootstrap, bootstrap_files)
        old_guide = (self.heading + '\n\nprevious line one\nprevious line two\n'
                     'previous line three')
        guide_bytes = (b'\xef\xbb\xbfkeep\r\n' +
                       old_guide.replace('\n', '\r\n').encode() + b'\r\nend')
        self.guide.write_bytes(guide_bytes)
        invalid = b'{not json\r\n'
        self.config.parent.mkdir(parents=True)
        self.config.write_bytes(invalid)
        previous = patch.dict(install.PREVIOUS, {
            'codebuddy-delegate': {install.fingerprint(delegate_files)},
            'project-bootstrap': {install.fingerprint(bootstrap_files)},
        })
        previous_guide = patch.object(
            install, 'PREVIOUS_GUIDE', hashlib.sha256(old_guide.encode()).hexdigest())
        for change in (previous, previous_guide):
            change.start()
            self.addCleanup(change.stop)
        saved = self.upgrade()
        expected = b'\xef\xbb\xbfkeep\r\n' + self.rule.replace('\n', '\r\n').encode() + b'\r\nend'
        self.assertEqual(self.guide.read_bytes(), expected)
        self.assertEqual(self.config.read_bytes(), invalid)
        self.assertEqual((saved / 'AGENTS.md').read_bytes(), guide_bytes)
        self.assertEqual((saved / 'project-bridge/config.json').read_bytes(), invalid)
        for name in OLD_DELEGATE_FILES:
            self.assertEqual((saved / 'skills/codebuddy-delegate' / name).read_bytes(),
                             delegate_files[name])
        for name in install.SKILLS['project-bootstrap']:
            self.assertEqual((saved / 'skills/project-bootstrap' / name).read_bytes(),
                             bootstrap_files[name])
        added = json.loads((saved / 'added.json').read_bytes())
        new_delegate = [f for f in install.SKILLS['codebuddy-delegate'] if f not in OLD_DELEGATE_FILES]
        self.assertCountEqual(added, ['skills/codebuddy-delegate/' + f for f in new_delegate])
        self.assertIsNone(self.upgrade())
        self.assertEqual(self.config.read_bytes(), invalid)
        self.assertEqual(len(list((self.codex / 'workflow-backups').iterdir())), 1)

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
        self.assertFalse(self.config.exists())

    def test_edit_in_otherwise_recognized_tree(self):
        self.legacy()
        custom = self.delegate / 'scripts/delegate.py'
        custom.write_bytes(b'custom')
        with self.assertRaisesRegex(SystemExit, 'unknown'):
            self.upgrade()
        self.assertEqual(custom.read_bytes(), b'custom')
        self.assertFalse(self.bootstrap.exists())
        self.assertFalse(self.config.exists())

    def test_mixed_old_tree_with_matching_added_file_rejected(self):
        self.legacy()
        collision = self.delegate / 'scripts/workspace.py'
        data = (ROOT / 'codebuddy-delegate/scripts/workspace.py').read_bytes()
        collision.write_bytes(data)
        original = self.guide.read_bytes()
        with self.assertRaisesRegex(SystemExit, 'mixed'):
            self.upgrade()
        self.assertEqual(collision.read_bytes(), data)
        self.assertEqual((self.delegate / 'SKILL.md').read_bytes(), b'old SKILL.md')
        self.assertEqual(self.guide.read_bytes(), original)
        self.assertFalse(self.bootstrap.exists())
        self.assertFalse(self.config.exists())
        self.assertFalse((self.codex / 'workflow-backups').exists())

    def test_mixed_old_tree_with_foreign_added_file_rejected(self):
        self.legacy()
        collision = self.delegate / 'scripts/engine.py'
        collision.write_bytes(b'foreign')
        with self.assertRaisesRegex(SystemExit, 'mixed'):
            self.upgrade()
        self.assertEqual(collision.read_bytes(), b'foreign')
        self.assertEqual((self.delegate / 'SKILL.md').read_bytes(), b'old SKILL.md')
        self.assertFalse(self.bootstrap.exists())
        self.assertFalse(self.config.exists())
        self.assertFalse((self.codex / 'workflow-backups').exists())

    def test_full_tree_with_mixed_contents_rejected(self):
        self.legacy()
        for name in install.SKILLS['codebuddy-delegate']:
            if name not in OLD_DELEGATE_FILES:
                path = self.delegate / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes((ROOT / 'codebuddy-delegate' / name).read_bytes())
        with self.assertRaisesRegex(SystemExit, 'unknown'):
            self.upgrade()
        self.assertEqual((self.delegate / 'SKILL.md').read_bytes(), b'old SKILL.md')
        self.assertFalse(self.bootstrap.exists())
        self.assertFalse(self.config.exists())
        self.assertFalse((self.codex / 'workflow-backups').exists())

    def test_custom_and_duplicate_guides(self):
        for text in ['$project-bootstrap', '$codebuddy-delegate', self.rule + ' edited',
                     self.rule + '\n\n' + self.rule]:
            self.guide.write_bytes(text.encode())
            with self.assertRaises(SystemExit):
                self.upgrade()
            self.assertEqual(self.guide.read_bytes(), text.encode())
            self.assertFalse(self.skills.exists())
            self.assertFalse(self.config.exists())

    def test_previous_five_line_guide_can_prefix_shorter_new_rule(self):
        heading = '# Synthetic guide'
        previous = heading + '\n\nline three\nline four\nline five'
        current = heading + '\n\nline three'
        original = (b'\xef\xbb\xbfkeep\r\n' +
                    previous.replace('\n', '\r\n').encode() + b'\r\nend')
        with patch.object(install, 'source', return_value=current.encode()), \
                patch.object(install, 'PREVIOUS_GUIDE',
                             hashlib.sha256(previous.encode()).hexdigest()), \
                patch.object(install, 'OLD_GUIDE', '0' * 64):
            with self.assertRaisesRegex(SystemExit, '--upgrade'):
                install.instructions(original, False)
            updated = install.instructions(original, True)
        expected = (b'\xef\xbb\xbfkeep\r\n' +
                    current.replace('\n', '\r\n').encode() + b'\r\nend')
        self.assertEqual(updated, expected)

    def test_current_guide_line_count_varies(self):
        heading = '# Synthetic guide'
        current = heading + '\n\nline three\nline four'
        original = ('prefix\n' + current + '\nsuffix\n').encode()
        with patch.object(install, 'source', return_value=current.encode()):
            self.assertEqual(install.instructions(original, False), original)

    def test_hardlink(self):
        self.guide.write_bytes(b'personal')
        os.link(self.guide, self.home / 'other')
        with self.assertRaisesRegex(SystemExit, 'unlinked'):
            self.upgrade()
        self.assertFalse(self.skills.exists())
        self.assertFalse(self.config.exists())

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
        self.assertFalse(self.config.exists())

    def test_linked_config_parent(self):
        other = self.link_directory(self.codex / 'project-bridge')
        with self.assertRaisesRegex(SystemExit, 'Linked path'):
            install.install(self.home, self.codex)
        self.assertEqual(list(other.iterdir()), [])
        self.assertFalse(self.skills.exists())
        self.assertFalse(self.guide.exists())

    def test_hardlinked_config(self):
        self.config.parent.mkdir(parents=True)
        self.config.write_bytes(b'personal')
        other = self.home / 'other-config'
        os.link(self.config, other)
        with self.assertRaisesRegex(SystemExit, 'unlinked'):
            install.install(self.home, self.codex)
        self.assertEqual(self.config.read_bytes(), b'personal')
        self.assertEqual(other.read_bytes(), b'personal')
        self.assertFalse(self.skills.exists())
        self.assertFalse(self.guide.exists())

    def test_existing_invalid_config_preserved_on_fresh_install(self):
        invalid = b'{not json\r\n'
        self.config.parent.mkdir(parents=True)
        self.config.write_bytes(invalid)
        self.assertIsNone(install.install(self.home, self.codex))
        self.assertEqual(self.config.read_bytes(), invalid)
        self.assertEqual(self.guide.read_text(encoding='utf-8').strip(), self.rule)
        for skill, files in install.SKILLS.items():
            for name in files:
                self.assertEqual((self.skills / skill / name).read_bytes(), (ROOT / skill / name).read_bytes())
        self.assertFalse((self.codex / 'workflow-backups').exists())

    def test_config_created_and_invalid_existing_not_rewritten_on_idempotent_upgrade(self):
        self.assertIsNone(install.install(self.home, self.codex))
        self.assertEqual(self.config.read_bytes(), self.default_config.read_bytes())
        self.assertIsNone(install.install(self.home, self.codex))
        invalid = b'invalid'
        self.config.write_bytes(invalid)
        self.assertIsNone(self.upgrade())
        self.assertEqual(self.config.read_bytes(), invalid)
        self.assertFalse((self.codex / 'workflow-backups').exists())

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
        self.assertFalse(self.config.exists())
        for name in OLD_DELEGATE_FILES:
            self.assertEqual((self.delegate / name).read_bytes(), ('old ' + name).encode())
        for name in install.SKILLS['codebuddy-delegate']:
            if name not in OLD_DELEGATE_FILES:
                self.assertFalse((self.delegate / name).exists())

    def test_write_failure_rolls_back_created_config_and_directories(self):
        self.legacy()
        guide = self.guide.read_bytes()
        real_replace = os.replace

        def fail_on_config(src, dest):
            if dest == self.config:
                raise OSError('simulated config write failure')
            real_replace(src, dest)

        with patch.object(install.os, 'replace', side_effect=fail_on_config):
            with self.assertRaisesRegex(OSError, 'config write failure'):
                self.upgrade()
        self.assertEqual(self.guide.read_bytes(), guide)
        self.assertFalse(self.config.exists())
        self.assertFalse((self.codex / 'project-bridge').exists())
        self.assertFalse(self.bootstrap.exists())
        for name in OLD_DELEGATE_FILES:
            self.assertEqual((self.delegate / name).read_bytes(), ('old ' + name).encode())
        for name in install.SKILLS['codebuddy-delegate']:
            if name not in OLD_DELEGATE_FILES:
                self.assertFalse((self.delegate / name).exists())


if __name__ == '__main__':
    unittest.main()
