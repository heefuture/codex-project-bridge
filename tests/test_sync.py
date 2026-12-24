import json
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'project-bootstrap/scripts/sync.py'


class SyncTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / '中文 Repo'
        self.root.mkdir()
        self.source = '.codebuddy/skills/quality/SKILL.md'
        self.output = self.root / '.agents/skills/quality/SKILL.md'

    def write(self, path, name='quality', desc='检查质量'):
        dest = self.root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(f'---\nname: {name}\ndescription: {desc}\n---\nBody not copied.\n', encoding='utf8')
        return dest

    def sync(self, apply=False):
        result = subprocess.run(
            [sys.executable, '-I', '-B', '-X', 'utf8', SCRIPT, '--project', self.root]
            + (['--apply'] if apply else []), capture_output=True, check=True)
        return [i['status'] for i in json.loads(result.stdout)['entries']]

    def test_update(self):
        src = self.write(self.source)
        self.assertEqual(self.sync(), ['create'])
        self.assertFalse(self.output.parent.exists())
        self.sync(True)
        self.assertIn('../../../' + self.source, self.output.read_text(encoding='utf8'))
        self.assertNotIn('Body not copied', self.output.read_text(encoding='utf8'))
        self.assertEqual(self.sync(), ['current'])
        self.write(self.source, desc='新的描述')
        self.assertEqual(self.sync(True), ['update'])
        self.assertIn('新的描述', self.output.read_text(encoding='utf8'))
        src.unlink()
        self.assertIn('stale-review', self.sync(True))
        self.assertTrue(self.output.exists())

    def test_protect(self):
        self.write(self.source)
        self.sync(True)
        custom = self.output.read_bytes() + b'manual note\n'
        self.output.write_bytes(custom)
        self.write(self.source, desc='update')
        self.sync(True)
        self.assertEqual(self.output.read_bytes(), custom)
        self.write('.cursor/skills/project-bootstrap/SKILL.md', 'project-bootstrap')
        self.assertIn('reserved-or-native', self.sync(True))

    def test_duplicate_and_complex(self):
        self.write(self.source)
        self.write('.claude/skills/quality/SKILL.md')
        self.write('.codebuddy/agents/manual.md', 'manual', '|\n  hello')
        self.assertCountEqual(self.sync(True), ['ambiguous', 'ambiguous', 'manual-review'])
        self.assertFalse(self.output.exists())
        self.assertFalse((self.root / '.codex').exists())

    def test_role(self):
        self.write('.claude/agents/doc-check.md', 'doc-check', 'inspect "docs"')
        self.assertEqual(self.sync(True), ['create'])
        target = self.root / '.codex/agents/doc-check.toml'
        data = tomllib.loads(target.read_text(encoding='utf8'))
        self.assertEqual(data['name'], 'doc_check')
        self.assertEqual(data['sandbox_mode'], 'read-only')
        self.assertIn('.claude/agents/doc-check.md', data['developer_instructions'])
        self.assertEqual(self.sync(), ['current'])

    def test_role_collision(self):
        self.write('.cursor/agents/doc-check.md', 'doc-check')
        folder = self.root / '.codex/agents'
        folder.mkdir(parents=True)
        (folder / 'existing.toml').write_bytes(b'name = "doc_check"\n')
        self.assertIn('reserved-or-native', self.sync(True))
        self.assertFalse((folder / 'doc-check.toml').exists())

    def test_skill_declared_under_other_directory(self):
        self.write('.agents/skills/legacy/SKILL.md', '"quality"')
        self.write(self.source)
        self.assertIn('reserved-or-native', self.sync(True))
        self.assertFalse(self.output.exists())
