"""Create detached worktrees from reviewed text only. Never run Git after editing."""
import ntpath
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unicodedata

LIMIT = 240 * 1024


def _check(condition, detail):
    if not condition:
        raise ValueError(detail)


def _physical(path):
    try:
        info = path.lstat()
    except FileNotFoundError as error:
        raise ValueError('Missing workspace path.') from error
    _check(not stat.S_ISLNK(info.st_mode) and
           not getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
           'Linked workspace path.')
    return info


def _directory(path):
    _check(path.is_absolute() and '..' not in path.parts, 'Use an absolute workspace path.')
    for folder in [*reversed(path.parents), path]:
        _check(stat.S_ISDIR(_physical(folder).st_mode), 'Workspace directory missing.')


def _read(path, budget):
    info = _physical(path)
    _check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= budget,
           'Expected small, unlinked regular file.')
    with path.open('rb') as source:
        data = source.read(budget + 1)
    _check(len(data) <= budget and b'\0' not in data, 'Binary or oversized workspace.')
    return data


def _validate(files):
    _check(len(files) <= 40, 'Too many files.')
    seen = set()
    budget = LIMIT
    for name, text in files.items():
        key = unicodedata.normalize('NFC', name).casefold()
        _check(key not in seen and all(part not in ('', '.', '..', '.git')
               and not ntpath.isreserved(part) and not any(c in part for c in '\\:~')
               for part in key.split('/')), 'Invalid workspace path.')
        seen.add(key)
        if text is not None:
            budget -= len(text.encode())
            _check(budget >= 0 and '\0' not in text, 'Binary or oversized snapshot.')


def create(run: Path, files: dict[str, str | None]) -> Path:
    _validate(files)
    _directory(run)
    folder = Path(tempfile.mkdtemp(dir=run, prefix='ws-'))
    repo, work = folder / 'repo', folder / 'work'
    repo.mkdir()
    bins = os.pathsep.join(p for p in os.get_exec_path() if Path(p).is_absolute())
    git = shutil.which('git.exe' if os.name == 'nt' else 'git', path=bins)
    _check(git and Path(git).is_absolute(), 'Git is required for worktrees.')
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith('GIT_')}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_ATTR_NOSYSTEM='1',
               GIT_TERMINAL_PROMPT='0', PATH=bins)

    def invoke(*args):
        # Windows may assign temporary directories to the Administrators group.
        cmd = [git, '-c', 'safe.directory=' + repo.as_posix(),
               '-c', 'safe.directory=' + work.as_posix(),
               '-c', 'user.name=Bridge', '-c', 'user.email=bridge@example.invalid',
               '-c', 'core.hooksPath=' + os.devnull, '-c', 'commit.gpgSign=false',
               '-c', 'core.longpaths=true', '-c', 'core.autocrlf=false',
               '-c', 'core.attributesFile=' + os.devnull, '-c', 'gc.auto=0', *args]
        result = subprocess.run(cmd, cwd=repo, env=env, capture_output=True,
                                stdin=subprocess.DEVNULL, timeout=30)
        _check(not result.returncode, 'Local Git failed during ' + args[0])

    invoke('init', '--template=')
    # Repository-local info/attributes overrides transformations from selected .gitattributes.
    info = repo / '.git/info'
    info.mkdir(exist_ok=True)
    (info / 'attributes').write_bytes(b'* -text -ident -filter !working-tree-encoding !eol !crlf\n')
    for name, text in files.items():
        if text is not None:
            dest = repo / name
            # A filesystem alias of .git must never allow writes to repository metadata.
            if dest.parent != repo:
                top = repo / Path(name).parts[0]
                _check(not top.exists() or not top.samefile(repo / '.git'), 'Reserved directory.')
                dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open('xb') as out:
                out.write(text.encode())
    invoke('add', '-f', '--all', '--', '.')
    invoke('commit', '--allow-empty', '--no-gpg-sign', '-m', 'Selected snapshot')
    invoke('worktree', 'add', '--detach', str(work), 'HEAD')
    collect(work, files, [])
    return work


def collect(work: Path, files: dict, writable: list[str]) -> dict:
    _validate(files)
    _directory(work)
    meta = work.parent / 'repo/.git/worktrees/work'
    _directory(meta)
    _check(work.name == 'work' and
           _read(work / '.git', 4096) == f'gitdir: {meta.as_posix()}\n'.encode() and
           _read(meta / 'gitdir', 4096) == f'{work.as_posix()}/.git\n'.encode() and
           _read(meta / 'commondir', 32) == b'../..\n', 'Worktree linkage changed.')
    # macOS may spell the same filename in decomposed Unicode on disk.
    def disk_key(name):
        return unicodedata.normalize('NFC', name) if sys.platform == 'darwin' else name

    names = {disk_key(name): name for name in files}
    dirs = {p.as_posix() for name in names for p in Path(name).parents}
    current = dict.fromkeys(files)
    budget = LIMIT
    stack = [work]
    while stack:
        for entry in stack.pop().iterdir():
            name = disk_key(entry.relative_to(work).as_posix())
            if name == '.git':
                continue
            if stat.S_ISDIR(_physical(entry).st_mode):
                _check(name in dirs, 'Unexpected workspace directory.')
                stack.append(entry)
                continue
            name = names.get(name)
            _check(name in files and current[name] is None, 'Unexpected workspace file.')
            data = _read(entry, budget)
            budget -= len(data)
            current[name] = data.decode('utf-8')
    for name, text in files.items():
        _check(text is None or current[name] is not None, 'Workspace file deleted.')
        _check(name in writable or current[name] == text, 'Read-only file changed.')
    return current
