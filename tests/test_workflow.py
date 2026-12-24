import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'codebuddy-delegate/scripts'))
sys.path.insert(0, str(ROOT))
import delegate as d
import install


class Workflow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.enterContext(patch.dict(os.environ, CODEX_HOME=str(self.home / '.codex')))
        self.project = self.home / '项目 A'
        self.project.mkdir()
        self.source = self.project / 'app.py'
        self.source.write_bytes(b'old\r\n')
        self.job = self.home / 'task.json'
        self.task = dict(goal='label', constraints='simple', acceptance='valid',
                         write=['app.py'], read=[])
        self.feedback = self.home / 'note'
        self.feedback.write_bytes(b'revise')

    def command(self, *args, success=True):
        proc = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', d.__file__, *args],
                              capture_output=True)
        self.assertEqual(proc.returncode == 0, success, proc.stderr)
        return json.loads(proc.stdout if success else proc.stderr)

    def prepare(self, success=True):
        self.job.write_bytes(d.encode(self.task))
        return self.command('prepare', '--project', self.project, '--task', self.job, success=success)

    def test_install(self):
        codex = self.home / '.codex'
        codex.mkdir()
        guide = codex / 'AGENTS.md'
        guide.write_bytes(b'keep')
        install.install(self.home, codex)
        first = guide.read_bytes()
        self.assertTrue(first.startswith(b'keep'))
        install.install(self.home, codex)
        self.assertEqual(first, guide.read_bytes())
        target = self.home / '.agents/skills/codebuddy-delegate/SKILL.md'
        target.write_bytes(b'custom')
        with self.assertRaises(SystemExit):
            install.install(self.home, codex)
        self.assertEqual(target.read_bytes(), b'custom')

    def test_scope(self):
        for name in ['../app.py', '.env', 'NUL', '/tmp/path', 'C:/file']:
            self.task['write'] = [name]
            self.prepare(False)
        self.task['write'] = ['é.txt', 'e\u0301.txt']
        self.prepare(False)

    def test_changed_source(self):
        plan = self.prepare()
        self.source.write_bytes(b'changed')
        with patch.object(d, 'invoke', side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError, 'Source has changed'):
                d.execute(d.argparse.Namespace(action='run', rundir=plan['runDir'], once=True))

    def test_review(self):
        plan = self.prepare()
        self.command('plan', '--project', self.project, '--batch', plan['batch'], '--id', plan['id'])
        run = Path(plan['runDir'])
        for i in range(3):
            state = json.loads((run / 'state.json').read_bytes())
            answer = dict(summary='done', files=[dict(path='app.py', content=f'v{i}\n')])
            raw = d.encode(dict(session_id='offline', result=json.dumps(answer)))
            args = d.argparse.Namespace(action='run', rundir=run, approvedhash=plan['sha256'], timeout=10, once=True)
            with patch.object(d, 'invoke', return_value=raw):
                d.execute(args)
                with self.assertRaises(ValueError):
                    d.execute(args)
            result = self.command('check', '--rundir', run)
            self.assertEqual((Path(result['candidate']) / 'app.py').read_bytes(), f'v{i}\r\n'.encode())
            plan = self.command('revise', '--rundir', run, '--feedback', self.feedback, success=i < 2)
        self.assertEqual(self.source.read_bytes(), b'old\r\n')

    def test_mac_search(self):
        env = {'PATH': './tools:/Users/example/bin:/usr/bin'}
        with patch.object(d.shutil, 'which', return_value='/opt/homebrew/bin/codebuddy') as which:
            _, flags = d.posix_launcher(env)
            which.assert_called_once_with('codebuddy', path=env['PATH'])
            self.assertTrue(flags['start_new_session'])
            self.assertIn('/opt/homebrew/bin', env['PATH'])
            self.assertIn('/usr/local/bin', env['PATH'])
            self.assertNotIn('./tools', env['PATH'])

    @unittest.skipIf(os.name == 'nt', 'macOS CLI entry')
    def test_posix(self):
        plan = self.prepare()
        run = Path(plan['runDir'])
        fake = self.home / 'codebuddy'
        fake.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\ncat\n')
        fake.chmod(0o700)
        with patch.dict(os.environ, PATH=str(self.home)):
            output = d.invoke(run, dict(round=1, session='offline'), b'payload', 5)
            self.assertIn(b'--resume\noffline\npayload', output)
            fake.write_text('#!/bin/sh\nsleep 6\n')
            with self.assertRaisesRegex(ValueError, 'timeout'):
                d.invoke(run, dict(round=0), b'payload', 0.2)
        link = self.home / 'alias'
        link.symlink_to(self.project)
        with self.assertRaises(ValueError):
            d.local(link)

    @unittest.skipUnless(os.name == 'nt', 'Windows PowerShell entry')
    def test_windows(self):
        self.prepare()
        entry = Path(d.__file__).with_name('Invoke-CodeBuddy.ps1')
        proc = subprocess.run(['powershell.exe', '-NoProfile', '-File', entry, '-Action', 'Prepare',
                               '-Project', self.project, '-Task', self.job], capture_output=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(b'prepared', proc.stdout)
