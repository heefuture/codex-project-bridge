from concurrent.futures import ThreadPoolExecutor
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / 'codebuddy-delegate/scripts/ledger.py'
SPEC = importlib.util.spec_from_file_location('ledger', SCRIPT)
ledger = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ledger)


class LedgerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.folder = self.root / 'private' / 'project'
        self.batch = 'Batch-42'

    def add(self, event, **kwargs):
        ledger.record(self.folder, self.batch, 'task_one', event, **kwargs)

    def report(self):
        return ledger.summary(self.folder, self.batch)

    def test_plans_calls_and_outcomes(self):
        self.assertEqual(self.report()['started'], 0)
        self.assertFalse(self.folder.exists())
        for _ in range(2):
            self.add('planned_cb')
            self.add('started')
            self.add('accepted')
            self.add('cb_checks', count=3)
            self.add('cb_tests', count=2)
        self.add('revision')
        self.add('completed')
        self.add('failed')
        self.add('codex_tests', count=5)
        for _ in range(2):
            ledger.record(self.folder, self.batch, 't2', 'planned_codex', reason='small')
            ledger.record(self.folder, self.batch, 't3', 'fallback', reason='technical')
            ledger.record(self.folder, self.batch, 't3', 'rejected')
        ledger.record(self.folder, self.batch, 't3', 'planned_cb')
        self.assertEqual(self.report(), dict(
            batch=self.batch, planned_cb=2, planned_codex=1, started=2, completed=1, revision=1,
            failed=1, accepted=1, rejected=1, fallback=1, cb_checks=6, cb_tests=4, cb_suites=0, codex_tests=5,
            partial=0, recovered=0, elapsed_ms=0, stdout_bytes=0, first_ms=0, first_samples=0,
            soft_extensions=0, output_tokens=0, failures={'unclassified':1},
            reasons={'small': 1, 'technical': 1}))

    def test_isolation_and_minimal_data(self):
        self.add('started')
        ledger.record(self.folder, self.batch.lower(), 'task_one', 'failed')
        ledger.record(self.root / 'another', self.batch, 'task_one', 'completed')
        report = self.report()
        self.assertEqual((report['started'], report['failed'], report['completed']), (1, 0, 0))
        for path in self.folder.rglob('*.json'):
            data = path.read_text(encoding='ascii')
            self.assertEqual(set(json.loads(data)), {'event', 'task', 'reason', 'count'})
            for value in ('task_one', self.batch, str(self.root)):
                self.assertNotIn(value, data + str(path.relative_to(self.folder)))

    def test_invalid_values_never_written(self):
        for value in ('', '../out', 'a/b', 'a\\b', 'a:', 'a\n', 'x' * 49, '测试', 1, None):
            with self.assertRaises(ValueError):
                ledger.summary(self.folder, value)
            with self.assertRaises(ValueError):
                ledger.record(self.folder, self.batch, value, 'started')
        for event, options in [
            ('unknown', {}), ('fallback', {}), ('planned_codex', {}),
            ('fallback', {'reason': 'free text'}), ('started', {'reason': 'user'}),
            ('revision', {'count': 1}), ('cb_tests', {'count': True}),
            ('codex_tests', {'count': -1}), ('cb_checks', {'count': 0.5}),
        ]:
            with self.assertRaises(ValueError):
                self.add(event, **options)
        self.assertFalse(self.folder.exists())

    def test_concurrent_writes(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(self.add, ['started'] * 50))
        self.assertEqual(self.report()['started'], 50)

    def test_interrupted_write(self):
        self.add('started')
        with patch.object(Path, 'replace', side_effect=OSError):
            with self.assertRaises(OSError):
                self.add('completed')
        self.assertEqual(self.report()['completed'], 0)
        self.assertEqual(list(self.folder.rglob('*.tmp')), [])

    def test_duplicate_filename_cannot_replace_event(self):
        with patch.object(ledger.uuid, 'uuid4', return_value=ledger.uuid.UUID(int=1)):
            self.add('started')
            with self.assertRaises(FileExistsError):
                self.add('completed')
        self.assertEqual(self.report()['started'], 1)
        self.assertEqual(self.report()['completed'], 0)

    def test_malformed_events(self):
        self.add('started')
        path, = self.folder.rglob('*.json')
        row = json.loads(path.read_bytes())
        for data in ('{', '[]', 'x' * 513, json.dumps(dict(row, text='other')),
                     json.dumps(dict(row, event='other')), json.dumps(dict(row, reason='other'))):
            path.write_text(data, encoding='ascii')
            with self.assertRaises(ValueError):
                self.report()

    def test_hardlinked_event(self):
        self.add('started')
        path, = self.folder.rglob('*.json')
        (self.root / 'other').hardlink_to(path)
        with self.assertRaises(ValueError):
            self.report()

    def test_symlink_in_parent(self):
        target = self.root / 'elsewhere'
        target.mkdir()
        try:
            self.folder.parent.symlink_to(target, target_is_directory=True)
        except OSError:
            self.skipTest('Symlinks not permitted here.')
        with self.assertRaises(ValueError):
            self.add('started')
        with self.assertRaises(ValueError):
            self.report()
        self.assertFalse(list(target.iterdir()))


if __name__ == '__main__':
    unittest.main()
