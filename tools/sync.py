"""Prepare a reviewable XC Save candidate from a clean upstream checkout."""
import ast
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT/'.work/upstream'
PIN = ROOT/'tools/upstream.json'


def git(*args):
    return subprocess.check_output(['git', *args], cwd=SRC).decode('utf8')


def remap(diff, name):
    """Map one-based anchors across insertions/deletions. Never guess inside a rewrite."""
    hunks = []
    for old, n, new, m in re.findall(r'^@@ -(\d+)(,\d+)? \+(\d+)(,\d+)? @@', diff, re.M):
        a, b = int(n[1:] or 1), int(m[1:] or 1)
        hunks.append((int(old) + (a == 0), a, b))

    def line(i):
        offset = 0
        for first, before, after in hunks:
            if i < first:
                break
            if i < first + before:
                if before != after:
                    raise ValueError(f'{name}:{i} was rewritten. Review the extraction boundary.')
                break
            offset += after - before
        return i + offset
    return line


def move_js(text, line):
    # All fixed four/five digit offsets in the extraction section are one-based
    # except direct array accesses. Date and parser version constants are not offsets.
    body, tail = text.split('chunks.push(shim);', 1)
    def move(m):
        n = int(m.group())
        if body[:m.start()].endswith(('ecmaVersion:', 'AbortSignal.timeout(')):
            return m.group()
        index = int(body[:m.start()].endswith('source['))
        return str(line(n + index) - index)
    return re.sub(r'\b\d{4,5}\b', move, body) + 'chunks.push(shim);' + tail


def move_py(text, line):
    return re.sub(r'part\((\d+),(\d+)\)', lambda m: f'part({line(int(m[1]))},{line(int(m[2]))})', text)


def build():
    for cmd in ([sys.executable, '-B', 'tools/extract.py'], ['node', 'tools/trim.cjs'],
                [sys.executable, '-B', 'tools/gallery.py']):
        subprocess.run(cmd, cwd=ROOT, check=True)
    for name in ['LICENSE', 'NOTICE', 'CREDITS.md']:
        (ROOT/name).write_bytes((ROOT/'module'/name).read_bytes())


def main():
    pin = json.loads(PIN.read_bytes())
    old, new = pin['commit'], git('rev-parse','HEAD').strip()
    if git('status','--porcelain').strip():
        raise SystemExit('Use a clean upstream checkout.')
    if any(row.startswith(('120000 ', '160000 ')) for row in git('ls-files','-s').splitlines()):
        raise SystemExit('Review new symlinks or submodules first.')
    if old == new:
        print('Rebuilding the pinned revision', new)
        return build()
    if not re.fullmatch('[0-9a-f]{40}',old):
        raise ValueError('Unexpected upstream commit')
    if subprocess.run(['git','cat-file','-e',old],cwd=SRC,stderr=subprocess.DEVNULL).returncode:
        subprocess.run(['git','fetch','--depth=1','origin',old],cwd=SRC,check=True)
    if git('diff','--name-only',old,new,'--','LICENSE','NOTICE').strip():
        raise SystemExit('Upstream licence or NOTICE changed. Review before distribution.')
    def offsets(path):
        return remap(git('diff','--no-color','-U0',old,new,'--',path), path)

    version = next(ast.literal_eval(n.value) for n in ast.parse((SRC/'engine/app.py').read_bytes()).body
                   if isinstance(n,ast.Assign) and getattr(n.targets[0],'id',None)=='VERSION')
    if not re.fullmatch(r'\d+\.\d+\.\d+', version):
        raise ValueError('Review upstream version')
    changes = {}
    for script, path, move in [('trim.cjs','ui/app.js',move_js),('extract.py','engine/app.py',move_py)]:
        p = ROOT/'tools'/script
        changes[p] = move(p.read_text('utf8'), offsets(path))
    for rel in ('module/README.md','module/ui/index.html'):
        p = ROOT/rel
        # Only update the current attribution. Historical release notes keep their source links.
        changes[p] = ''.join(
            row.replace(old,new).replace(pin['version'],version)
            if rel.endswith('.html') or '提取第五步 Edit' in row else row
            for row in p.read_text('utf8').splitlines(keepends=True))
    meta = ROOT/'module/module.json'
    data = json.loads(meta.read_bytes())
    base, number = data['version'].rsplit('.',1)
    data['version'] = f'{base}.{int(number)+1}'
    readme = ROOT/'module/README.md'
    changes[readme] = re.sub(r'^(# [^\n]+ )\d+\.\d+\.\d+', lambda m: m[1]+data['version'], changes[readme], count=1)
    changes[meta] = json.dumps(data, ensure_ascii=False, indent=2)+'\n'
    changes[PIN] = json.dumps(dict(commit=new,version=version),indent=2)+'\n'
    for path, content in changes.items():
        path.write_text(content, 'utf8', newline='\n')
    build()
    print('Candidate', data['version'], 'based on', version, new)


if __name__ == '__main__':
    main()
