import subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "codebuddy-delegate/scripts"))
import runtime

class Clock:
    def __init__(self): self.now = 0.0
    def __call__(self): return self.now

class FakeProc:
    def __init__(self, clock, paths, events=(), finish=None):
        self.clock, self.paths, self.events, self.finish = clock, paths, list(events), finish
        self.calls = []
    def communicate(self, input=None, timeout=None):
        self.calls.append((input, timeout))
        end = self.clock.now + timeout
        if self.finish is not None: end = min(end, self.finish)
        self.clock.now = end
        while self.events and self.events[0][0] <= end:
            _, out_size, err_size = self.events.pop(0)
            for path, size in zip(self.paths, (out_size, err_size)):
                if size:
                    with path.open("ab") as stream:
                        stream.truncate(stream.seek(0, 2) + size)
        if self.finish is not None and end >= self.finish: return b"", b""
        raise subprocess.TimeoutExpired("fake", timeout)

class MonitorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.paths = (root / "out", root / "err")
        for path in self.paths: path.write_bytes(b"")
        self.clock = Clock()
        patcher = mock.patch.object(runtime.time, "monotonic", self.clock)
        patcher.start()
        self.addCleanup(patcher.stop)
    def proc(self, events=(), finish=None): return FakeProc(self.clock, self.paths, events, finish)
    def test_extension_and_payload(self):
        events = [(i / 2, 10, 0) for i in range(1, 12)]
        proc = self.proc(events, finish=6)
        stats = runtime.monitor(proc, b"payload", *self.paths, 10, soft=3, idle=2)
        self.assertEqual(stats, {"elapsed_ms": 6000, "first_ms": 500, "stdout_bytes": 110, "soft_extended": True})
        self.assertEqual(proc.calls[0][0], b"payload")
        self.assertTrue(all(call[0] is None for call in proc.calls[1:]))
        self.assertTrue(all(0 < call[1] <= 0.5 for call in proc.calls))
    def test_idle_ignores_stderr(self):
        proc = self.proc([(i, 0, 5) for i in range(1, 10)])
        with self.assertRaises(runtime.MonitorError) as ctx:
            runtime.monitor(proc, b"x", *self.paths, 10, soft=10, idle=2)
        self.assertEqual(ctx.exception.reason, "idle_timeout")
        self.assertEqual(ctx.exception.stats["stdout_bytes"], 0)
        self.assertIsNone(ctx.exception.stats["first_ms"])
    def test_hard(self):
        proc = self.proc([(i / 2, 1, 0) for i in range(1, 20)])
        with self.assertRaises(runtime.MonitorError) as ctx:
            runtime.monitor(proc, b"x", *self.paths, 3, soft=1, idle=5)
        self.assertEqual(ctx.exception.reason, "hard_timeout")
        self.assertEqual(ctx.exception.stats["elapsed_ms"], 3000)
    def test_output_limit(self):
        for index in (0, 1):
            with self.subTest(index=index):
                for path in self.paths: path.write_bytes(b"")
                self.clock.now = 0.0
                size = runtime.MAX_OUTPUT_BYTES + 1
                event = (0.1, size, 0) if index == 0 else (0.1, 0, size)
                with self.assertRaises(runtime.MonitorError) as ctx:
                    runtime.monitor(self.proc([event]), b"x", *self.paths, 10)
                self.assertEqual(ctx.exception.reason, "output_limit")
if __name__ == "__main__": unittest.main()
