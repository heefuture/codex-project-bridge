import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "codebuddy-delegate/scripts"))

from recovery import candidate_packet, final_result, salvage


class RecoveryTest(unittest.TestCase):
    def test_final_legacy_and_diagnostics(self):
        raw = "\ufeffPowerShell version detection failed for x\r\n{\"result\":\"ok\"}".encode()
        self.assertEqual(final_result(raw), {"result": "ok"})

    def test_final_streaming(self):
        events = [{"type": "assistant", "message": "secret"}, {"type": "result", "result": "ok"}]
        self.assertEqual(final_result(json.dumps(events).encode()), events[-1])
        ndjson = "\n".join(json.dumps(event) for event in events).encode()
        self.assertEqual(final_result(ndjson), events[-1])

    def test_final_rejects_bad_input(self):
        bad = [b"not json", b"{}", b'{"result":"a","result":"b"}',
               b'[{"type":"result"},{"type":"result"}]', b'[{"type":"result","x":1}']
        for raw in bad:
            with self.assertRaises(ValueError) as ctx: final_result(raw)
            self.assertNotIn("not json", str(ctx.exception))

    def test_failed_or_cross_session_events(self):
        end = {"type":"result","result":"ok","session_id":"demo"}
        for bad in ({"sessionId":"other"}, {"permission_denials":["read"]}, {"is_error":True}):
            with self.assertRaises(ValueError):
                final_result(json.dumps([bad,end]).encode())

    def test_candidate_packet(self):
        packet = {"summary": "s", "files": [{"path": "a", "content": "x"}]}
        text = json.dumps(packet)
        self.assertEqual(candidate_packet(text), packet)
        self.assertEqual(candidate_packet("```json\n" + text + "\n```"), packet)
        self.assertEqual(candidate_packet("```\n" + text + "\n```"), packet)
        bad = [text + " tail", '{"summary":"s","summary":"t","files":[]}', '{"summary":1,"files":[]}']
        for value in bad:
            with self.assertRaises(ValueError): candidate_packet(value)

    def test_salvage_truncated_and_header(self):
        raw = '{"summary":"s","files":[{"path":"a","content":"ok"},{"path":"b","content":"cut'
        self.assertEqual(salvage(raw), [{"path": "a", "content": "ok"}])
        nested = '{"summary":"x","meta":{"files":[{"path":"bad"}]},"files":[{"path":"good"}]'
        self.assertEqual(salvage(nested), [])
        self.assertEqual(salvage('{"files":[{"path":"a"}, 2, {"path":"c"}]}'), [{"path": "a"}])
        self.assertEqual(salvage('prefix {"files":[{"path":"a"}]}'), [])
