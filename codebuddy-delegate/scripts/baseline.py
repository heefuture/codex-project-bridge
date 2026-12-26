"""Read-only Git checks for direct coding. Never restore a user's changes."""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import subprocess
import stat


def _git(root, *args, ok=(0,)):
    env = {k:v for k,v in os.environ.items() if not k.upper().startswith('GIT_')}
    env.update(GIT_OPTIONAL_LOCKS='0', GIT_TERMINAL_PROMPT='0')
    p = subprocess.run(['git','-c','core.fsmonitor=false','-c','core.hooksPath='+os.devnull,
                        *args], cwd=root, env=env, timeout=40,
                       stdin=subprocess.DEVNULL, capture_output=True)
    if p.returncode not in ok:
        raise ValueError('Direct mode needs a trusted Git root and existing HEAD. Check status locally.')
    return p.stdout


def _fingerprint(root, name):
    file = root
    for part in Path(name).parts:
        if part == '..' or Path(part).anchor:
            raise ValueError('Unsafe Git path.')
        file = file / part
        try:
            st = file.lstat()
        except FileNotFoundError:
            return None
        if stat.S_ISLNK(st.st_mode) or getattr(st,'st_file_attributes',0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError('Linked dirty paths are unsupported.')
    if not stat.S_ISREG(st.st_mode):
        raise ValueError('Unexpected dirty file type.')
    with file.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def _capture(root, writable, initial):
    if _git(root,'rev-parse','--show-prefix').strip():
        raise ValueError('Specify the Git root.')
    status = _git(root,'status','--porcelain=v1','-z','--no-renames','--untracked-files=all')
    other = {}
    for line in status.split(b'\0'):
        if not line:
            continue
        name = os.fsdecode(line[3:])
        if name in writable:
            if initial:
                raise ValueError('Target has uncommitted changes. Preserve edits and use candidate.')
            continue
        other[name] = [line[:2].decode('ascii'), _fingerprint(root, name)]
    index = _git(root,'diff','--cached','--no-ext-diff','--no-textconv','--raw','--no-abbrev','-z')
    return dict(head=_git(root,'rev-parse','--verify','HEAD').decode('ascii').strip(),
                branch=_git(root,'symbolic-ref','-q','HEAD',ok=(0,1)).decode().strip(),
                index=hashlib.sha256(index).hexdigest(), other=other)


def begin(root, writable):
    if _git(root,'check-ignore','--',*writable,ok=(0,1)):
        raise ValueError('Ignored target is outside direct scope.')
    for path in writable:
        entry = _git(root,'--literal-pathspecs','ls-files','-v','-z','--',path)
        if (entry or (root / path).exists()) and entry != b'H ' + path.encode('utf-8') + b'\0':
            raise ValueError('Use an exact tracked path with normal Git status flags.')
    return _capture(root, writable, True)


def capture(root, writable):
    return _capture(root, writable, False)


@contextmanager
def exclusive(folder):
    lock = folder / 'direct.lock'
    try:
        handle = lock.open('xb')
    except FileExistsError:
        raise ValueError('Direct run locked. Inspect active jobs and project edits first.') from None
    try:
        with handle:
            handle.write(str(os.getpid()).encode())
            handle.flush()
            yield
    finally:
        lock.unlink()
