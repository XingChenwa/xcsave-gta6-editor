"""Pack local module sources and the pinned Windows embeddable Python distribution."""
import hashlib
import json
from urllib.request import urlopen
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

root = Path(__file__).resolve().parents[1]
folder = root/'module'
meta = json.loads((folder/'module.json').read_text('utf-8'))
runtime = root/'.work/python.zip'
sha = '4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3'
if not (folder/'runtime/python.exe').exists():
    if not runtime.exists():
        runtime.parent.mkdir(exist_ok=True, parents=True)
        with urlopen('https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip', timeout=60) as reply:
            runtime.write_bytes(reply.read())
    if hashlib.sha256(runtime.read_bytes()).hexdigest() != sha:
        raise ValueError('Unexpected Python archive')
    with ZipFile(runtime) as src:
        src.extractall(folder/'runtime')

out = root/'dist'
out.mkdir(exist_ok=True)
name = f"{meta['id']}-{meta['version']}-windows-amd64"
archive = out/(name+'.zip')
with ZipFile(archive,'w',ZIP_DEFLATED,compresslevel=7) as z:
    for p in sorted(folder.rglob('*')):
        if p.is_symlink() or p.is_junction():
            raise ValueError(p)
        if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc':
            z.write(p,p.relative_to(folder).as_posix())

with ZipFile(archive) as z:
    assert z.testzip() is None
    assert meta['entry']['command'] in z.namelist()
    assert {'module.json', 'engine/asav.py', 'engine/storycheck.py'} <= set(z.namelist())
    assert set(meta['gameNames']) == set(meta['titleIds'])
    assert meta['workspaceMode'] == 'required' and 'ps5' in meta['platforms']
    assert 'edit' in meta['capabilities']
    assert 'ui/body-preview.js' in z.namelist()
    catalog = json.loads(z.read('ui/gallery/npc-items.json'))
    assert catalog['lucia'] and catalog['jason']
    for role in ('cover','hero','icon'):
        path = meta['assets'][role]
        assert Path(path).suffix.lower() in ('.png','.jpg','.jpeg','.webp'), role
        assert 0 < z.getinfo(path).file_size <= 2 * 1024 * 1024, role
        header = z.read(path)[:12]
        assert header.startswith((b'\x89PNG\r\n\x1a\n', b'\xff\xd8\xff')) or (header[:4] == b'RIFF' and header[8:] == b'WEBP'), role
    assert not any(f.lower().endswith(('.asav','.jsav','workspace.json','chives.dat','memory.dat','.log','.env')) for f in z.namelist())
digest = hashlib.sha256(archive.read_bytes()).hexdigest()
(out/(name+'.sha256')).write_text(f'{digest}  {archive.name}\n',encoding='ascii')
print(archive, archive.stat().st_size, digest)
