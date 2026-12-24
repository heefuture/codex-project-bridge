import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'codebuddy-delegate/scripts'))
from routing import choose

class RoutingTest(unittest.TestCase):
    def test_override_both_directions(self):
        self.assertEqual(choose("economy", "smart", "fix"), ("smart", "codebuddy", None))
        self.assertEqual(choose("smart", "economy", "tests"), ("economy", "codebuddy", None))
        self.assertEqual(choose("economy", "solo", "implementation"), ("solo", "codex", "policy"))

    def test_solo_lock(self):
        for requested in (None, "economy", "smart", "solo"):
            with self.subTest(requested=requested):
                self.assertEqual(choose("solo", requested, "review"), ("solo", "codex", "policy"))

    def test_local_reasons_win(self):
        for kind in ("analysis", "review", "sensitive"):
            with self.subTest(kind=kind):
                self.assertEqual(choose("economy", None, kind), ("economy", "codex", kind))
                self.assertEqual(choose("smart", "economy", kind, "quota"), ("economy", "codex", kind))

    def test_eligible_batch_work(self):
        for kind in ("small", "docs"):
            with self.subTest(kind=kind):
                self.assertEqual(choose("smart", None, kind), ("smart", "codex", "small"))
                self.assertEqual(choose("smart", None, kind, "technical"), ("smart", "codex", "technical"))
                self.assertEqual(choose("economy", None, kind), ("economy", "codebuddy", None))
        for kind in ("implementation", "refactor", "fix", "tests"):
            with self.subTest(kind=kind):
                self.assertEqual(choose("smart", None, kind), ("smart", "codebuddy", None))
                self.assertEqual(choose("smart", None, kind, "quota"), ("smart", "codex", "quota"))

    def test_explicit_reasons(self):
        reasons = ("small", "sensitive", "policy", "quota", "technical",
                   "failed", "uncertain", "analysis", "review", "user")
        for reason in reasons:
            with self.subTest(reason=reason):
                self.assertEqual(choose("economy", None, "fix", reason), ("economy", "codex", reason))

    def test_rejects_unknown_inputs(self):
        cases = (
            ("fast", None, "fix", None),
            ("economy", "fast", "fix", None),
            ("economy", None, "deploy", None),
            ("economy", None, "fix", "bogus"),
            ("solo", None, "fix", "bogus"),
        )
        for args in cases:
            with self.subTest(args=args):
                with self.assertRaises(ValueError):
                    choose(*args)

if __name__ == "__main__":
    unittest.main()
