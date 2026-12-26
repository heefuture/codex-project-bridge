"""Install for the current OS user. Does not invoke a model."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import stat
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
LEGACY_DELEGATE = ('SKILL.md', 'agents/openai.yaml', 'references/dispatch.md',
                   'scripts/Invoke-CodeBuddy.ps1', 'scripts/delegate.py')
DEFAULT_CONFIG = 'references/config.default.json'
V3_DELEGATE = (*LEGACY_DELEGATE, 'scripts/workspace.py', 'scripts/ledger.py',
               'scripts/policy.py', 'scripts/engine.py', 'scripts/routing.py', DEFAULT_CONFIG)
V31_DELEGATE = (*V3_DELEGATE, 'scripts/screening.py', 'scripts/runtime.py', 'scripts/recovery.py')
SKILLS = {
    'codebuddy-delegate': (*V31_DELEGATE, 'scripts/baseline.py', 'scripts/handoff.py'),
    'project-bootstrap': ('SKILL.md', 'agents/openai.yaml', 'references/resolution.md',
                          'scripts/sync.py', 'scripts/discover.py'),
}
# Full managed trees, with CRLF normalized to LF. Never accept a mix of releases.
PREVIOUS = {
    'codebuddy-delegate': {
        '404bab543e1c670419cfb45ac812c5d0f24f6601298a8a90f38e01f544508f0f',  # 3.2 preview
        '74021ba54a00260e390100835f3bc2cb6c7358ef3818de66546aa68248147003',  # 3.1
        '28897be7f481925b829b86c0759839830f2b492ac3f0867a5d1f107cf18623bc',  # Windows
        'c84c253a838ea889303e0dffd2835f7af5f1d353b88527afac8a66db616c52f1',  # 64d099f
        'bfc8befafba681c7f6d6460cb920b5350b7938119ed6bbffa4927ea8f7203df9',
        '8f61de0b9b58984c9cebea21f1426c71b964eccfea49a4f3b7f810517942d348',  # 3.0
    },
    'project-bootstrap': {
        'bc491c81b90cf172c5b9d2f7f020eb095f124064ac03d9d74af901c8e9789d98',  # 3.1
        '20c1756059b395b983fab14c4cb3e40f6f547fd46cac3dbf1082251ea1386ff1',
        '738c7cad4bd41e88cb10a8c3bab49efac80f972c35217b9ee1451b0f56fd60f0',  # 3.0
    },
}
OLD_GUIDE = '4f4082e8fef0b44220652f1fa19b52b0dda9980c4634433b4bf6cab5e24acad4'
PREVIOUS_GUIDE = '96848f4cc1afe28b3647c6156062fecd555f329f8144d50bb504092eb9978da8'
SAVER_GUIDE = '0955a3efe53f4e1e77e1cb7985e151fad56adf956309f3e56c607872babe00d0'
V3_GUIDE = '8b3cf219ba08597c84f285422ed826ed0871b12d0fb73030fcfd41c9d6850dac'
CONFIG = 'project-bridge/config.json'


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
        # Match the longest known block first in case one guide prefixes another.
        previous = {3: {OLD_GUIDE}, 5: {PREVIOUS_GUIDE, SAVER_GUIDE, V3_GUIDE,
                    'feab8969571daf59b55b50a75210292091a69034c569ebbee169157231b903f8'}}
        for count in sorted({*previous, len(rule.splitlines())}, reverse=True):
            block = ''.join(lines[start:start + count]).rstrip('\r\n')
            normalized = block.replace('\r\n', '\n')
            if normalized == rule:
                return original
            if hashlib.sha256(normalized.encode()).hexdigest() not in previous.get(count, ()):
                continue
            if not upgrade:
                raise SystemExit('Older instructions detected. Run with --upgrade.')
            offset = len(''.join(lines[:start]))
            updated = text[:offset] + replacement + text[offset + len(block):]
            return updated.encode('utf-8-sig' if original.startswith(b'\xef\xbb\xbf') else 'utf-8')
    raise SystemExit('Custom or duplicate instructions. Merge default-instructions.md manually.')


def config_bytes(raw, config, requested):
    if requested is None:
        return raw
    if requested not in ('trusted', 'strict'):
        raise SystemExit(f'Unsupported authorization policy: {requested}')
    if 'authorization' in config and config['authorization'] == requested:
        return raw
    updated = dict(config)
    updated['authorization'] = requested
    data = (json.dumps(updated, ensure_ascii=False, separators=(',', ':')) + '\n').encode('utf-8')
    if len(data) > 1024 * 1024:
        raise SystemExit('Configuration exceeds 1 MiB')
    return data


def plan(skills, codex, upgrade, authorization=None, mode=None):
    changes = {}
    fresh = not upgrade
    for name, files in SKILLS.items():
        target = skills / name
        package = {f: source(Path(name) / f) for f in files}
        local = {}
        if exists(target, directory=True):
            fresh = False
            present = {f for f in files if exists(target / f)}
            older = (LEGACY_DELEGATE, V3_DELEGATE, V31_DELEGATE) if name == 'codebuddy-delegate' else ()
            if present != set(files) and not any(present == set(tree) for tree in older):
                raise SystemExit(f'Incomplete or mixed existing skill: {target}')
            local = {f: (target / f).read_bytes() for f in present}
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
    else:
        fresh = False

    effective = plan_config(changes, codex / CONFIG, authorization, fresh=fresh, mode=mode)
    return changes, effective


def plan_config(changes, config, authorization, *, fresh, mode=None):
    # Only load the bundled validator after checking all managed paths. Never
    # import code from an existing installation or a project on the search path.
    policy = runpy.run_path(str(ROOT / 'codebuddy-delegate/scripts/policy.py'))
    parse_config = policy['parse_config']
    template = source(Path('codebuddy-delegate') / DEFAULT_CONFIG)
    original = None
    try:
        settings = parse_config(template, require_all=True)
        if exists(config):
            with config.open('rb') as stream:
                original = stream.read(policy['_MAX_CONFIG_BYTES'] + 1)
            settings = parse_config(original, require_all=False)
        elif authorization is None and not fresh:
            # Restoring missing settings must not silently grant new access.
            authorization = 'strict'
        data = config_bytes(original if original is not None else template, settings, authorization)
        if mode is not None and settings.get('mode') != mode:
            updated = parse_config(data, require_all=False)
            updated['mode'] = mode
            data = (json.dumps(updated, ensure_ascii=False, separators=(',', ':')) + '\n').encode()
            parse_config(data, require_all=False)
    except ValueError as exc:
        raise SystemExit(f'Invalid configuration: {exc}') from exc
    if original != data:
        changes[config] = (original, data)
    return authorization or settings.get('authorization', 'strict')


def backup_name(path, skills, codex):
    if path in (codex / 'AGENTS.md', codex / CONFIG):
        return path.relative_to(codex).as_posix()
    return 'skills/' + path.relative_to(skills).as_posix()


def backup(changes, skills, codex):
    base = codex / 'workflow-backups'
    if not exists(base, directory=True):
        base.mkdir(mode=0o700, parents=True)
    folder = Path(tempfile.mkdtemp(dir=base))
    added = []
    config = codex / CONFIG
    for path, (previous, _) in changes.items():
        name = backup_name(path, skills, codex)
        if previous is None:
            added.append(name)
        else:
            dest = folder / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(previous)
    if config not in changes and exists(config):
        dest = folder / backup_name(config, skills, codex)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(config.read_bytes())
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


def install(home, codex, *, upgrade=False, authorization=None, mode=None):
    if sys.version_info < (3, 13):
        raise SystemExit('Python 3.13+ required')
    skills = home / '.agents/skills'
    changes, effective = plan(skills, codex, upgrade, authorization, mode)
    config = codex / CONFIG
    replacing = config in changes and changes[config][0] is not None
    saved = backup(changes, skills, codex) if changes and (upgrade or replacing) else None
    if effective == 'trusted':
        python = 'python' if os.name == 'nt' else 'python3'
        print('IMPORTANT: CodeBuddy may receive relevant source you have permission to share, '
              'write code and run checks using your existing quota. '
              'No extra charges or external actions are authorized.\n'
              f'To revoke global trust: {python} -I install.py --upgrade --authorization strict',
              flush=True)
    apply(changes)
    print(f'Global authorization: {effective}. Project overrides remain in effect.')
    for name in SKILLS:
        print(skills / name)
    print(codex / 'AGENTS.md')
    print(codex / CONFIG)
    return saved


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--upgrade', action='store_true', help='Back up and update recognized versions.')
    parser.add_argument('--mode', choices=('direct','economy','smart','solo'))
    parser.add_argument('--authorization', choices=('trusted', 'strict'),
                        help='Set global CodeBuddy authorization. Fresh installs default to trusted. '
                             'Upgrades preserve existing settings and project overrides.')
    args = parser.parse_args()
    try:
        install(Path.home(), Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex'),
                upgrade=args.upgrade, authorization=args.authorization, mode=args.mode)
    except (OSError, UnicodeError) as exc:
        raise SystemExit(str(exc)) from exc
