"""Routing policy for Codex/CodeBuddy delegation."""

_MODES = ("direct", "economy", "smart", "solo")
_HARD_KINDS = ("analysis", "review", "sensitive")
_OTHER_KINDS = ("implementation", "refactor", "fix", "tests", "docs", "small")
_KINDS = _HARD_KINDS + _OTHER_KINDS
_REASONS = (
    "small", "sensitive", "policy", "quota", "technical",
    "failed", "uncertain", "analysis", "review", "user",
)


def choose(configured, requested, kind, reason=None) -> tuple[str, str, str | None]:
    """Return (effective mode, owner, reason) for one request."""
    if configured not in _MODES:
        raise ValueError(f"unknown configured mode: {configured!r}")
    if requested is not None and requested not in _MODES:
        raise ValueError(f"unknown requested mode: {requested!r}")
    if kind not in _KINDS:
        raise ValueError(f"unknown kind: {kind!r}")
    if reason is not None and reason not in _REASONS:
        raise ValueError(f"unknown reason: {reason!r}")

    mode = "solo" if configured == "solo" else requested or configured

    if mode == "solo":
        resolved = "policy"
    elif kind in _HARD_KINDS:
        resolved = kind
    elif reason is None and mode == "smart" and kind in ("small", "docs"):
        resolved = "small"
    else:
        resolved = reason
    owner = "codex" if resolved is not None else "codebuddy"
    return mode, owner, resolved
