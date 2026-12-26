"""Local event counts for one project. The caller supplies a private physical directory."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import uuid


ID = re.compile(r'[A-Za-z0-9_-]{1,48}')
REASONS = ('small', 'sensitive', 'policy', 'quota', 'technical', 'failed', 'uncertain',
           'analysis', 'review', 'user')
TASKS = ('planned_cb', 'planned_codex', 'accepted', 'partial', 'recovered', 'rejected', 'fallback')
FAILURES = ('', 'idle_timeout', 'hard_timeout', 'output_limit', 'screening', 'missing_tools',
            'invalid_reply', 'cli_exit', 'launch', 'review')
CALLS = ('started', 'revision', 'completed', 'failed')
TOTALS = ('cb_checks', 'cb_tests', 'cb_suites', 'codex_tests', 'elapsed_ms', 'stdout_bytes',
          'first_ms', 'first_samples', 'soft_extensions', 'output_tokens')
EVENTS = TASKS + CALLS + TOTALS


def _key(value):
    if type(value) is not str or not ID.fullmatch(value):
        raise ValueError('Use a short opaque identifier.')
    return hashlib.sha256(value.encode('ascii')).hexdigest()


def _validate(event, reason, count):
    if type(event) is not str or event not in EVENTS:
        raise ValueError('Invalid event.')
    allowed = REASONS if event in ('planned_codex', 'fallback') else ('',)
    if event == 'failed':
        allowed = FAILURES
    elif event == 'planned_cb':
        allowed = ('','direct','candidate')
    if type(reason) is not str or reason not in allowed:
        raise ValueError('Invalid reason for this event.')
    if type(count) is not int or not (0 <= count <= 2**63 - 1) or (count and event not in TOTALS):
        raise ValueError('Invalid count for this event.')


def _linked(info):
    return (stat.S_ISLNK(info.st_mode) or
            getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _directory(folder, batch, *, create):
    if not folder.is_absolute() or '..' in folder.parts:
        raise ValueError('Use an absolute physical project data directory.')
    directory = folder / 'events' / _key(batch)
    for part in [*reversed(directory.parents), directory]:
        try:
            info = part.lstat()
        except FileNotFoundError:
            if not create:
                return None
            part.mkdir(mode=0o700, exist_ok=True)
            info = part.lstat()
        if _linked(info) or not stat.S_ISDIR(info.st_mode):
            raise ValueError('Invalid activity directory.')
    return directory


def record(folder: Path, batch: str, task: str, event: str, *, reason: str = '',
           count: int = 0) -> None:
    """Publish one complete event. No task text, paths, or raw identifiers are stored."""
    _validate(event, reason, count)
    payload = dict(task=_key(task), event=event, reason=reason, count=count)
    directory = _directory(folder, batch, create=True)
    temp = directory / (uuid.uuid4().hex + '.tmp')
    target = temp.with_suffix('.json')
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, 'w', encoding='ascii') as stream:
            json.dump(payload, stream)
        # The exclusive temporary name serializes publishers even on a UUID collision.
        if os.path.lexists(target):
            raise FileExistsError('Event already exists.')
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)


def _read(path):
    info = path.lstat()
    if (_linked(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or info.st_size > 512):
        raise ValueError('Unsafe event file.')
    try:
        row = json.loads(path.read_text(encoding='ascii'))
    except ValueError:
        raise ValueError('Malformed event file.') from None
    if (not isinstance(row, dict) or row.keys() != {'task', 'event', 'reason', 'count'}
            or not isinstance(row['task'], str) or not re.fullmatch('[0-9a-f]{64}', row['task'])):
        raise ValueError('Malformed event record.')
    _validate(row['event'], row['reason'], row['count'])
    return row


def _rows(folder, batch):
    directory = _directory(folder, batch, create=False)
    if directory is None:
        return
    for path in directory.iterdir():
        # Concurrent writers publish by rename. A pending write isn't a recorded event.
        if re.fullmatch(r'[0-9a-f]{32}\.tmp', path.name):
            continue
        if not re.fullmatch(r'[0-9a-f]{32}\.json', path.name):
            raise ValueError('Unexpected file in event directory.')
        yield _read(path)


def planned_engine(folder, batch, task):
    target = _key(task)
    engines = {row['reason'] for row in _rows(folder, batch)
               if row['task'] == target and row['event'] == 'planned_cb' and row['reason']}
    if len(engines) > 1:
        raise ValueError('Conflicting execution plans.')
    return next(iter(engines), None)


def require_plan(folder: Path, batch: str, task: str, revision: int):
    """A preview or a local-only plan must never be counted as a delegation."""
    target = _key(task)
    events = Counter(row['event'] for row in _rows(folder, batch) if row['task'] == target)
    if not events['planned_cb'] or events['planned_codex']:
        raise ValueError('Expected a CodeBuddy plan for this batch and task before run.')
    if (any(events[k] for k in ('failed','accepted','partial','recovered','rejected','fallback'))
            or events['completed'] != revision or events['started'] > revision):
        raise ValueError('Task closed or attempt unresolved. Do not resend.')


def summary(folder: Path, batch: str) -> dict:
    """Count distinct tasks per disposition, all call events and reported checks/tests."""
    result = dict.fromkeys(EVENTS, 0)
    result.update(batch=batch, reasons={}, failures={})
    tasks = set()
    reasons = set()
    for row in _rows(folder, batch):
        event, task = row['event'], row['task']
        if event == 'failed':
            key = row['reason'] or 'unclassified'
            result['failures'][key] = result['failures'].get(key, 0) + 1
        elif row['reason'] and event != 'planned_cb':
            reasons.add((event, task, row['reason']))
        if event in TASKS:
            if (event, task) in tasks:
                continue
            tasks.add((event, task))
        result[event] += row['count'] if event in TOTALS else 1
    result['reasons'] = dict(sorted(Counter(r for _, _, r in reasons).items()))
    return result
