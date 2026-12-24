"""Policy configuration and authorization for Codex Project Bridge v3."""

import hashlib
import json
import os
import re
import stat
import unicodedata
from pathlib import Path, PurePosixPath

_KEY_RE = re.compile(r"[0-9a-f]{64}")
_DRIVE_RE = re.compile(r"[A-Za-z]:")
_MAX_CONFIG_BYTES = 1 << 20
_MISSING = object()
_GLOBAL_FIELDS = ("version", "mode", "timeoutSeconds", "maxRevisions", "maxCalls")
_PROJECT_SWITCH_FIELDS = ("mode", "timeoutSeconds", "maxRevisions", "maxCalls")
_PROJECT_BOOL_FIELDS = ("share", "quota", "worktree", "tests")
_PROJECT_LIST_FIELDS = ("read", "write", "deny")
_TOP_LEVEL_FIELDS = frozenset((*_GLOBAL_FIELDS, "projects"))
_PROJECT_FIELDS = frozenset(
    (*_PROJECT_SWITCH_FIELDS, *_PROJECT_BOOL_FIELDS, *_PROJECT_LIST_FIELDS)
)
_MODES = frozenset(("economy", "smart", "solo"))
_DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "references" / "config.default.json"


def home() -> Path:
    configured = os.environ.get("CODEX_HOME")
    base = Path(configured) if configured else Path.home() / ".codex"
    if not base.is_absolute() or '..' in base.parts:
        raise ValueError("CODEX_HOME must be an absolute, user-controlled directory")
    return base / "project-bridge"


def key(project: Path) -> str:
    normalized = os.path.normcase(str(Path(project).resolve()))
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _is_junction(path: Path) -> bool:
    checker = getattr(path, "is_junction", None)
    if checker is None:
        return False
    try:
        return bool(checker())
    except (AttributeError, NotImplementedError, OSError):
        return False


def _safe_directory(path: Path, *, optional: bool) -> bool:
    try:
        info = path.lstat()
    except FileNotFoundError:
        if optional:
            return False
        raise ValueError("invalid config directory")
    except OSError as exc:
        raise ValueError("invalid config directory") from exc
    if stat.S_ISLNK(info.st_mode) or _is_junction(path) or not stat.S_ISDIR(info.st_mode):
        raise ValueError("invalid config directory")
    return True


def _reject_constant(_value):
    raise ValueError("invalid JSON constant")


def _unique_object(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("duplicate JSON key")
        result[name] = value
    return result


def _read_config(path: Path, *, optional: bool):
    if not _safe_directory(path.parent, optional=optional):
        return _MISSING
    _safe_directory(path.parent.parent, optional=False)
    try:
        info = path.lstat()
    except FileNotFoundError:
        if optional:
            return _MISSING
        raise ValueError("config unavailable")
    except OSError as exc:
        raise ValueError("config unavailable") from exc
    if (
        stat.S_ISLNK(info.st_mode)
        or _is_junction(path)
        or not stat.S_ISREG(info.st_mode)
        or info.st_nlink > 1
        or info.st_size > _MAX_CONFIG_BYTES
    ):
        raise ValueError("invalid config file")
    try:
        with path.open("rb") as stream:
            live = os.fstat(stream.fileno())
            if (
                not stat.S_ISREG(live.st_mode)
                or live.st_nlink > 1
                or live.st_size > _MAX_CONFIG_BYTES
            ):
                raise ValueError("invalid config file")
            raw = stream.read(_MAX_CONFIG_BYTES + 1)
    except ValueError:
        raise
    except OSError as exc:
        raise ValueError("config unavailable") from exc
    if len(raw) > _MAX_CONFIG_BYTES:
        raise ValueError("config too large")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("invalid config encoding") from exc
    try:
        return json.loads(
            text,
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except (json.JSONDecodeError, ValueError, RecursionError) as exc:
        raise ValueError("invalid config JSON") from exc


def _validate_mode(value) -> None:
    if not isinstance(value, str) or value not in _MODES:
        raise ValueError("invalid mode")


def _validate_int(value, minimum: int, maximum: int) -> None:
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError("invalid integer setting")


def _validate_pattern(pattern) -> None:
    if not isinstance(pattern, str) or not pattern or "\\" in pattern or "\x00" in pattern:
        raise ValueError("invalid path pattern")
    pure = PurePosixPath(pattern)
    if pure.is_absolute() or pattern.startswith("/") or _DRIVE_RE.match(pattern):
        raise ValueError("invalid path pattern")
    if ".." in pure.parts:
        raise ValueError("invalid path pattern")


def _validate_patterns(value) -> None:
    if type(value) is not list:
        raise ValueError("invalid path pattern list")
    for pattern in value:
        _validate_pattern(pattern)


def _validate_project(entry) -> None:
    if not isinstance(entry, dict) or not set(entry) <= _PROJECT_FIELDS:
        raise ValueError("invalid project config")
    if "mode" in entry:
        _validate_mode(entry["mode"])
    if "timeoutSeconds" in entry:
        _validate_int(entry["timeoutSeconds"], 10, 1800)
    if "maxRevisions" in entry:
        _validate_int(entry["maxRevisions"], 0, 2)
    if "maxCalls" in entry:
        _validate_int(entry["maxCalls"], 1, 30)
    for field in _PROJECT_BOOL_FIELDS:
        if field in entry and type(entry[field]) is not bool:
            raise ValueError("invalid project grant")
    for field in _PROJECT_LIST_FIELDS:
        if field in entry:
            _validate_patterns(entry[field])


def _validate_config(data, *, require_all: bool) -> None:
    if not isinstance(data, dict) or not set(data) <= _TOP_LEVEL_FIELDS:
        raise ValueError("invalid config")
    if require_all:
        for field in _GLOBAL_FIELDS:
            if field not in data:
                raise ValueError("incomplete config")
        if "projects" not in data:
            raise ValueError("incomplete config")
    if "version" in data and (type(data["version"]) is not int or data["version"] != 3):
        raise ValueError("invalid config version")
    if "mode" in data:
        _validate_mode(data["mode"])
    if "timeoutSeconds" in data:
        _validate_int(data["timeoutSeconds"], 10, 1800)
    if "maxRevisions" in data:
        _validate_int(data["maxRevisions"], 0, 2)
    if "maxCalls" in data:
        _validate_int(data["maxCalls"], 1, 30)
    if "projects" in data:
        projects = data["projects"]
        if not isinstance(projects, dict):
            raise ValueError("invalid projects")
        for project_key, entry in projects.items():
            if not isinstance(project_key, str) or _KEY_RE.fullmatch(project_key) is None:
                raise ValueError("invalid project key")
            _validate_project(entry)


def _normalize_pattern(pattern) -> str:
    _validate_pattern(pattern)
    return unicodedata.normalize("NFC", PurePosixPath(pattern).as_posix()).casefold()


def _normalize_task_path(value) -> str:
    if not isinstance(value, str) or not value or "\x00" in value:
        raise ValueError("invalid task path")
    normalized = value.replace("\\", "/")
    pure = PurePosixPath(normalized)
    if normalized.startswith("/") or pure.is_absolute() or _DRIVE_RE.match(normalized):
        raise ValueError("invalid task path")
    if ".." in pure.parts:
        raise ValueError("invalid task path")
    text = pure.as_posix()
    if text in ("", "."):
        raise ValueError("invalid task path")
    return unicodedata.normalize("NFC", text).casefold()


def _pattern_list(mapping: dict, field: str) -> list[str]:
    value = mapping.get(field, [])
    if not isinstance(value, (list, tuple)):
        raise ValueError("invalid path pattern list")
    return [_normalize_pattern(pattern) for pattern in value]


def _task_paths(task: dict, field: str) -> list[str]:
    value = task.get(field, [])
    if not isinstance(value, (list, tuple)):
        raise ValueError("invalid task paths")
    return [_normalize_task_path(item) for item in value]


def _matches(path: str, patterns: list[str]) -> bool:
    pure = PurePosixPath(path)
    return any(pure.full_match(pattern) for pattern in patterns)


def settings(project: Path) -> dict:
    template = _read_config(_DEFAULT_CONFIG, optional=False)
    _validate_config(template, require_all=True)
    user = _read_config(home() / "config.json", optional=True)
    if user is _MISSING:
        config = {field: template[field] for field in _GLOBAL_FIELDS}
        projects = template["projects"]
    else:
        _validate_config(user, require_all=False)
        config = {field: template[field] for field in _GLOBAL_FIELDS}
        for field in _GLOBAL_FIELDS:
            if field in user:
                config[field] = user[field]
        projects = user.get("projects", {})
    entry = projects.get(key(project), {})
    result = dict(config)
    for field in _PROJECT_SWITCH_FIELDS:
        if field in entry:
            result[field] = entry[field]
    if config["mode"] == "solo":
        result["mode"] = "solo"
    for field in _PROJECT_BOOL_FIELDS:
        result[field] = entry.get(field, False)
    for field in _PROJECT_LIST_FIELDS:
        result[field] = list(entry.get(field, []))
    return result


def enforce(cfg: dict, task: dict, engine: str, *, once=False, allow_tests=False) -> None:
    if not isinstance(cfg, dict) or not isinstance(task, dict):
        raise ValueError("invalid policy request")
    if engine not in ("candidate", "worktree"):
        raise ValueError("invalid engine")
    if cfg.get("mode") == "solo":
        raise ValueError("solo mode cannot be delegated")
    read_paths = _task_paths(task, "read")
    write_paths = _task_paths(task, "write")
    read_allow = _pattern_list(cfg, "read")
    write_allow = _pattern_list(cfg, "write")
    deny = _pattern_list(cfg, "deny")
    for path in (*read_paths, *write_paths):
        if _matches(path, deny):
            raise ValueError("path denied")
    if not once:
        if cfg.get("share") is not True or cfg.get("quota") is not True:
            raise ValueError("missing share or quota grant")
        for path in read_paths:
            if not (_matches(path, read_allow) or _matches(path, write_allow)):
                raise ValueError("read path not allowed")
        for path in write_paths:
            if not _matches(path, write_allow):
                raise ValueError("write path not allowed")
        if engine == "worktree" and cfg.get("worktree") is not True:
            raise ValueError("missing worktree grant")
        if allow_tests and cfg.get("tests") is not True:
            raise ValueError("missing tests grant")
        return None
    if read_allow or write_allow:
        for path in read_paths:
            if not (_matches(path, read_allow) or _matches(path, write_allow)):
                raise ValueError("read path not allowed")
    if read_allow or write_allow:
        for path in write_paths:
            if not _matches(path, write_allow):
                raise ValueError("write path not allowed")
    return None
