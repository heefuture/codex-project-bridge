"""Exercise the discovery entry point with disposable local projects only."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'project-bootstrap/scripts/discover.py'


class Discover(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / '项目 A'
        self.root.mkdir()
        self.cache = self.base / 'index'

    def put(self, name, body='PRIVATE CONTENT'):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding='utf-8')
        return path

    def scan(self, *args, ok=True):
        result = subprocess.run([sys.executable, '-I', '-X', 'utf8', SCRIPT, '--project',
                                 self.root, *args], cwd=self.root, capture_output=True)
        self.assertEqual(result.returncode, 0 if ok else 2, result.stderr)
        self.assertNotIn(b'PRIVATE CONTENT', result.stdout + result.stderr)
        return json.loads(result.stdout if ok else result.stderr)

    def test_inventory_read_only(self):
        expected = {
            'read': ['AGENTS.md', 'CLAUDE.md', 'CODEBUDDY.md', '.cursorrules', '.claude/CLAUDE.md'],
            'roles': ['.codex/agents/a.toml', '.codebuddy/agents/b.md', '.claude/agents/c.md'],
            'skills': ['.agents/skills/one/SKILL.md', '.cursor/skills/two/SKILL.md',
                       '.claude/commands/ship.md'],
            'docs': ['docs/progress.md', 'docs/decisions.md', 'docs/adr/01.md', 'README.md'],
            'evidence': ['features/a/acceptance.md', 'features/a/tasks.md'],
            'stack': ['package.json', 'apps/demo/pyproject.toml', 'setup.py', 'Cargo.lock',
                      'package-lock.json', 'yarn.lock', 'pnpm-lock.yaml', 'uv.lock', 'poetry.lock',
                      'go.sum'],
        }
        for paths in expected.values():
            for path in paths:
                self.put(path)
        for name in ['.git/config', '.git/hooks/post-checkout', '.env', '.codex/config.toml',
                     '.cursor/mcp.json', 'node_modules/p/AGENTS.md', 'secrets/CLAUDE.md',
                     '.claude/settings.local.json', '.scratch/README.md', 'credentials.md']:
            self.put(name)
        self.put('sitecustomize.py', 'open("unexpected", "w").close()')
        before = {p: p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        data = self.scan()
        self.assertEqual(data['git'], dict(marker='directory', status='unchecked'))
        for key, paths in expected.items():
            self.assertCountEqual(data[key], paths)
        self.assertEqual(data['review'], [])
        self.assertIsNone(data['changes'])
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob('*') if p.is_file()})

    def test_rules(self):
        for path, header in {
            '.codebuddy/rules/core.md': 'alwaysApply: true',
            '.codebuddy/rules/test.md': 'alwaysApply: false\npaths:\n  - tests/**',
            '.claude/rules/docs.md': 'paths: ["docs/**/*.md", "docs/**/*.rst"]',
            'apps/.cursor/rules/code.mdc': "globs: '**/*.ts'\nalwaysApply: false",
            'apps/.cursor/rules/ask.mdc': 'description: optional',
            '.cursor/rules/complex.mdc': 'globs: src/*.{ts,js}',
            '.cursor/rules/invalid.mdc': 'globs: |',
            'other/.codebuddy/rules/root.md': 'alwaysApply: true',
        }.items():
            self.put(path, '\ufeff---\n' + header + '\n---\nPRIVATE CONTENT')
        self.put('apps/AGENTS.override.md')
        self.put('apps/sub/CLAUDE.md')
        self.put('other/AGENTS.md')
        self.put('.codex/rules/default.rules')
        self.put('.claude/rules/general.md')
        data = self.scan('--target', 'apps/sub/a.ts', '--target', r'tests\b.py')
        self.assertCountEqual(data['read'], [
            '.codebuddy/rules/core.md', '.codebuddy/rules/test.md', 'apps/.cursor/rules/code.mdc',
            'apps/AGENTS.override.md', 'apps/sub/CLAUDE.md', '.claude/rules/general.md'])
        self.assertCountEqual(data['review'], ['apps/.cursor/rules/ask.mdc',
                              '.cursor/rules/complex.mdc', '.cursor/rules/invalid.mdc',
                              '.codex/rules/default.rules'])
        unknown = self.scan()
        self.assertIn('other/AGENTS.md', unknown['review'])
        self.assertIn('.codebuddy/rules/test.md', unknown['review'])
        self.assertIn('.claude/rules/docs.md', self.scan('--target', 'docs/a.md')['read'])

    def test_uncertain_nested_scope(self):
        self.put('App/AGENTS.md')
        self.put('App/.cursor/rules/code.mdc', '---\nglobs: "*.ts, *.js"\n---')
        paths = ['App/AGENTS.md', 'App/.cursor/rules/code.mdc']
        self.assertCountEqual(self.scan('--target', 'app/sub/file.ts')['review'], paths)
        self.assertCountEqual(self.scan('--target', 'App/sub/file.ts')['read'], paths)
        self.assertCountEqual(self.scan('--target', 'App/a.ts', '--target', 'app/b.ts')['read'], paths)

    def test_tool_namespaces(self):
        self.put('.claude/skills/build/SKILL.md')
        self.put('.codebuddy/rules/build/ts.md', '---\npaths: src/**/*.ts\n---')
        self.put('.claude/skills/build-report/references/AGENTS.md')
        self.put('.codebuddy/skills/qa/assets/CLAUDE.md')
        self.put('build/AGENTS.md')
        self.put('.cursor/rules/tokens.mdc', '---\nalwaysApply: true\n---\nPRIVATE CONTENT')
        self.put('.claude/rules/secrets.md')
        self.put('apps/foo/.cursor/rules/ts.mdc', '---\nglobs: apps/foo/src/**/*.ts\n---')
        data = self.scan('--target', 'src/a.ts', '--target', 'apps/foo/src/a.ts', '--cache', self.cache)
        self.assertEqual(data['read'], ['.codebuddy/rules/build/ts.md'])
        self.assertEqual(data['skills'], ['.claude/skills/build/SKILL.md'])
        self.assertCountEqual(data['review'], ['.cursor/rules/tokens.mdc',
                              '.claude/rules/secrets.md', 'apps/foo/.cursor/rules/ts.mdc'])
        self.assertIsNone(data['changes'])
        self.assertTrue(data['warnings'])

    def test_cache_cannot_replace_linked_files(self):
        self.put('README.md')
        self.scan('--cache', self.cache)
        cache, = self.cache.iterdir()
        alias = self.base / 'alias'
        os.link(cache, alias)
        original = alias.read_bytes()
        self.put('AGENTS.md')
        self.scan('--cache', self.cache, ok=False)
        self.assertEqual(original, alias.read_bytes())

    def test_cache_retarget_change_delete_recover(self):
        path = self.put('docs/progress.md')
        self.put('README.md')
        self.put('.claude/rules/app.md', '---\npaths: ["src/**/*.py"]\n---')
        first = self.scan('--cache', self.cache, '--target', 'src/a.py')
        self.assertTrue(first['changes']['baseline'])
        self.assertIn('.claude/rules/app.md', first['read'])
        cache, = self.cache.iterdir()
        self.assertNotIn(b'PRIVATE CONTENT', cache.read_bytes())
        self.assertNotIn(str(self.root), cache.read_text(encoding='utf-8'))
        unchanged = self.scan('--cache', self.cache, '--target', 'tests/a.py')
        self.assertNotIn('.claude/rules/app.md', unchanged['read'])
        self.assertEqual(unchanged['changes'], dict(baseline=False, added=[], modified=[], deleted=[]))
        old_time = path.stat().st_mtime_ns
        self.put('docs/progress.md', 'REVISED CONTENT')
        os.utime(path, ns=(old_time, old_time))
        self.put('docs/roadmap.md')
        (self.root / 'README.md').unlink()
        self.assertEqual(self.scan('--cache', self.cache)['changes'],
                         dict(baseline=False, added=['docs/roadmap.md'],
                              modified=['docs/progress.md'], deleted=['README.md']))
        cache.write_text('{', encoding='utf-8')
        recovered = self.scan('--cache', self.cache)
        self.assertTrue(recovered['warnings'])
        self.assertTrue(recovered['changes']['baseline'])
        cache.unlink()
        self.assertTrue(self.scan('--cache', self.cache)['changes']['baseline'])

    def test_boundaries(self):
        self.scan('--cache', self.root / 'index', ok=False)
        self.assertFalse((self.root / 'index').exists())
        for target in ['../file', r'C:\a', '/tmp/a', '.env', '.git/config']:
            self.scan('--target', target, ok=False)
        self.put('.claude/rules/big.md', 'x' * (2**21 + 1))
        data = self.scan('--cache', self.cache)
        self.assertTrue(data['warnings'])
        self.assertIsNone(data['changes'])
        self.assertIn('.claude/rules/big.md', data['review'])

    def test_linked_file(self):
        source = self.base / 'external'
        source.write_text('PRIVATE CONTENT', encoding='utf-8')
        os.link(source, self.root / 'AGENTS.md')
        data = self.scan()
        self.assertFalse(data['read'])
        self.assertTrue(data['warnings'])

    @unittest.skipIf(os.name == 'nt', 'Windows symlinks may require elevated privileges')
    def test_symlinks_and_private_mode(self):
        outside = self.base / 'outside'
        outside.mkdir()
        (outside / 'CLAUDE.md').write_text('PRIVATE CONTENT', encoding='utf-8')
        (self.root / 'sub').symlink_to(outside)
        (self.root / 'AGENTS.md').symlink_to(outside / 'CLAUDE.md')
        data = self.scan('--target', 'sub/a.py')
        self.assertFalse(data['read'])
        self.assertTrue(data['warnings'])
        self.scan('--cache', self.root / 'sub/cache', ok=False)
        outside.chmod(0o755)
        self.scan('--cache', outside, ok=False)
