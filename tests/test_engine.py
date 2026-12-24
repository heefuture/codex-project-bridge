import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[1] / 'codebuddy-delegate' / 'scripts' / 'engine.py'
LF = chr(10)
CRLF = chr(13) + chr(10)
NLB = bytes((10,))
CRLF_BYTES = bytes((13, 10))


def _write_json(path, obj):
    path.write_bytes(json.dumps(obj, ensure_ascii=False).encode('utf-8'))


def _run_engine(control_path, messages, cwd):
    payload = ''.join(json.dumps(message, ensure_ascii=False) + LF for message in messages)
    return subprocess.run(
        [sys.executable, '-I', '-B', '-X', 'utf8', str(ENGINE), str(control_path)],
        input=payload,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding='utf-8',
        cwd=str(cwd),
        timeout=30,
        check=False,
    )


def _by_id(proc):
    responses = {}
    for line in proc.stdout.splitlines():
        if line.strip():
            obj = json.loads(line)
            responses[obj.get('id')] = obj
    return responses


def _call(req_id, name, arguments):
    return {
        'jsonrpc': '2.0',
        'id': req_id,
        'method': 'tools/call',
        'params': {'name': name, 'arguments': arguments},
    }


def _tool_text(response):
    return response['result']['content'][0]['text']


class EngineTests(unittest.TestCase):
    def _setup(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        work = root / 'work'
        work.mkdir()
        proof = root / 'proof.jsonl'
        control = root / 'control.json'
        return root, work, proof, control

    def test_initialize_ping_tools_list_and_notification(self):
        root, work, proof, control = self._setup()
        (work / 'main.py').write_bytes(b'VALUE = 1' + NLB)
        _write_json(control, {
            'work': str(work),
            'files': ['main.py'],
            'write': [],
            'checks': True,
            'proof': str(proof),
        })
        messages = [
            {
                'jsonrpc': '2.0',
                'id': 1,
                'method': 'initialize',
                'params': {
                    'protocolVersion': '2025-03-26',
                    'capabilities': {},
                    'clientInfo': {'name': 'test', 'version': '1'},
                },
            },
            {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
            {'jsonrpc': '2.0', 'id': 2, 'method': 'ping'},
            {'jsonrpc': '2.0', 'id': 3, 'method': 'tools/list', 'params': {}},
        ]
        proc = _run_engine(control, messages, root)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        responses = _by_id(proc)
        self.assertEqual(set(responses), {1, 2, 3})
        init_result = responses[1]['result']
        self.assertEqual(init_result['protocolVersion'], '2025-03-26')
        self.assertIn('tools', init_result['capabilities'])
        self.assertEqual(responses[2]['result'], {})
        tools = responses[3]['result']['tools']
        self.assertEqual([tool['name'] for tool in tools], ['read_file', 'search', 'write_file', 'verify'])
        for tool in tools:
            self.assertEqual(tool['inputSchema']['type'], 'object')

    def test_read_write_crlf_search_verify_and_denials(self):
        root, work, proof, control = self._setup()
        main_src = (
            b'def value():' + NLB
            + b'    return 1' + NLB + NLB
            + b'raise RuntimeError(1)' + NLB
        )
        (work / 'main.py').write_bytes(main_src)
        config_text = json.dumps({'ok': True})
        (work / 'config.json').write_bytes(config_text.encode('utf-8') + NLB)
        (work / 'notes.txt').write_bytes(b'original' + NLB)
        (work / 'editable.txt').write_bytes(b'old' + CRLF_BYTES)
        _write_json(control, {
            'work': str(work),
            'files': ['main.py', 'config.json', 'notes.txt', 'editable.txt', 'created.py'],
            'write': ['editable.txt', 'created.py'],
            'checks': True,
            'proof': str(proof),
        })
        messages = [
            {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2025-03-26'}},
            {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list', 'params': {}},
            _call(3, 'read_file', {'path': 'main.py'}),
            _call(4, 'read_file', {'path': '../secret.txt'}),
            _call(5, 'write_file', {'path': 'notes.txt', 'content': 'changed' + LF}),
            _call(6, 'write_file', {'path': 'editable.txt', 'content': 'line1' + LF + 'line2' + LF}),
            _call(7, 'write_file', {'path': 'created.py', 'content': 'print(42)' + LF}),
            _call(8, 'read_file', {'path': 'editable.txt'}),
            _call(9, 'verify', {}),
            _call(10, 'search', {'query': 'value'}),
            _call(11, 'write_file', {'path': 'created.py', 'content': ''}),
            _call(12, 'read_file', {'path': 'config.json'}),
        ]
        proc = _run_engine(control, messages, root)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        responses = _by_id(proc)
        self.assertEqual(set(responses), set(range(1, 13)))
        self.assertEqual(_tool_text(responses[3]), main_src.decode('utf-8'))
        self.assertTrue(responses[4]['result']['isError'])
        self.assertTrue(responses[5]['result']['isError'])
        self.assertFalse(responses[6]['result']['isError'])
        self.assertFalse(responses[7]['result']['isError'])
        self.assertEqual(_tool_text(responses[8]), 'line1' + CRLF + 'line2' + CRLF)
        verify_summary = json.loads(_tool_text(responses[9]))
        self.assertEqual(verify_summary, {'ok': True, 'count': 3, 'errors': []})
        self.assertFalse(responses[9]['result']['isError'])
        search_text = _tool_text(responses[10])
        self.assertIn('main.py:1:', search_text)
        self.assertIn('value', search_text)
        self.assertTrue(responses[11]['result']['isError'])
        self.assertEqual(_tool_text(responses[12]), config_text + LF)
        self.assertEqual((work / 'editable.txt').read_bytes(), b'line1' + CRLF_BYTES + b'line2' + CRLF_BYTES)
        self.assertEqual((work / 'notes.txt').read_bytes(), b'original' + NLB)
        self.assertEqual((work / 'created.py').read_bytes(), b'print(42)' + NLB)
        proof_records = [json.loads(line) for line in proof.read_bytes().decode('utf-8').splitlines()]
        self.assertEqual(proof_records, [
            {'tool': 'write_file', 'ok': True, 'count': 0},
            {'tool': 'write_file', 'ok': True, 'count': 0},
            {'tool': 'verify', 'ok': True, 'count': 3},
        ])

    def test_verify_reports_errors_and_count_zero(self):
        root, work, proof, control = self._setup()
        (work / 'bad.py').write_bytes(b'x = 1' + NLB + b'if True print(x)' + NLB)
        dq = chr(34)
        bad_json = '{' + LF + '  ' + dq + 'a' + dq + ': 1,' + LF + '}' + LF
        (work / 'data.json').write_bytes(bad_json.encode('utf-8'))
        (work / 'readme.txt').write_bytes(b'text' + NLB)
        _write_json(control, {
            'work': str(work),
            'files': ['bad.py', 'data.json', 'readme.txt'],
            'write': [],
            'checks': True,
            'proof': str(proof),
        })
        messages = [
            {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2025-03-26'}},
            _call(2, 'verify', {}),
        ]
        proc = _run_engine(control, messages, root)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        response = _by_id(proc)[2]
        self.assertTrue(response['result']['isError'])
        summary = json.loads(_tool_text(response))
        self.assertFalse(summary['ok'])
        self.assertEqual(summary['count'], 2)
        errors = {item['file']: item for item in summary['errors']}
        self.assertEqual(errors['bad.py']['line'], 2)
        with self.assertRaises(json.JSONDecodeError) as invalid:
            json.loads(bad_json)
        self.assertEqual(errors['data.json']['line'], invalid.exception.lineno)
        proof_records = [json.loads(line) for line in proof.read_bytes().decode('utf-8').splitlines()]
        self.assertEqual(proof_records, [{'tool': 'verify', 'ok': False, 'count': 2}])

        root2, work2, proof2, control2 = self._setup()
        (work2 / 'notes.txt').write_bytes(b'text' + NLB)
        _write_json(control2, {
            'work': str(work2),
            'files': ['notes.txt'],
            'write': [],
            'checks': True,
            'proof': str(proof2),
        })
        proc2 = _run_engine(control2, [
            {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2025-03-26'}},
            _call(2, 'verify', {}),
        ], root2)
        self.assertEqual(proc2.returncode, 0, proc2.stderr)
        response2 = _by_id(proc2)[2]
        self.assertTrue(response2['result']['isError'])
        summary2 = json.loads(_tool_text(response2))
        self.assertFalse(summary2['ok'])
        self.assertEqual(summary2['count'], 0)
        self.assertEqual(summary2['errors'], [])
        proof_records2 = [json.loads(line) for line in proof2.read_bytes().decode('utf-8').splitlines()]
        self.assertEqual(proof_records2, [{'tool': 'verify', 'ok': False, 'count': 0}])


if __name__ == '__main__':
    unittest.main()
