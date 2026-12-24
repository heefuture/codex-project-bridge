"""Preview or explicitly publish small Codex pointers, never copy executable settings."""
import argparse
import hashlib
import json
import ntpath
import os
from pathlib import Path
import re
import tempfile
import tomllib

SOURCES = ('.codebuddy', '.claude', '.cursor')
NAME = re.compile(r'[a-z][a-z0-9]*(?:-[a-z0-9]+)*')
RESERVED = {'codebuddy-delegate', 'project-bootstrap', 'worker', 'default', 'explorer'}
MARKER = 'Codex Project Bridge v1 '
LIMIT = 256 * 1024


def checked(root, rel):
    path = root
    for part in rel.parts:
        path = path / part
        if path.is_symlink() or path.is_junction():
            raise ValueError('link')
    return path


def load(path):
    st = path.stat()
    if not path.is_file() or st.st_nlink != 1 or st.st_size > LIMIT:
        raise ValueError('file')
    return path.read_text(encoding='utf-8-sig')


def entries(root, folder, role):
    base = checked(root, folder)
    if not base.is_dir():
        return []
    result = []
    for p in sorted(base.iterdir()):
        if role:
            if p.suffix == ('.toml' if folder.parts[0] == '.codex' else '.md'):
                result.append((p.stem, folder / p.name))
        elif not p.is_symlink() and not p.is_junction() and p.is_dir():
            result.append((p.name, folder / p.name / 'SKILL.md'))
    return result


def description(text, name):
    header = re.match(r'---[ \t]*\n(.*?)\n---[ \t]*\n', text, re.S)
    if not header or not text[header.end():].strip():
        raise ValueError('missing frontmatter/body')
    fields = {}
    for line in header[1].splitlines():
        if not line.strip() or line.startswith('#'):
            continue
        key, sep, value = line.partition(':')
        if not sep or not re.fullmatch(r'[\w-]+', key) or key in fields:
            raise ValueError('complex metadata')
        value = value.strip()
        if not value or value[0] in '|>':
            raise ValueError('multiline')
        if value.startswith('"'):
            value = json.loads(value)
        elif value.startswith("'") and value.endswith("'"):
            value = value[1:-1].replace("''", "'")
        fields[key] = value
    desc = fields.get('description', '')
    if (fields.get('name') != name or not 1 <= len(desc) <= 512 or
            not desc.isprintable() or desc[0] in '[{*&!#' or ' #' in desc):
        raise ValueError('name/description')
    if 'disable-model-invocation' in fields or 'context' in fields:
        raise ValueError('manual-only or isolated context')
    return desc


def fingerprint(body):
    return hashlib.sha256(body.encode()).hexdigest()


def declared_skill(text, fallback):
    header = re.match(r'---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)', text, re.S)
    if not header:
        return fallback
    match = re.search(r'''(?m)^name:[ \t]*["']?([a-zA-Z0-9_-]+)["']?[ \t]*(?:#.*)?$''', header[1])
    return match[1] if match else fallback


def pointer(role, name, desc, src):
    quote = lambda s: json.dumps(s, ensure_ascii=False)
    common = ('按当前任务和项目规则执行。只按需读原文及相对引用。不得继承原工具授权、模型配置、'
              '脚本或钩子。冲突或能力不符时报告限制。')
    if role:
        instructions = f'只读分析角色，先读项目指引及 {src}。{common} 不写文件，不代为执行外部操作。'
        body = (f'name = {quote(name.replace("-", "_"))}\ndescription = {quote(desc)}\n'
                f'developer_instructions = {quote(instructions)}\nsandbox_mode = "read-only"\n')
        return f'# {MARKER}{fingerprint(body)}\n{body}'
    header = f'---\nname: {name}\ndescription: {quote(desc)}\n---\n'
    tail = f'阅读 [原技能](../../../{src})，相对路径从原技能所在目录解析。{common}\n'
    return header + f'<!-- {MARKER}{fingerprint(header + tail)} -->\n' + tail


def managed(text, role):
    prefix, suffix = ('# ', '') if role else ('<!-- ', ' -->')
    lines = text.splitlines(keepends=True)
    i = 0 if role else 4
    if len(lines) <= i:
        return False
    line = lines.pop(i)
    return line == f'{prefix}{MARKER}{fingerprint("".join(lines))}{suffix}\n'


def publish(root, dest, data, previous):
    target = checked(root, dest)
    target.parent.mkdir(parents=True, exist_ok=True)
    checked(root, dest)
    if previous is None:
        with target.open('x', encoding='utf-8', newline='\n') as out:
            out.write(data)
        return
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        tmp.write_bytes(data.encode())
        if load(checked(root, dest)) != previous:
            raise ValueError('modified during sync')
        tmp.replace(target)
    finally:
        tmp.unlink(missing_ok=True)


def sync(project, apply=False):
    root = Path(project)
    if not root.is_absolute() or not root.is_dir() or root.resolve() != root:
        raise ValueError('Use the physical absolute project directory.')
    actions = []

    def note(path, status):
        actions.append({'path': path.as_posix(), 'status': status})

    for role in (False, True):
        output = Path('.codex/agents' if role else '.agents/skills')
        existing = {}
        occupied = set()
        for name, dst in entries(root, output, role):
            try:
                path = checked(root, dst)
                if not path.exists() and not role:
                    occupied.add(name)
                    continue
                original = load(path)
                if managed(original, role):
                    existing[dst] = original
                native = tomllib.loads(original)['name'] if role else declared_skill(original, name)
                if not isinstance(native, str):
                    raise ValueError('name')
                if dst not in existing or native.replace('_', '-') != name:
                    occupied.add(name.casefold())
                    occupied.add(native.replace('_', '-').casefold())
            except (ValueError, OSError, KeyError):
                occupied.add(name.casefold())
                note(dst, 'check-native')
        pending = {}
        for prefix in SOURCES:
            folder = Path(prefix, 'agents' if role else 'skills')
            for name, src in entries(root, folder, role):
                if (not NAME.fullmatch(name) or len(name) > 64 or ntpath.isreserved(name)
                        or name in RESERVED or name in occupied):
                    note(src, 'reserved-or-native')
                    continue
                pending.setdefault(name, []).append(src)
        for name, sources in pending.items():
            if len(sources) != 1:
                for src in sources:
                    note(src, 'ambiguous')
                continue
            src = sources[0]
            dst = output / (name + '.toml' if role else name + '/SKILL.md')
            try:
                desc = description(load(checked(root, src)), name)
                data = pointer(role, name, desc, src.as_posix())
                target = checked(root, dst)
                old = existing.pop(dst, None)
                if target.exists() and old is None:
                    note(dst, 'manual')
                    continue
                if data == old:
                    note(dst, 'current')
                    continue
                if apply:
                    publish(root, dst, data, old)
                note(dst, 'create' if old is None else 'update')
            except (OSError, ValueError):
                note(src, 'manual-review')
        for dst in existing:
            note(dst, 'stale-review')
    return {'apply': apply, 'entries': actions}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', required=True)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    try:
        print(json.dumps(sync(args.project, args.apply), ensure_ascii=False, indent=2))
    except (ValueError, OSError) as error:
        parser.error(str(error))
