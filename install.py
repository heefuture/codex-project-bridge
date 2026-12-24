"""Install for the current OS user. Does not invoke a model."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
SKILLS = {
    'codebuddy-delegate': ('SKILL.md', 'agents/openai.yaml', 'references/dispatch.md',
                           'scripts/Invoke-CodeBuddy.ps1', 'scripts/delegate.py'),
    'project-bootstrap': ('SKILL.md', 'agents/openai.yaml', 'references/resolution.md',
                          'scripts/sync.py', 'scripts/discover.py'),
}
# Full managed trees, with CRLF normalized to LF. Never accept a mix of releases.
PREVIOUS = {
    'codebuddy-delegate': {
        '28897be7f481925b829b86c0759839830f2b492ac3f0867a5d1f107cf18623bc',  # Windows
        'c84c253a838ea889303e0dffd2835f7af5f1d353b88527afac8a66db616c52f1',  # 64d099f
    },
}
OLD_GUIDE = '4f4082e8fef0b44220652f1fa19b52b0dda9980c4634433b4bf6cab5e24acad4'


def fingerprint(files):
    digest = hashlib.sha256()
    for name, data in sorted(files.items()):
        digest.update(name.encode() + b'\0' + data.replace(b'\r\n', b'\n') + b'\0')
    return digest.hexdigest()


def exists(path, *, directory=False):
    """Check every component before accessing managed files, including dangling links."""
    if not path.is_absolute() or '..' in path.parts:
        raise SystemExit(f'Use an absolute local path: {path}')
    for part in [*reversed(path.parents), path]:
        try:
            info = part.lstat()
        except FileNotFoundError:
            return False
        if (stat.S_ISLNK(info.st_mode) or
                getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise SystemExit(f'Linked path: {part}')
        if directory or part != path:
            if not stat.S_ISDIR(info.st_mode):
                raise SystemExit(f'Expected directory: {part}')
        elif not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise SystemExit(f'Expected unlinked regular file: {part}')
    return True


def source(name):
    path = ROOT / name
    if not exists(path):
        raise SystemExit(f'Missing package file: {path}')
    return path.read_bytes()


def instructions(original, upgrade):
    rule = source('default-instructions.md').decode('utf-8-sig').strip().replace('\r\n', '\n')
    heading = rule.splitlines()[0]
    text = original.decode('utf-8-sig')
    newline = '\r\n' if '\r\n' in text else '\n'
    replacement = rule.replace('\n', newline)
    if heading not in text and not any('$' + name in text for name in SKILLS):
        return original + ((newline * 2 if text else '') + replacement + newline).encode()
    lines = text.splitlines(keepends=True)
    starts = [i for i, line in enumerate(lines) if line.rstrip('\r\n') == heading]
    if len(starts) == 1:
        start = starts[0]
        current = ''.join(lines[start:start + len(rule.splitlines())]).rstrip('\r\n')
        if current.replace('\r\n', '\n') == rule:
            return original
        old = ''.join(lines[start:start + 3]).rstrip('\r\n')
        if hashlib.sha256(old.replace('\r\n', '\n').encode()).hexdigest() == OLD_GUIDE:
            if not upgrade:
                raise SystemExit('Older instructions detected. Run with --upgrade.')
            offset = len(''.join(lines[:start]))
            updated = text[:offset] + replacement + text[offset + len(old):]
            return updated.encode('utf-8-sig' if original.startswith(b'\xef\xbb\xbf') else 'utf-8')
    raise SystemExit('Custom or duplicate instructions. Merge default-instructions.md manually.')


def plan(skills, codex, upgrade):
    changes = {}
    for name, files in SKILLS.items():
        target = skills / name
        package = {f: source(Path(name) / f) for f in files}
        local = {}
        if exists(target, directory=True):
            for f in files:
                if not exists(target / f):
                    raise SystemExit(f'Incomplete existing skill: {target / f}')
                local[f] = (target / f).read_bytes()
            version = fingerprint(local)
            if version == fingerprint(package):
                continue
            if version not in PREVIOUS.get(name, ()):
                raise SystemExit(f'Custom or unknown skill version. Review manually: {target}')
            if not upgrade:
                raise SystemExit(f'Older skill detected. Run with --upgrade: {target}')
        for f, data in package.items():
            if data != local.get(f):
                changes[target / f] = (local.get(f), data)

    guide = codex / 'AGENTS.md'
    previous = guide.read_bytes() if exists(guide) else None
    updated = instructions(previous or b'', upgrade)
    if previous != updated:
        changes[guide] = (previous, updated)
    return changes


def backup(changes, skills, codex):
    base = codex / 'workflow-backups'
    if not exists(base, directory=True):
        base.mkdir(mode=0o700, parents=True)
    folder = Path(tempfile.mkdtemp(dir=base))
    added = []
    for path, (previous, _) in changes.items():
        name = 'AGENTS.md' if path == codex / 'AGENTS.md' else 'skills/' + path.relative_to(skills).as_posix()
        if previous is None:
            added.append(name)
        else:
            dest = folder / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(previous)
    (folder / 'added.json').write_text(json.dumps(added, indent=2), encoding='utf-8')
    print(f'Backup: {folder}', flush=True)
    return folder


def replace(path, expected, data):
    current = path.read_bytes() if exists(path) else None
    if current != expected:
        raise SystemExit(f'File changed during installation: {path}')
    if data is None:
        path.unlink()
        return
    out = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    temp = Path(out.name)
    try:
        with out:
            out.write(data)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def apply(changes):
    written = []
    created = []
    try:
        for path, (before, after) in changes.items():
            if not exists(path.parent, directory=True):
                for parent in reversed(path.parents):
                    if not parent.exists():
                        parent.mkdir(mode=0o700)
                        created.append(parent)
            replace(path, before, after)
            written.append(path)
    except BaseException as error:
        failures = []
        for path in reversed(written):
            before, after = changes[path]
            try:
                replace(path, after, before)
            except (OSError, SystemExit) as issue:
                failures.append(str(issue))
        for parent in reversed(created):
            try:
                parent.rmdir()
            except OSError as issue:
                failures.append(str(issue))
        if failures:
            raise SystemExit(f'{error}. Rollback incomplete: {failures}') from error
        raise


def install(home, codex, *, upgrade=False):
    if sys.version_info < (3, 13):
        raise SystemExit('Python 3.13+ required')
    skills = home / '.agents/skills'
    changes = plan(skills, codex, upgrade)
    saved = backup(changes, skills, codex) if upgrade and changes else None
    apply(changes)
    for name in SKILLS:
        print(skills / name)
    print(codex / 'AGENTS.md')
    return saved


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--upgrade', action='store_true', help='Back up and update recognized versions.')
    args = parser.parse_args()
    try:
        install(Path.home(), Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex'),
                upgrade=args.upgrade)
    except (OSError, UnicodeError) as exc:
        raise SystemExit(str(exc)) from exc
