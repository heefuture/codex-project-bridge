import json
import hashlib
import os
import re
import stat
import sys
import warnings
import subprocess
import tempfile
import uuid
from pathlib import Path

MAX_FILE_BYTES = 240 * 1024
MAX_MESSAGE_BYTES = 2 * 1024 * 1024
MAX_CONTROL_BYTES = 8 * 1024 * 1024
MAX_FILES = 40
MAX_NAME_CHARS = 512
MAX_QUERY_CHARS = 1024
MAX_SEARCH_MATCHES = 50
MAX_SEARCH_LINE_CHARS = 240
MAX_SEARCH_RESPONSE_CHARS = 64 * 1024
MAX_VERIFY_ERRORS = 50

_NUL = chr(0)
_CR = chr(13)
_LF = chr(10)
_CRLF = _CR + _LF
_LF_BYTES = bytes((10,))
_CRLF_BYTES = bytes((13, 10))
_BAD_NAME_CODES = frozenset((34, 42, 47, 58, 60, 62, 63, 92, 124))
_WINDOWS_RESERVED = frozenset(
    ['CON', 'PRN', 'AUX', 'NUL']
    + [f'COM{i}' for i in range(1, 10)]
    + [f'LPT{i}' for i in range(1, 10)]
)
_LF_NOT_AFTER_CR = re.compile(r'(?<!\r)\n')


class ToolError(Exception):
    pass


def container_runtime():
    """Resolve a local Docker client before the CLI starts with its reduced PATH."""
    if os.name == 'nt':
        base = Path(os.environ.get('ProgramFiles', r'C:\Program Files'))
        locations = [base / 'Docker/Docker/resources/bin/docker.exe']
        host = 'npipe:////./pipe/docker_engine'
    else:
        locations = [Path(p) for p in ('/Applications/Docker.app/Contents/Resources/bin/docker',
                     '/opt/homebrew/bin/docker', '/usr/local/bin/docker', '/usr/bin/docker')]
        desktop = Path.home() / '.docker/run/docker.sock'
        host = 'unix://' + (str(desktop) if desktop.exists() else '/var/run/docker.sock')
    for binary in locations:
        if binary.is_absolute() and binary.is_file() and os.access(binary, os.X_OK):
            return dict(binary=str(binary.resolve()), host=host, name='project-bridge-' + uuid.uuid4().hex)
    raise ValueError('Local Docker client unavailable. No request sent.')


def _docker(runtime):
    env = {k:v for k,v in os.environ.items() if k.upper() in
           {'HOME','PATH','USERPROFILE','SYSTEMROOT','TEMP','TMP','APPDATA','LOCALAPPDATA'}}
    return [runtime['binary'], '--host', runtime['host']], dict(
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)


def cleanup_suite(runtime):
    """The parent can still identify the container if the MCP process was killed."""
    cli, io = _docker(runtime)
    name = runtime['name']
    io['stdout'] = subprocess.PIPE
    query = cli + ['ps','-aq','--no-trunc','--filter','label=bridge.run=' + name,
                   '--filter','name=^/' + name + '$']
    for attempt in range(2):
        result = subprocess.run(query, timeout=10, **io)
        ids = result.stdout.split()
        if result.returncode or len(ids) > 1:
            break
        if not ids:
            return
        if attempt or not re.fullmatch(b'[0-9a-f]{64}', ids[0]):
            break
        subprocess.run(cli + ['rm','-f',ids[0].decode('ascii')], timeout=10, **io)
    raise ValueError('Check local container cleanup: ' + name)


def run_suite(suite, files, runtime):
    """Only fixed test entry points inside an opt-in, local, disconnected container."""
    image = suite['image']
    if not re.fullmatch('sha256:[0-9a-f]{64}', image):
        raise ToolError('Invalid image ID.')
    command = {
        'python': ['python', '-B', '-m', 'unittest', 'discover', '-s', 'tests'],
        'node': ['node', '--test'],
    }[suite['runner']]
    name = runtime['name']
    with tempfile.TemporaryDirectory(dir=runtime['scratch']) as directory:
        src = Path(directory).resolve() / 'src'
        src.mkdir()
        src.chmod(0o755)
        if ',' in str(src):
            raise ToolError('Unsupported temporary directory.')
        for rel, data in files.items():
            if data is not None:
                dest = src / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
                dest.chmod(0o644)
                for parent in dest.parents:
                    if parent == src:
                        break
                    parent.chmod(0o755)
        cli, io = _docker(runtime)
        args = cli + ['run','--rm','--name',name,'--label','bridge.run=' + name,
                      '--pull=never','--network=none','--read-only',
                      '--user=65534:65534','--cap-drop=ALL','--security-opt=no-new-privileges',
                      '--pids-limit=64','--memory=512m','--cpus=1','--tmpfs=/tmp:size=64m',
                      '--mount',f'type=bind,src={src},dst=/src,readonly','-w','/src',
                      '--entrypoint',command[0],image,*command[1:]]
        try:
            return subprocess.run(args, timeout=60, **io).returncode == 0
        except subprocess.TimeoutExpired:
            cleanup_suite(runtime)
            return False
        except OSError:
            return False


def _reject_constant(value):
    raise ValueError('invalid constant')


def _is_link_like(path, st):
    if stat.S_ISLNK(st.st_mode):
        return True
    junction = getattr(path, 'is_junction', None)
    if junction is not None:
        try:
            if junction():
                return True
        except OSError:
            return True
    reparse = getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0)
    attrs = getattr(st, 'st_file_attributes', 0)
    if reparse and (attrs & reparse):
        return True
    return False


def _is_within(child, root):
    try:
        child_real = os.path.normcase(os.path.realpath(os.fspath(child)))
        root_real = os.path.normcase(os.path.realpath(os.fspath(root)))
    except (OSError, ValueError):
        return True
    try:
        common = os.path.commonpath([child_real, root_real])
    except ValueError:
        return False
    return common == root_real


def _validate_name(name):
    if not isinstance(name, str) or not name or len(name) > MAX_NAME_CHARS:
        return False
    if name.startswith('/') or name.endswith('/'):
        return False
    parts = name.split('/')
    for part in parts:
        if not part or part in ('.', '..'):
            return False
        if len(part) > 255:
            return False
        if part[-1] in ' .':
            return False
        if part.lower() == '.git':
            return False
        base = part.split('.', 1)[0].rstrip(' ').upper()
        if base in _WINDOWS_RESERVED:
            return False
        for ch in part:
            code = ord(ch)
            if code < 32 or code == 127 or code in _BAD_NAME_CODES:
                return False
    return True


def _add_error(errors, rel, line, message):
    msg = ' '.join(str(message).split())
    if not msg:
        msg = 'validation failed'
    if len(msg) > 200:
        msg = msg[:197] + '...'
    try:
        line_no = int(line)
    except (TypeError, ValueError):
        line_no = 1
    if line_no <= 0:
        line_no = 1
    errors.append({'file': rel, 'filename': rel, 'line': line_no, 'message': msg})


def _require_exact_keys(arguments, keys):
    if not isinstance(arguments, dict) or set(arguments.keys()) != keys:
        raise ToolError('Invalid tool arguments.')


def _rpc_result(req_id, result):
    return {'jsonrpc': '2.0', 'id': req_id, 'result': result}


def _rpc_error(req_id, code, message):
    return {'jsonrpc': '2.0', 'id': req_id, 'error': {'code': code, 'message': message}}


def _tool_error(text):
    return {'content': [{'type': 'text', 'text': text}], 'isError': True}


def _send(stream, message):
    data = json.dumps(message, ensure_ascii=True, separators=(',', ':')).encode('ascii')
    stream.write(data + _LF_BYTES)
    stream.flush()


def _drain_line(stream):
    while True:
        chunk = stream.readline(65536)
        if not chunk or chunk.endswith(_LF_BYTES):
            break


class Engine:
    def __init__(self, work_root, allowed, writable, checks, proof):
        self.work_root = work_root
        self.allowed_order = tuple(allowed)
        self.allowed = frozenset(allowed)
        self.writable = frozenset(writable)
        self.checks = checks
        self.proof = proof
        self.expected = None
        self.pending_docs = set()
        self.test_files = []

    @classmethod
    def from_control_file(cls, control_path):
        try:
            raw = control_path.read_bytes()
        except OSError:
            raise ValueError('control unreadable')
        if len(raw) > MAX_CONTROL_BYTES:
            raise ValueError('control too large')
        try:
            obj = json.loads(raw.decode('utf-8'), parse_constant=_reject_constant)
        except (UnicodeDecodeError, ValueError, RecursionError):
            raise ValueError('invalid control')
        if not isinstance(obj, dict):
            raise ValueError('invalid control')
        work_raw = obj.get('work')
        proof_raw = obj.get('proof')
        files_raw = obj.get('files')
        write_raw = obj.get('write')
        checks = obj.get('checks')
        if not isinstance(work_raw, str) or not Path(work_raw).is_absolute():
            raise ValueError('invalid control')
        try:
            work_root = Path(work_raw).resolve(strict=True)
        except (OSError, RuntimeError, ValueError):
            raise ValueError('invalid control')
        if not work_root.is_dir():
            raise ValueError('invalid control')
        if not isinstance(proof_raw, str) or not Path(proof_raw).is_absolute():
            raise ValueError('invalid control')
        try:
            proof_real = Path(os.path.realpath(os.fspath(Path(proof_raw))))
        except (OSError, ValueError):
            raise ValueError('invalid control')
        if _is_within(proof_raw, work_root) or _is_within(proof_real, work_root):
            raise ValueError('invalid control')
        if not isinstance(files_raw, list) or len(files_raw) > MAX_FILES:
            raise ValueError('invalid control')
        allowed = []
        seen = set()
        for item in files_raw:
            if not _validate_name(item):
                raise ValueError('invalid control')
            if item not in seen:
                seen.add(item)
                allowed.append(item)
        if not isinstance(write_raw, list) or len(write_raw) > MAX_FILES:
            raise ValueError('invalid control')
        writable = []
        wseen = set()
        for item in write_raw:
            if not _validate_name(item) or item not in seen:
                raise ValueError('invalid control')
            if item not in wseen:
                wseen.add(item)
                writable.append(item)
        if not isinstance(checks, bool):
            raise ValueError('invalid control')
        engine = cls(work_root, allowed, writable, checks, proof_real)
        engine.assertions = obj.get('assertions', [])
        engine.suite = obj.get('suite')
        engine.runtime = obj.get('runtime')
        engine.expected = obj.get('expected')
        engine.pending_docs = set(obj.get('docs', []))
        engine.test_files = obj.get('testFiles', [])
        return engine

    def _target_path(self, rel):
        return self.work_root.joinpath(*rel.split('/'))

    def _ensure_parents(self, rel, create):
        current = self.work_root
        parts = rel.split('/')
        for part in parts[:-1]:
            current = current / part
            try:
                st = os.lstat(current)
            except FileNotFoundError:
                if not create:
                    return False
                try:
                    os.mkdir(current)
                except FileExistsError:
                    pass
                except OSError:
                    raise ToolError('Path is not accessible.')
                try:
                    st = os.lstat(current)
                except OSError:
                    raise ToolError('Path is not accessible.')
            except OSError:
                raise ToolError('Path is not accessible.')
            if _is_link_like(current, st):
                raise ToolError('Links are not allowed.')
            if not stat.S_ISDIR(st.st_mode):
                raise ToolError('Path is not a directory.')
        return True

    def _stat_regular(self, path):
        try:
            st = os.lstat(path)
        except FileNotFoundError:
            return None
        except OSError:
            raise ToolError('Path is not accessible.')
        if _is_link_like(path, st):
            raise ToolError('Links are not allowed.')
        if not stat.S_ISREG(st.st_mode):
            raise ToolError('Not a regular file.')
        if st.st_nlink != 1:
            raise ToolError('Hard-linked files are not allowed.')
        return st

    def _read_allowed_file(self, rel):
        data = self._read_bytes(rel)
        if self.expected is not None:
            actual = hashlib.sha256(data).hexdigest() if data is not None else None
            if actual != self.expected[rel]:
                raise ToolError('File changed outside this session. Stop and report.')
        return data

    def _read_bytes(self, rel):
        if rel not in self.allowed:
            raise ToolError('Path is not allowed.')
        path = self._target_path(rel)
        if not self._ensure_parents(rel, create=False):
            return None
        st = self._stat_regular(path)
        if st is None:
            return None
        if st.st_size > MAX_FILE_BYTES:
            raise ToolError('File exceeds size limit.')
        flags = os.O_RDONLY
        if hasattr(os, 'O_BINARY'):
            flags |= os.O_BINARY
        if hasattr(os, 'O_NOFOLLOW'):
            flags |= os.O_NOFOLLOW
        try:
            fd = os.open(path, flags)
        except FileNotFoundError:
            return None
        except OSError:
            raise ToolError('File is not accessible.')
        try:
            st2 = os.fstat(fd)
            if not stat.S_ISREG(st2.st_mode) or st2.st_nlink != 1:
                raise ToolError('File is not safe to read.')
            if (st2.st_dev, st2.st_ino) != (st.st_dev, st.st_ino):
                raise ToolError('File changed while reading.')
            if st2.st_size > MAX_FILE_BYTES:
                raise ToolError('File exceeds size limit.')
            chunks = []
            total = 0
            while True:
                chunk = os.read(fd, 65536)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_FILE_BYTES:
                    raise ToolError('File exceeds size limit.')
                chunks.append(chunk)
            return b''.join(chunks)
        except OSError:
            raise ToolError('File is not accessible.')
        finally:
            os.close(fd)

    def _write_bytes(self, path, data):
        flags = os.O_WRONLY | os.O_CREAT
        if hasattr(os, 'O_BINARY'):
            flags |= os.O_BINARY
        if hasattr(os, 'O_NOFOLLOW'):
            flags |= os.O_NOFOLLOW
        try:
            fd = os.open(path, flags, 0o666)
        except OSError:
            raise ToolError('File could not be written.')
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
                raise ToolError('File is not safe to write.')
            try:
                os.ftruncate(fd, 0)
            except OSError:
                raise ToolError('File could not be written.')
            view = memoryview(data)
            while view:
                written = os.write(fd, view)
                if written <= 0:
                    raise OSError('short write')
                view = view[written:]
        except OSError:
            raise ToolError('File could not be written.')
        finally:
            os.close(fd)

    def _append_proof(self, tool, ok, count, **details):
        if _is_within(self.proof, self.work_root):
            raise ToolError('Could not record proof.')
        try:
            st = os.lstat(self.proof)
        except FileNotFoundError:
            st = None
        except OSError:
            raise ToolError('Could not record proof.')
        if st is not None:
            if _is_link_like(self.proof, st) or not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
                raise ToolError('Could not record proof.')
        record = {'tool': tool, 'ok': bool(ok), 'count': int(count), **details}
        line = json.dumps(record, ensure_ascii=True, separators=(',', ':')).encode('ascii') + _LF_BYTES
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
        if hasattr(os, 'O_BINARY'):
            flags |= os.O_BINARY
        if hasattr(os, 'O_NOFOLLOW'):
            flags |= os.O_NOFOLLOW
        try:
            fd = os.open(self.proof, flags, 0o644)
        except OSError:
            raise ToolError('Could not record proof.')
        try:
            view = memoryview(line)
            while view:
                written = os.write(fd, view)
                if written <= 0:
                    raise OSError('short write')
                view = view[written:]
        except OSError:
            raise ToolError('Could not record proof.')
        finally:
            os.close(fd)

    def _tool_definitions(self):
        tools = [
            {
                'name': 'read_file',
                'description': 'Read an allowed project-relative text file.',
                'inputSchema': {
                    'type': 'object',
                    'properties': {
                        'path': {'type': 'string', 'description': 'Exact allowed project-relative path.'}
                    },
                    'required': ['path'],
                    'additionalProperties': False,
                },
            },
            {
                'name': 'search',
                'description': 'Literal text search across allowed text files, limited to 50 matching lines.',
                'inputSchema': {
                    'type': 'object',
                    'properties': {
                        'query': {'type': 'string', 'description': 'Literal text to find.'}
                    },
                    'required': ['query'],
                    'additionalProperties': False,
                },
            },
            {
                'name': 'write_file',
                'description': 'Replace an allowed writable file with full UTF-8 text.',
                'inputSchema': {
                    'type': 'object',
                    'properties': {
                        'path': {'type': 'string', 'description': 'Exact allowed writable project-relative path.'},
                        'content': {'type': 'string', 'description': 'Full UTF-8 file content.'},
                    },
                    'required': ['path', 'content'],
                    'additionalProperties': False,
                },
            },
        ]
        if self.checks:
            tools.append({
                'name': 'verify',
                'description': 'Check Python/JSON syntax, declared assertions and pre-approved test files or container suite.',
                'inputSchema': {
                    'type': 'object',
                    'properties': {},
                    'additionalProperties': False,
                },
            })
        return tools

    def tool_read_file(self, arguments):
        _require_exact_keys(arguments, {'path'})
        rel = arguments['path']
        if not isinstance(rel, str):
            raise ToolError('Invalid path argument.')
        data = self._read_allowed_file(rel)
        if data is None:
            raise ToolError('File is not available.')
        if rel in self.pending_docs:
            self._append_proof('read_file', True, 0, path=rel)
            self.pending_docs.remove(rel)
        return _decode_text(data)

    def tool_search(self, arguments):
        _require_exact_keys(arguments, {'query'})
        query = arguments['query']
        if not isinstance(query, str) or not query or len(query) > MAX_QUERY_CHARS:
            raise ToolError('Invalid search query.')
        if _NUL in query or _CR in query or _LF in query:
            raise ToolError('Invalid search query.')
        matches = []
        limited = False
        for rel in self.allowed_order:
            if len(matches) >= MAX_SEARCH_MATCHES:
                limited = True
                break
            try:
                data = self._read_allowed_file(rel)
                if data is None:
                    continue
                text = _decode_text(data)
            except ToolError:
                continue
            for lineno, line in enumerate(text.splitlines(), 1):
                if query in line:
                    snippet = line
                    if len(snippet) > MAX_SEARCH_LINE_CHARS:
                        snippet = snippet[:MAX_SEARCH_LINE_CHARS] + '...'
                    matches.append(f'{rel}:{lineno}: {snippet}')
                    if len(matches) >= MAX_SEARCH_MATCHES:
                        limited = True
                        break
        if not matches:
            return 'No matches found.'
        output = _LF.join(matches)
        if limited:
            output += _LF + '(results limited to 50 matches)'
        if len(output) > MAX_SEARCH_RESPONSE_CHARS:
            output = output[:MAX_SEARCH_RESPONSE_CHARS] + _LF + '(response truncated)'
        return output

    def tool_write_file(self, arguments):
        if self.pending_docs:
            raise ToolError('Read all listed plan documents before editing.')
        _require_exact_keys(arguments, {'path', 'content'})
        rel = arguments['path']
        content = arguments['content']
        if not isinstance(rel, str):
            raise ToolError('Invalid path argument.')
        if not isinstance(content, str):
            raise ToolError('Invalid content argument.')
        if rel not in self.allowed:
            raise ToolError('Path is not allowed.')
        if rel not in self.writable:
            raise ToolError('Path is read-only.')
        if not content.strip():
            raise ToolError('Empty writes are not allowed.')
        if _NUL in content:
            raise ToolError('Binary content is not allowed.')
        original = self._read_allowed_file(rel)
        original_crlf = original is not None and _CRLF_BYTES in original
        if original is not None:
            _decode_text(original)
        final_text = _LF_NOT_AFTER_CR.sub(_CRLF, content) if original_crlf else content
        if _NUL in final_text:
            raise ToolError('Binary content is not allowed.')
        try:
            data = final_text.encode('utf-8')
        except UnicodeEncodeError:
            raise ToolError('Content must be valid UTF-8 text.')
        if not data:
            raise ToolError('Empty writes are not allowed.')
        if len(data) > MAX_FILE_BYTES:
            raise ToolError('File exceeds size limit.')
        path = self._target_path(rel)
        self._ensure_parents(rel, create=True)
        self._stat_regular(path)
        if self.expected is None:
            self._write_bytes(path, data)
            self._append_proof('write_file', True, 0)
        else:
            # Direct edits replace the original only after scope and content checks.
            import screening
            screening.screen(final_text)
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
                temp = Path(tmp.name)
            try:
                temp.write_bytes(data)
                self._read_allowed_file(rel)
                if original is None:
                    os.link(temp, path)
                else:
                    temp.chmod(stat.S_IMODE(path.stat().st_mode))
                    os.replace(temp, path)
            finally:
                temp.unlink(missing_ok=True)
            self.expected[rel] = hashlib.sha256(data).hexdigest()
            self._append_proof('write_file', True, 0, path=rel, digest=self.expected[rel])
        return f'Wrote {rel} ({len(data)} bytes).'

    def _check_python(self, rel, text, errors):
        try:
            with warnings.catch_warnings():
                warnings.simplefilter('ignore')
                compile(text.removeprefix('\ufeff'), rel, 'exec')
        except SyntaxError as exc:
            line = exc.lineno if isinstance(exc.lineno, int) and exc.lineno > 0 else 1
            message = exc.msg if isinstance(exc.msg, str) and exc.msg else 'invalid syntax'
            _add_error(errors, rel, line, message)
        except Exception:
            _add_error(errors, rel, 1, 'Python compilation failed.')

    def _check_json(self, rel, text, errors):
        try:
            json.loads(text.removeprefix('\ufeff'), parse_constant=_reject_constant)
        except json.JSONDecodeError as exc:
            line = exc.lineno if isinstance(exc.lineno, int) and exc.lineno > 0 else 1
            message = exc.msg if isinstance(exc.msg, str) and exc.msg else 'invalid JSON'
            _add_error(errors, rel, line, message)
        except (ValueError, RecursionError):
            _add_error(errors, rel, 1, 'invalid JSON')
        except Exception:
            _add_error(errors, rel, 1, 'JSON validation failed.')

    def tool_verify(self, arguments):
        _require_exact_keys(arguments, set())
        if not self.checks:
            raise ToolError('Verification is not enabled.')
        errors = []
        count = 0
        for rel in self.allowed_order:
            lower = rel.lower()
            is_python = lower.endswith('.py')
            is_json = lower.endswith('.json')
            if not is_python and not is_json:
                continue
            try:
                data = self._read_allowed_file(rel)
            except ToolError:
                count += 1
                _add_error(errors, rel, 1, 'File could not be checked safely.')
                continue
            if data is None:
                continue
            try:
                text = _decode_text(data)
            except ToolError:
                count += 1
                _add_error(errors, rel, 1, 'File is not valid UTF-8 text.')
                continue
            count += 1
            if is_python:
                self._check_python(rel, text, errors)
            else:
                self._check_json(rel, text, errors)
        for case in self.assertions:
            rel = case['path']
            data = self._read_allowed_file(rel)
            count += 1
            if data is None or case['contains'].replace(_CRLF, _LF) not in _decode_text(data).replace(_CRLF, _LF):
                _add_error(errors, rel, 1, 'Expected text missing: ' + case['contains'])
        if not errors and self.test_files:
            # Only the named, pre-reviewed test entry points. No shell or model-supplied args.
            for name in self.test_files:
                if self.expected is None or name in self.writable or self._read_allowed_file(name) is None:
                    raise ToolError('Invalid direct test scope.')
                for rel in self.allowed_order:
                    self._read_allowed_file(rel)
                file = str(self._target_path(name))
                if name.endswith('.py'):
                    # Discovery imports sibling packages even with an exact filename pattern.
                    runner = ("import os,sys,unittest,importlib.util as u;"
                              "path=sys.argv[1];sys.path.extend([os.path.dirname(path),os.getcwd()]);"
                              "spec=u.spec_from_file_location('_bridge_test',path);"
                              "module=u.module_from_spec(spec);sys.modules[spec.name]=module;"
                              "spec.loader.exec_module(module);"
                              "suite=unittest.defaultTestLoader.loadTestsFromModule(module);"
                              "r=unittest.TextTestRunner().run(suite);"
                              "sys.exit(0 if r.testsRun and r.wasSuccessful() else 1)")
                    command = [sys.executable, '-I', '-B', '-X', 'utf8', '-c', runner, file]
                else:
                    import shutil
                    node = next((shutil.which(str(Path(p) / 'node')) for p in os.get_exec_path()
                                 if Path(p).is_absolute() and shutil.which(str(Path(p) / 'node'))), None)
                    if not node or not Path(node).is_absolute():
                        raise ToolError('Node unavailable.')
                    command = [node,'--test',file]
                env = {k:v for k,v in os.environ.items() if k.upper() in
                       {'PATH','SYSTEMROOT','TEMP','TMP','TMPDIR','LANG','LC_ALL'}}
                count += 1
                try:
                    result = subprocess.run(command, cwd=self.work_root, env=env, timeout=60,
                                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                            stderr=subprocess.DEVNULL)
                    if result.returncode:
                        _add_error(errors, name, 1, 'Test command failed.')
                except (OSError,subprocess.TimeoutExpired):
                    _add_error(errors, name, 1, 'Test command unavailable or timed out.')
        if not errors and self.suite:
            files = {rel: self._read_allowed_file(rel) for rel in self.allowed_order}
            count += 1
            if not run_suite(self.suite, files, self.runtime):
                _add_error(errors, 'suite', 1, 'Container test failed or unavailable.')
        if count == 0:
            summary = {
                'ok': False,
                'count': 0,
                'errors': [],
                'message': 'No allowed Python or JSON files were available to verify.',
            }
            body = json.dumps(summary, ensure_ascii=False, separators=(',', ':'))
            self._append_proof('verify', False, 0)
            raise ToolError(body)
        ok = not errors
        summary = {'ok': ok, 'count': count, 'errors': errors[:MAX_VERIFY_ERRORS]}
        if len(errors) > MAX_VERIFY_ERRORS:
            summary['omitted_errors'] = len(errors) - MAX_VERIFY_ERRORS
        body = json.dumps(summary, ensure_ascii=False, separators=(',', ':'))
        self._append_proof('verify', ok, count)
        if not ok:
            raise ToolError(body)
        return body

    def call_tool(self, name, arguments):
        try:
            if not isinstance(name, str) or not isinstance(arguments, dict):
                raise ToolError('Invalid tool call.')
            if name == 'read_file':
                text = self.tool_read_file(arguments)
            elif name == 'search':
                text = self.tool_search(arguments)
            elif name == 'write_file':
                text = self.tool_write_file(arguments)
            elif name == 'verify':
                if not self.checks:
                    raise ToolError('Verification is not enabled.')
                text = self.tool_verify(arguments)
            else:
                raise ToolError('Unknown tool.')
            return {'content': [{'type': 'text', 'text': text}], 'isError': False}
        except ToolError as exc:
            return _tool_error(str(exc))
        except Exception:
            return _tool_error('Tool call failed.')

    def _handle_message(self, message):
        if not isinstance(message, dict):
            return _rpc_error(None, -32600, 'Invalid Request')
        if 'id' not in message:
            return None
        req_id = message.get('id')
        if not (req_id is None or (isinstance(req_id, (str, int)) and not isinstance(req_id, bool))):
            return _rpc_error(None, -32600, 'Invalid Request')
        if message.get('jsonrpc') != '2.0' or not isinstance(message.get('method'), str):
            return _rpc_error(req_id, -32600, 'Invalid Request')
        method = message['method']
        params = message.get('params')
        if method == 'initialize':
            if params is None:
                params = {}
            if not isinstance(params, dict):
                return _rpc_error(req_id, -32602, 'Invalid params')
            version = params.get('protocolVersion')
            if not isinstance(version, str) or not version or len(version) > 100:
                version = '2024-11-05'
            result = {
                'protocolVersion': version,
                'capabilities': {'tools': {}},
                'serverInfo': {'name': 'codebuddy-delegate-engine', 'version': '1.0.0'},
            }
            return _rpc_result(req_id, result)
        if method == 'ping':
            return _rpc_result(req_id, {})
        if method == 'tools/list':
            return _rpc_result(req_id, {'tools': self._tool_definitions()})
        if method == 'tools/call':
            if not isinstance(params, dict):
                return _rpc_result(req_id, _tool_error('Invalid tool call.'))
            name = params.get('name')
            args = params.get('arguments', {})
            if not isinstance(name, str) or not isinstance(args, dict):
                return _rpc_result(req_id, _tool_error('Invalid tool call.'))
            return _rpc_result(req_id, self.call_tool(name, args))
        return _rpc_error(req_id, -32601, 'Method not found')

    def serve(self):
        stdin = sys.stdin.buffer
        stdout = sys.stdout.buffer
        while True:
            try:
                line = stdin.readline(MAX_MESSAGE_BYTES + 1)
            except OSError:
                break
            if not line:
                break
            if len(line) > MAX_MESSAGE_BYTES:
                if not line.endswith(_LF_BYTES):
                    _drain_line(stdin)
                _send(stdout, _rpc_error(None, -32600, 'Request too large'))
                continue
            if not line.strip():
                continue
            try:
                text = line.decode('utf-8')
            except UnicodeDecodeError:
                _send(stdout, _rpc_error(None, -32700, 'Parse error'))
                continue
            try:
                message = json.loads(text, parse_constant=_reject_constant)
            except (ValueError, RecursionError):
                _send(stdout, _rpc_error(None, -32700, 'Parse error'))
                continue
            try:
                response = self._handle_message(message)
            except Exception:
                if isinstance(message, dict) and 'id' in message:
                    raw_id = message.get('id')
                    if not (raw_id is None or (isinstance(raw_id, (str, int)) and not isinstance(raw_id, bool))):
                        raw_id = None
                    response = _rpc_error(raw_id, -32603, 'Internal error')
                else:
                    response = None
            if response is not None:
                _send(stdout, response)


def _decode_text(data):
    if 0 in data:
        raise ToolError('Binary files are not supported.')
    try:
        return data.decode('utf-8')
    except UnicodeDecodeError:
        raise ToolError('File is not valid UTF-8 text.')


def main(argv=None):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    args = sys.argv if argv is None else argv
    if len(args) != 2:
        sys.stderr.write('usage error\n')
        return 2
    control_path = Path(args[1])
    if not control_path.is_absolute():
        sys.stderr.write('engine initialization failed\n')
        return 2
    try:
        engine = Engine.from_control_file(control_path)
    except Exception:
        sys.stderr.write('engine initialization failed\n')
        return 2
    try:
        engine.serve()
    except (BrokenPipeError, KeyboardInterrupt):
        return 0
    except Exception:
        sys.stderr.write('engine execution failed\n')
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
