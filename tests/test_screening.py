"""Offline text screening tests using synthetic markers."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "codebuddy-delegate/scripts"))
from screening import ERROR_MESSAGE, screen


class ScreenTests(unittest.TestCase):
    def assertRejected(self, value):
        with self.assertRaises(ValueError) as context:
            screen(value)
        self.assertEqual(str(context.exception), ERROR_MESSAGE)

    def test_rejects_non_text_and_controls(self):
        for value in (None, b"text", 123, ["text"], {"text": 1}, "before\0after", "\x01", "\ud800"):
            with self.subTest(kind=type(value).__name__):
                self.assertRejected(value)

    def test_returns_benign_text_unchanged(self):
        for value in ("", "中文", "\ufeffmulti\r\nline\ttext", "task-" + "A" * 24):
            self.assertIs(screen(value), value)

    def test_rejects_private_key_headers(self):
        begin = "-----BEGIN "
        for label in ("", "RSA ", "EC ", "OPENSSH ", "ENCRYPTED "):
            with self.subTest(label=label):
                self.assertRejected(begin + label + "PRIVATE KEY-----")
        self.assertRejected(begin + "PGP PRIVATE KEY BLOCK-----")
        screen(begin + "PUBLIC KEY-----")

    def test_provider_prefixes(self):
        for prefix in ("sk-", "github_pat_", "AKIA", "ASIA", *("gh" + c + "_" for c in "pousr")):
            with self.subTest(prefix=prefix):
                screen(prefix + "A" * 15)
                self.assertRejected("hint=" + prefix + "A" * 16)
        self.assertRejected("sk-" + "proj-" + "A" * 20)

    def test_bearer_credentials(self):
        for prefix in ("Bearer ", "Authorization: bearer ", "Authorization:" + "\tBEARER\t"):
            self.assertRejected(prefix + "B" * 8)
        screen("The Bearer token is supplied by the caller.")

    def test_credential_literals(self):
        for name in ("token", "secret", "password", "api_key", "API-KEY", "Authorization",
                     "ACCESS_TOKEN", "clientSecret", "DB_PASSWORD"):
            for pattern in ("{}={}", "{} = {}", '{} = "{}"', "{{'{}': '{}'}}", "{}: str = '{}'"):
                with self.subTest(name=name, pattern=pattern):
                    self.assertRejected(pattern.format(name, "a" * 8))
        self.assertRejected(json.dumps({"nested": {"apiKey": "v" * 8}}))
        self.assertRejected("export TOKEN=" + "v" * 8)
        self.assertRejected("self." + "token" + " = '" + "v" * 8 + "'")
        self.assertRejected("token" + ' = "' + 'x' * 4 + ' ' + 'y' * 4 + '"')
        self.assertRejected('token = os.getenv("TOKEN"), secret=' + 'x' * 8)
        self.assertRejected("token" + ' = os.getenv("TOKEN", "' + 'x' * 8 + '")')
        self.assertRejected("password" + ' = "os.getenv()"')

    def test_punctuation_and_templates_do_not_mask_literals(self):
        for value in ('x' * 7 + ')', 'x' * 3 + ';' + 'x' * 5, '$VAR-' + 'x' * 8,
                      '`' + 'x' * 8 + '`', '"""\n' + 'x' * 8 + '"""'):
            self.assertRejected('secret' + '=' + value)

    def test_allows_ordinary_names_and_metadata(self):
        for name in ("key", "primary_key", "public_key", "password_hint", "api_key_header",
                     "secret_name", "tokenizer", "token_count"):
            screen(name + " = " + '"' + "a" * 16 + '"')
        screen("def verify(token: str, secret: str, password: str, key: str):")

    def test_error_message_does_not_echo_input(self):
        marker = "marker-" + "x" * 8
        with self.assertRaises(ValueError) as context:
            screen("password" + "=" + marker)
        self.assertNotIn(marker, str(context.exception))


class BridgeRegression(unittest.TestCase):
    def test_code_references_are_not_literals(self):
        for source in (
            'token = uuid.uuid4().hex',
            'token = secrets.token_hex(16)',
            'secret = os.environ["CLIENT_SECRET"]',
            'password = os.getenv("DB_PASSWORD")',
            'token = os.getenv(key)',
            'token = $env:ACCESS_TOKEN',
            'token = ${ACCESS_TOKEN}',
            'token = %ACCESS_TOKEN%',
            'api_key = os.environ.get("SERVICE_KEY")',
            'const token = process.env.ACCESS_TOKEN',
            'authorization = entry.get("authorization")',
            'authorization = data.get("authorization", "strict")',
            'authorization=args.authorization)',
            '{"authorization": authorization, **lists}',
            'updated["authorization"] = requested',
            'print(f"Global authorization: {effective}.")',
            '{"other": {"authorization": False}}},',
            '{"projects": {key: {"authorization": value}}},',
            '{"authorization": "trusted"}',
            "authorization: 'strict'",
            'task-' + 'a' * 32,
        ):
            with self.subTest(source=source):
                self.assertEqual(screen(source), source)
