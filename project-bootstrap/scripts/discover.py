"""Bounded local project inventory. Treat every path as data, never execute repo code."""
import argparse
from collections import deque
import hashlib
from itertools import islice
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys
import tempfile

TOOLS = {'.agents', '.codex', '.codebuddy', '.claude', '.cursor'}
GUIDES = {'agents.md', 'agents.override.md', 'claude.md', 'codebuddy.md', '.cursorrules'}
DOCS = {'readme', 'contributing', 'changelog', 'progress', 'decisions', 'roadmap',
        'process', 'roles', 'product', 'architecture', 'handoff', 'alignment-log',
        'status', 'development', 'overview', '进度', '决策', '路线图'}
EVIDENCE = {'tasks', 'acceptance', 'requirements', 'design', 'spec', 'plan',
            'test-plan', 'verification', 'evidence', '验收', '任务'}
MANIFESTS = {'package.json', 'pnpm-workspace.yaml', 'tsconfig.json', 'pyproject.toml',
             'package-lock.json', 'yarn.lock', 'pnpm-lock.yaml', 'uv.lock', 'poetry.lock',
             'cargo.lock', 'go.sum', 'bun.lock', 'composer.lock', 'gemfile.lock',
             'requirements.txt', 'setup.py', 'cargo.toml', 'go.mod', 'gemfile', 'pom.xml',
             'build.gradle', 'build.gradle.kts', 'composer.json', 'dockerfile', 'makefile',
             'cmakelists.txt', 'package.swift', 'pubspec.yaml', 'mix.exs', 'project.clj'}
SKIP = {'.git', '.hg', '.svn', 'node_modules', 'vendor', 'target', 'build', 'dist',
        'coverage', '__pycache__', '.venv', 'venv', '.cache', '.scratch', '.next',
        '.nuxt', '.gradle', '.tox', '.idea', '.vscode', '.yarn', '.worktrees',
        '.mypy_cache', '.pytest_cache', '.turbo', 'out', '.pnpm-store'}
PRIVATE = re.compile(r'(?i)^(?:\.env.*|\.ssh|\.aws|\.gnupg|\.npmrc|\.netrc|'
                     r'(?:secrets?|credentials?|tokens?|passwords?|cookies?)(?:[._-].*)?)$')
MAX_ENTRIES, MAX_FILES, MAX_DEPTH = 60000, 2500, 24
MAX_FILE, MAX_BYTES = 2 << 20, 64 << 20


def linked(info):
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def physical(path):
    if (not path.is_absolute() or '..' in path.parts or str(path).startswith('//')
            or os.name == 'nt' and (not re.fullmatch('[a-zA-Z]:', path.drive)
                                    or ':' in str(path)[2:])):
        raise ValueError('Use an absolute local path.')
    for part in [*reversed(path.parents), path]:
        try:
            if linked(part.lstat()):
                raise ValueError('Use physical paths without symlinks or junctions.')
        except FileNotFoundError:
            break
    return path.resolve()


def section_of(parts):
    for i, part in enumerate(parts[:-1]):
        if part in TOOLS:
            return parts[i + 1]
    return None


def excluded(parts):
    if parts[-1] not in SKIP:
        return False
    # A skill or rule group named "build" isn't a generated build directory.
    return not (parts[-1] in {'build', 'dist', 'out', 'target', 'coverage', 'vendor'} and
                section_of(parts) in {'skills', 'rules', 'agents', 'roles', 'commands'})


def valid_path(name):
    return (isinstance(name, str) and 0 < len(name) <= 1024
            and not re.search(r'[\x00-\x1f\x7f:\\*?]', name)
            and all(p not in ('', '.', '..') for p in name.split('/')))


def allowed(name):
    if not valid_path(name):
        return False
    parts = name.lower().split('/')
    return not any(PRIVATE.match(p) or excluded(parts[:i+1]) for i, p in enumerate(parts))


def classify(name):
    path = PurePosixPath(name.lower())
    section = section_of(path.parts)
    if section and any(p in TOOLS for p in path.parts[:-2]):
        if section == 'rules' and path.suffix in {'.md', '.mdc', '.rules'}:
            return 'rule'
        if section in {'agents', 'roles'} and path.suffix in {'.md', '.toml'}:
            return 'roles'
        if ((section == 'skills' and path.name == 'skill.md') or
                (section == 'commands' and path.suffix == '.md')):
            return 'skills'
        return None
    if path.name in GUIDES:
        return 'guide'
    if path.name in {'claude.local.md', 'codebuddy.local.md'}:
        return 'review'
    if section:
        return None
    if path.name in MANIFESTS or path.suffix in {'.csproj', '.sln', '.fsproj'}:
        return 'stack'
    if path.suffix in {'.md', '.rst', '.mdx'}:
        if path.stem in EVIDENCE:
            return 'evidence'
        if path.stem in DOCS or {'adr', 'decisions'} & set(path.parts):
            return 'docs'
    return None


def parse_header(data):
    """Accept simple lists and scalar globs only. Unknown syntax goes to review."""
    lines = data[:16384].decode('utf-8-sig', errors='replace').splitlines()
    if not lines or lines[0].strip() != '---':
        return None, []
    always, values, field = None, [], None
    for line in lines[1:]:
        line = line.strip()
        if line == '---':
            return always, values
        if not line or line.startswith('#'):
            continue
        if line.startswith('- ') and field in ('paths', 'globs'):
            raw = line[2:].strip()
        else:
            field, sep, raw = line.partition(':')
            raw = raw.strip()
            if not sep or field not in ('alwaysApply', 'paths', 'globs', 'description', 'name'):
                raise ValueError
            if field == 'alwaysApply':
                if always is not None or raw.lower() not in ('true', 'false'):
                    raise ValueError
                always = raw.lower() == 'true'
                continue
            if field in ('description', 'name') or not raw:
                continue
        if raw.startswith('[') and raw.endswith(']'):
            raw = raw[1:-1]
        elif raw.startswith(("'", '"')) and raw.endswith(raw[0]) and raw.count(raw[0]) == 2:
            raw = raw[1:-1]
        for item in raw.split(','):
            item = item.strip()
            if item.startswith(("'", '"')) and item.endswith(item[0]):
                item = item[1:-1]
            item = item.removeprefix('./').lstrip('/')
            if (not 0 < len(item) <= 256 or not re.fullmatch(r'[\w./*? -]+', item)
                    or '..' in item.split('/') or len(values) >= 128
                    or item.count('**') > 2 or item.count('*') > 12):
                raise ValueError
            values.append(item)
    raise ValueError


def applicable(name, data, targets):
    path = PurePosixPath(name)
    scope = path.parent
    for i, part in enumerate(path.parts[:-1]):
        if part.lower() in TOOLS:
            scope = PurePosixPath(*path.parts[:i])
            break
    local = [t.relative_to(scope) for t in targets if t.is_relative_to(scope)]
    uncertain_scope = False
    if scope.parts:
        folded_scope = PurePosixPath(str(scope).casefold())
        for target in targets:
            folded = PurePosixPath(str(target).casefold())
            if not target.is_relative_to(scope) and (folded.is_relative_to(folded_scope)
                                                     or folded_scope.is_relative_to(folded)):
                uncertain_scope = True
                break
        if not local:
            return 'review' if uncertain_scope or not targets else None
    if classify(name) == 'guide':
        return 'read'
    if data is None or path.suffix.lower() == '.rules':
        return 'review'
    try:
        always, globs = parse_header(data)
    except ValueError:
        return 'review'
    if always or (always is None and not globs and path.suffix.lower() == '.md'):
        return 'read'
    if not globs or not local:
        return 'review'
    for item in globs:
        pattern = item if '/' in item else '**/' + item
        if any(t.full_match(pattern, case_sensitive=False) for t in local):
            return 'read'
        if scope.parts and any((scope / t).full_match(pattern, case_sensitive=False) for t in local):
            uncertain_scope = True
    if uncertain_scope or any(not t.suffix for t in local):
        return 'review'
    return None


def inventory(root, targets, cache):
    result = {k: [] for k in ('read', 'review', 'skills', 'roles', 'docs', 'evidence', 'stack')}
    result.update(targets=[str(t) for t in targets], git=dict(marker=None, status='unchecked'),
                  changes=None)
    warnings, hashes = set(), {}
    queue = deque([root])
    remaining, budget, count = MAX_ENTRIES, MAX_BYTES, 0
    while queue:
        directory = queue.popleft()
        try:
            with os.scandir(directory) as entries:
                batch = list(islice(entries, remaining + 1))
        except OSError:
            warnings.add('Unreadable directory. Check the target hierarchy manually.')
            continue
        if len(batch) > remaining:
            warnings.add('Entry limit reached. Check missing scopes manually.')
            batch.pop()
            queue.clear()
        remaining -= len(batch)
        for entry in sorted(batch, key=lambda e: e.name.lower()):
            path = Path(entry.path)
            relative = path.relative_to(root)
            name = relative.as_posix()
            try:
                if directory == root and entry.name.lower() == '.git':
                    info = entry.stat(follow_symlinks=False)
                    if not linked(info):
                        result['git']['marker'] = 'directory' if stat.S_ISDIR(info.st_mode) else 'file'
                    continue
                if excluded(name.lower().split('/')):
                    continue
                private = PRIVATE.match(entry.name)
                if private and classify(name) != 'rule':
                    continue
                if not valid_path(name):
                    warnings.add('Unsupported paths omitted. Check target scope manually.')
                    continue
                if entry.is_symlink() or (os.name == 'nt' and entry.is_junction()):
                    warnings.add('Links or junctions skipped. Check scope manually.')
                    continue
                if entry.is_dir(follow_symlinks=False):
                    if private:
                        continue
                    if len(relative.parts) >= MAX_DEPTH:
                        warnings.add('Depth limit reached. Check deeper scopes manually.')
                    elif remaining:
                        queue.append(path)
                    else:
                        warnings.add('Entry limit reached. Check missing scopes manually.')
                    continue
                category = classify(name)
                if not category:
                    continue
                count += 1
                if count > MAX_FILES:
                    warnings.add('Index limit reached. Check omitted files manually.')
                    queue.clear()
                    break
                # Windows DirEntry.stat() omits the hard link count.
                info = path.lstat()
                if linked(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    warnings.add('Linked or special files omitted. Check scope manually.')
                    continue
                if private:
                    result['review'].append(name)
                    warnings.add('Potentially private rules listed for review only. Do not expose secrets.')
                    continue
                data = None
                if category == 'rule' or cache:
                    if info.st_size <= min(MAX_FILE, budget):
                        with path.open('rb') as file:
                            data = file.read(min(MAX_FILE, budget) + 1)
                        budget = max(0, budget - len(data))
                        if len(data) != info.st_size:
                            data = None
                    if data is None:
                        warnings.add('Oversized or unstable files. Verify manually.')
                    elif cache:
                        hashes[name] = hashlib.sha256(data).hexdigest()
                if category in ('rule', 'guide'):
                    category = applicable(name, data, targets)
                if category:
                    result[category].append(name)
            except OSError:
                warnings.add('Unreadable entries. Check applicable files manually.')
    if cache:
        if warnings:
            warnings.add('Incomplete scan. Cache unchanged.')
        else:
            try:
                result['changes'] = update_cache(cache, root, hashes, warnings)
            except OSError:
                warnings.add('Cache unavailable. Using the current scan only.')
    result['warnings'] = sorted(warnings)
    return result


def update_cache(cache, root, hashes, warnings):
    # Names and digests only. Recompute all matches, even when hashes haven't changed.
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name != 'nt' and (cache.stat().st_uid != os.getuid() or cache.stat().st_mode & 0o077):
        raise ValueError('Use a private cache directory with mode 0700.')
    key = hashlib.sha256(os.fsencode(root)).hexdigest()
    path = cache / f'index-{key}.json'
    previous = None
    try:
        info = path.lstat()
        if linked(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError('Use a private cache without links or special files.')
        try:
            if info.st_size > 8 << 20:
                raise ValueError
            saved = json.loads(path.read_bytes())
            files = saved['files']
            if (saved['version'] != 1 or saved['project'] != key or not isinstance(files, dict)
                    or len(files) > MAX_FILES or not all(
                        allowed(n) and classify(n) and isinstance(h, str)
                        and re.fullmatch('[0-9a-f]{64}', h) for n, h in files.items())):
                raise ValueError
            previous = files
        except (ValueError, KeyError, TypeError, RecursionError):
            warnings.add('Invalid cache. Baseline rebuilt.')
    except FileNotFoundError:
        pass
    with tempfile.NamedTemporaryFile(dir=cache, delete_on_close=False) as tmp:
        tmp.write(json.dumps(dict(version=1, project=key, files=hashes),
                             ensure_ascii=False).encode('utf-8'))
        tmp.close()
        os.replace(tmp.name, path)
    old = previous or {}
    return dict(baseline=previous is None, added=sorted(hashes.keys() - old.keys()),
                modified=sorted(n for n in hashes.keys() & old.keys() if old[n] != hashes[n]),
                deleted=sorted(old.keys() - hashes.keys()))


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--project', required=True, type=Path)
    parser.add_argument('--target', action='append', default=[], help='Project-relative file')
    parser.add_argument('--cache', type=Path, help='Private absolute directory outside the project')
    args = parser.parse_args()
    root = physical(args.project)
    if not root.is_dir() or root == root.parent:
        raise ValueError('Provide an existing project directory, not a filesystem root.')
    cache = physical(args.cache) if args.cache else None
    if cache and (cache.is_relative_to(root) or
                  any(p.exists() and p.samefile(root) for p in [cache, *cache.parents])):
        raise ValueError('Cache must be outside the project.')
    targets = []
    for value in args.target:
        name = value.replace('\\', '/').removeprefix('./')
        if not allowed(name):
            raise ValueError('Supply project-relative targets outside private and excluded paths.')
        targets.append(PurePosixPath(name))
    print(json.dumps(inventory(root, targets, cache), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError) as error:
        detail = type(error).__name__ if isinstance(error, OSError) else str(error)
        print(json.dumps(dict(error=detail)), file=sys.stderr)
        sys.exit(2)
