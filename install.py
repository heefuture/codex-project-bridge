"""Install for the current OS user. Does not invoke a model."""
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parent
NAME = 'codebuddy-delegate'
FILES = ['SKILL.md', 'agents/openai.yaml', 'references/dispatch.md',
         'scripts/Invoke-CodeBuddy.ps1', 'scripts/delegate.py']


def install(home, codex):
    if sys.version_info < (3, 13):
        raise SystemExit('Python 3.13+ required')
    target = home / '.agents/skills' / NAME
    guide = codex / 'AGENTS.md'
    rule = (ROOT / 'default-instructions.md').read_text(encoding='utf-8').strip()
    if guide.is_symlink() or target.is_symlink():
        raise SystemExit('Check linked installation manually.')
    previous = guide.read_text(encoding='utf-8-sig') if guide.exists() else ''
    if rule not in previous and ('$codebuddy-delegate' in previous or rule.splitlines()[0] in previous):
        raise SystemExit('Existing custom instructions detected. Merge default-instructions.md manually.')
    if target.exists():
        if any(not (target / f).is_file() or
               (target / f).read_bytes() != (ROOT / NAME / f).read_bytes() for f in FILES):
            raise SystemExit(f'Existing skill differs. Back it up and move it outside skills first: {target}')
    else:
        target.mkdir(parents=True)
        for item in FILES:
            (target / item).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / NAME / item, target / item)
    if rule not in previous:
        guide.parent.mkdir(parents=True, exist_ok=True)
        with guide.open('a', encoding='utf-8') as out:
            out.write(('\n\n' if previous else '') + rule + '\n')
    print(target)
    print(guide)


if __name__ == '__main__':
    install(Path.home(), Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex'))
