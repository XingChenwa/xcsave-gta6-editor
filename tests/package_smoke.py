"""Run a built module twice against a synthetic XC Save PC compatibility workspace."""
import hashlib
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'module/engine'))
import fixture


def request(port, path, payload=None, *, timeout=10):
    conn = HTTPConnection('127.0.0.1', port, timeout=timeout)
    try:
        headers = {'X-XC-Editor': '1'} if path.startswith('/api/') else {}
        if payload is not None:
            headers['Content-Type'] = 'application/json'
            conn.request('POST', path, json.dumps(payload), headers)
        else:
            conn.request('GET', path, headers=headers)
        response = conn.getresponse()
        data = response.read()
        assert response.status == 200, (response.status, data[:250])
        return json.loads(data) if path.startswith('/api/') else data
    finally:
        conn.close()


def run(module, root, expected, new_value=None):
    meta = json.loads((module / 'module.json').read_bytes())
    entry = meta['entry']
    command = entry['command']
    if command == 'python3':
        # Windows often maps python3 to a Store launcher. Exercise the Mac
        # scripts with this interpreter there, and use the real PATH on Mac.
        if sys.platform == 'win32':
            command = sys.executable
    else:
        assert command == 'runtime/python.exe' and sys.platform == 'win32'
        command = str(module / command)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    env = dict(os.environ, XCSAVE_PORT=str(port), XCSAVE_MODULE_DATA_DIR=str(root.parent / '模块 数据'),
               XCSAVE_WORKSPACE_PATH=str(root), XCSAVE_WORKSPACE_ID='pc-test',
               XCSAVE_WORKSPACE_PLATFORM='pc', XCSAVE_WORKSPACE_TITLE_ID='GTA6',
               XCSAVE_MODULE_CONFIG='{"onlineImages":false}')
    proc = subprocess.Popen([command, *entry['args']], cwd=module / entry['workingDir'], env=env)
    try:
        deadline = time.monotonic() + 30
        while True:
            try:
                # On macOS a connection made before listen() can time out
                # instead of being refused. Only retry the startup GET.
                assert b'<!doctype html>' in request(port, '/', timeout=1)
                break
            except (ConnectionRefusedError, socket.timeout):
                if proc.poll() is not None or time.monotonic() > deadline:
                    raise
                time.sleep(.1)
        state = request(port, '/api/state')
        assert state['pcWorkspace'] and state['localOnly'] and not state['online3d']
        assert not state['issues'], state['issues']
        slot, = state['slots']
        assert slot['inner'] == 'SARC0000' and slot['storageFormat'] == 'JSAV'
        row = next(x for x in slot['items'] if x['inv'] == 0 and x['kind'] == 'cash')
        assert row['value'] == expected
        if new_value is not None:
            change = dict(inv=0, idx=row['idx'], value=expected, newValue=new_value)
            body = dict(selectionId=state['selectionId'], items=[dict(slot=slot['file'], money=[change])])
            assert request(port, '/api/patch-many', body) == {'saved': 1}
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def test_archive(archive):
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    assert archive.with_suffix('.sha256').read_text('ascii').split() == [digest, archive.name]
    with TemporaryDirectory(prefix='XC 存档 ') as temp:
        module = Path(temp) / '剧情 编辑器'
        with ZipFile(archive) as package:
            package.extractall(module)
        root = Path(temp) / '工作区 files'
        folder = root / 'image-000/pc-save'
        folder.mkdir(parents=True)
        fixture.write_sfo(folder)
        (folder / 'SARC0000').write_bytes(fixture.sample())
        manifest = dict(id='pc-test', host='pc', localOnly=True, decryptScope='slot',
                        images=[dict(prefix='image-000', leaf='pc-save', titleId='PPSA01547')])
        (root / 'workspace.json').write_text(json.dumps(manifest), 'utf8')
        run(module, root, 5000, 6500)
        run(module, root, 6500)
        assert not list(module.rglob('__pycache__'))
        print('Startup, save and restart passed:', archive.name)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        raise SystemExit('Usage: package_smoke.py archive.zip [...]')
    for path in sys.argv[1:]:
        test_archive(Path(path))
