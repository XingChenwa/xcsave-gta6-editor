"""Build XC Save ZIPs. Only the Windows target needs the embedded runtime."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / 'module'
OUT = ROOT / 'dist'
TARGETS = {
    'windows-amd64': 'runtime/python.exe',
    'darwin-amd64': 'python3',
    'darwin-arm64': 'python3',
}
PYTHON_URL = 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip'
PYTHON_SHA = '4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3'


def windows_runtime():
    path = ROOT / '.work/python.zip'
    if not path.exists():
        path.parent.mkdir(exist_ok=True, parents=True)
        with urlopen(PYTHON_URL, timeout=60) as reply:
            path.write_bytes(reply.read())
    if hashlib.sha256(path.read_bytes()).hexdigest() != PYTHON_SHA:
        raise ValueError('Unexpected Python archive')
    return ZipFile(path)


def module_files():
    for folder, dirs, files in os.walk(MODULE):
        # Never traverse a developer's runtime, virtualenv or Finder metadata.
        dirs[:] = sorted(d for d in dirs if not d.startswith('.') and d not in ('runtime', '__pycache__', '__MACOSX'))
        for name in dirs + sorted(files):
            path = Path(folder) / name
            if path.is_symlink() or (os.name == 'nt' and path.is_junction()):
                raise ValueError(path)
            if name in dirs or name.startswith('.') or name == 'module.json' or path.suffix == '.pyc':
                continue
            yield path.relative_to(MODULE).as_posix(), path


def write_file(archive, name, data):
    # The host launches the interpreter. Scripts and assets only need read access.
    info = ZipInfo(name)
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    archive.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=7)


def validate(archive, target):
    with ZipFile(archive) as z:
        assert z.testzip() is None
        meta = json.loads(z.read('module.json'))
        files = set(z.namelist())
        assert len(files) == len(z.infolist())
        assert meta['entry']['command'] == TARGETS[target]
        if target == 'windows-amd64':
            assert {'runtime/python.exe', 'runtime/python312.zip', 'runtime/LICENSE.txt'} <= files
        else:
            assert not any(f.startswith('runtime/') or f.lower().endswith(
                ('.exe', '.dll', '.pyd', '.bat', '.cmd', '.so', '.dylib')) for f in files)
        assert {'module.json', 'server.py', 'engine/asav.py', 'engine/storycheck.py',
                'ui/body-preview.js', 'ui/wardrobe/npc-names.json', 'ui/redesign/wardrobe.css',
                'ui/fursuit.js', 'ui/fursuit-data.js', 'ui/fursuit.css', 'engine/fursuit.py',
                'engine/fursuitdata.py', 'engine/npcwearcache.py', 'engine/charlookscachex.py',
                'engine/npcwearcache.zlib', 'engine/charlookscachex.zlib',
                'LICENSE', 'NOTICE', 'CREDITS.md'} <= files
        assert set(meta['gameNames']) == set(meta['titleIds'])
        assert meta['workspaceMode'] == 'required' and meta['platforms'] == ['ps5']
        assert 'edit' in meta['capabilities']
        catalog = json.loads(z.read('ui/gallery/npc-items.json'))
        assert catalog['lucia'] and catalog['jason']
        for role in ('cover', 'hero', 'icon'):
            path = meta['assets'][role]
            assert Path(path).suffix.lower() in ('.png', '.jpg', '.jpeg', '.webp'), role
            assert 0 < z.getinfo(path).file_size <= 2 * 1024 * 1024, role
            header = z.read(path)[:12]
            assert header.startswith((b'\x89PNG\r\n\x1a\n', b'\xff\xd8\xff')) or (header[:4] == b'RIFF' and header[8:] == b'WEBP'), role
        assert not any(f.lower().endswith(('.asav', '.jsav', 'workspace.json', 'chives.dat', 'memory.dat', '.log', '.env')) for f in files)


def package(target):
    meta = json.loads((MODULE / 'module.json').read_bytes())
    meta['entry']['command'] = TARGETS[target]
    name = f"{meta['id']}-{meta['version']}-{target}"
    OUT.mkdir(exist_ok=True)
    archive = OUT / (name + '.zip')
    pending = archive.with_suffix('.zip.part')
    with ZipFile(pending, 'w') as z:
        write_file(z, 'module.json', json.dumps(meta, ensure_ascii=False, indent=2) + '\n')
        for rel, path in module_files():
            write_file(z, rel, path.read_bytes())
        if target == 'windows-amd64':
            with windows_runtime() as runtime:
                for filename in runtime.namelist():
                    write_file(z, 'runtime/' + filename, runtime.read(filename))
    validate(pending, target)
    pending.replace(archive)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix('.sha256').write_text(f'{digest}  {archive.name}\n', encoding='ascii')
    print(archive, archive.stat().st_size, digest)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', choices=TARGETS, action='append', help='Repeat to select targets. Default: all.')
    for target in parser.parse_args().target or TARGETS:
        package(target)
