import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'codebuddy-delegate/scripts'))
import workspace


class Workspace(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.run = Path(temp.name).resolve() / '临时 run'
        self.run.mkdir()
        self.files = {'src/sp ace.py': '\ufeffa\r\n', 'guide': '规则\n', 'new/file': None}
        self.write = ['src/sp ace.py', 'new/file']

    def test_baseline_and_updates(self):
        files = dict(self.files)
        files.update({'.gitattributes': '* text eol=lf ident\n', '.gitignore': '*\n'})
        files['src/sp ace.py'] += '$Id$\r\n'
        config = self.run / 'global'
        config.write_bytes(b'[core]\n autocrlf = nonsense\n')
        with patch.dict(os.environ, GIT_CONFIG_GLOBAL=str(config), GIT_DIR=str(self.run / 'outside'),
                        GIT_INDEX_FILE=str(self.run / 'index'), GIT_CONFIG_COUNT='1'):
            work = workspace.create(self.run, files)
        self.assertFalse((self.run / 'outside').exists())
        self.assertFalse((self.run / 'index').exists())
        self.assertEqual(workspace.collect(work, files, self.write), files)
        self.assertIn(self.run, work.parents)
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith('GIT_')}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
        git = ['git', '-c', 'safe.directory=' + work.as_posix()]
        self.assertEqual(subprocess.check_output([*git, 'rev-parse', '--abbrev-ref', 'HEAD'],
                                                cwd=work, env=env).strip(), b'HEAD')
        self.assertEqual(subprocess.check_output([*git, 'show', 'HEAD:src/sp ace.py'],
                                                cwd=work, env=env), files['src/sp ace.py'].encode())
        (work / 'new').mkdir(exist_ok=True)
        (work / 'new/file').write_bytes('新'.encode())
        (work / 'src/sp ace.py').write_bytes(b'new\r\n')
        with patch.object(subprocess, 'run', side_effect=AssertionError):
            self.assertEqual(workspace.collect(work, files, self.write),
                             {**files, 'src/sp ace.py': 'new\r\n', 'new/file': '新'})
        (work / 'ignored').touch()
        with self.assertRaises(ValueError):
            workspace.collect(work, files, self.write)

    def test_input_limits(self):
        for files in ({'../bad': 'x'}, {'.GIT/config': 'x'}, {'a': 'x' * (240 * 1024 + 1)},
                      {'a': 'a', 'A': 'b'}, {str(i): None for i in range(41)}):
            with self.assertRaises(ValueError):
                workspace.create(self.run, files)
        self.assertFalse(list(self.run.iterdir()))

    def test_empty_baseline_and_link_tampering(self):
        files = {'optional': None}
        first, second = (workspace.create(self.run, files) for _ in range(2))
        self.assertEqual(workspace.collect(first, files, ['optional']), files)
        self.assertNotEqual(first, second)
        with (first / '.git').open('r+b') as link:
            link.write((second / '.git').read_bytes())
        with self.assertRaises(ValueError):
            workspace.collect(first, files, ['optional'])

    def test_unexpected_disk_changes(self):
        work = workspace.create(self.run, self.files)

        def reject():
            with self.assertRaises(ValueError):
                workspace.collect(work, self.files, self.write)

        (work / 'extra').mkdir()
        reject()
        (work / 'extra').rmdir()
        (work / 'guide').write_bytes(b'changed')
        reject()
        (work / 'guide').write_bytes(self.files['guide'].encode())
        src = work / self.write[0]
        for data in (b'\x00', b'\xff', b'a' * (240 * 1024)):
            src.write_bytes(data)
            reject()
        src.unlink()
        reject()

    def test_hardlink(self):
        work = workspace.create(self.run, self.files)
        src = work / self.write[0]
        src.unlink()
        other = self.run / 'other'
        other.write_bytes(b'other')
        try:
            src.hardlink_to(other)
        except PermissionError:
            self.skipTest('Cannot create hard links')
        with self.assertRaises(ValueError):
            workspace.collect(work, self.files, self.write)

    def test_linked_directory(self):
        work = workspace.create(self.run, self.files)
        outside = self.run / 'dir'
        (work / 'src').rename(outside)
        try:
            (work / 'src').symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest('Cannot create directory symlinks')
        with self.assertRaises(ValueError):
            workspace.collect(work, self.files, self.write)
