"""Conservative text checks for both requests and returned files."""
import re

ERROR_MESSAGE = "Invalid text or possible secret. Keep this task local."

_PRIVATE_KEY_RE = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----",
    re.IGNORECASE,
)
_KEY_RE = re.compile(
    r"(?:(?<![A-Za-z0-9])sk-|gh[pousr]_|github_pat_|AKIA|ASIA)[A-Za-z0-9_-]{16,}"
)
_BEARER_RE = re.compile(r"\bbearer[ \t]+[A-Za-z0-9._~+/=-]{8,}", re.IGNORECASE)
_INVALID_TEXT = re.compile(r"[\x00-\x08\x0b\x0e-\x1f\x7f\ud800-\udfff]")

# Match the field first. A dynamic expression for one field cannot conceal
# a literal assigned to a different field on the same line.
_ASSIGNMENT = re.compile(
    r"""(?:\b|_)(?P<field>(?:access|refresh|auth|session|client)?[_-]?token|"""
    r"""password|passwd|(?:client[_-]?)?secret|(?:api|access|secret)[_-]?key|authorization)"""
    r"""\b["']?\]?\s*(?::\s*(?:str|string|bytes|SecretStr)\s*(?==))?"""
    r"""(?::=?|=(?![=>]))\s*""",
    re.IGNORECASE,
)
_QUOTED = re.compile(
    r"""[rRbBuUfF]{0,2}(?P<quote>["']{3}|["'`])(?:\r?\n[ \t]*)?"""
    r"""(?P<content>(?:\\.|(?!(?P=quote))[^\r\n\\])*)"""
)
_UNQUOTED = re.compile(r"""[^\s"'`]+""")
_TEMPLATE = re.compile(
    r"""(?:Bearer )?(?:\$\{[\w.]+\}|\$[A-Za-z_]\w*|%\w+%|\{[\w.]+\}|<\w+>)"""
    r"""(?=$|[\s,;)}\]"']|\.(?=[\s"']))""",
    re.IGNORECASE,
)
_DYNAMIC = re.compile(
    r"""(?:(?:uuid\.)?uuid4\(\)(?:\.hex)?|(?:secrets\.)?token_(?:hex|urlsafe|bytes)\(\s*\d*\s*\)"""
    r"""|(?:os\.)?environ\[["'][\w.-]+["']\]"""
    r"""|(?:process\.env\.|import\.meta\.env\.|\$env:)\w+"""
    r"""|(?:[\w.]+\.get|(?:os\.)?getenv|System\.getenv)\(\s*(?:["'][\w.-]+["']|\w+)"""
    r"""(?:\s*,\s*(?:None|["']\w{0,7}["']))?\s*\)"""
    r"""|(?:[\w.]+\.)?(?:getpass|get_token)\(\)"""
    r"""|True|False|true|false|null|None|Optional\[str\]|SecretStr"""
    r"""|(?:args|config|settings|self|options)\.\w+)"""
    r"""(?=$|[\s,;)}\]"'`])"""
)


def _suspicious(text: str, assignment: re.Match[str]) -> bool:
    start = assignment.end()
    if quoted := _QUOTED.match(text, start):
        value = quoted["content"]
    else:
        if _DYNAMIC.match(text, start) or _TEMPLATE.match(text, start):
            return False
        raw = _UNQUOTED.match(text, start)
        if not raw:
            return False
        # JSON-like source may end a short identifier with several closing
        # delimiters. Count the identifier, not the surrounding structure.
        value = raw[0]
        if assignment["field"].lower() == "authorization" and re.fullmatch(
                r"[A-Za-z_]\w{0,6}[}\]),;]+", value):
            return False
        # Mapping references occur in Python code, e.g. cfg["authorization"] = mode.
        if assignment["field"].lower() == "authorization" and (
            value.rstrip(",;)}]") == "authorization" or ("]" in assignment[0] and value.isidentifier())
        ):
            return False
    return len(value) >= 8 and not _TEMPLATE.fullmatch(value)


def screen(value: str) -> str:
    """Reject possible credentials without including source text in errors."""
    if (
        not isinstance(value, str)
        or _INVALID_TEXT.search(value)
        or _PRIVATE_KEY_RE.search(value)
        or _KEY_RE.search(value)
        or _BEARER_RE.search(value)
        or any(_suspicious(value, match) for match in _ASSIGNMENT.finditer(value))
    ):
        raise ValueError(ERROR_MESSAGE)
    return value
