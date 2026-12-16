"""XC Save workspace adapter. All mutations go through commit()."""
import json
import os
from pathlib import Path
import re
import secrets
import struct
import tempfile

import editor
import money
import savedit
import savetimes

TITLE_IDS = json.loads(Path(__file__).with_name('module.json').read_text('utf8'))['titleIds']
MAX_SIZE = 64 << 20


class Conflict(ValueError):
    pass


def safe(root, path):
    return path.resolve().is_relative_to(root) and not any(
        p.is_symlink() or p.is_junction() for p in (path, *path.parents) if p.is_relative_to(root))


def metadata(root, folder):
    path = folder / 'sce_sys' / 'param.sfo'
    info = {}
    if safe(root, path) and path.is_file() and path.stat().st_size < 2**20:
        data = path.read_bytes()
        try:
            magic, _, keys, values, count = struct.unpack_from('<4sIIII', data)
            if magic == b'\0PSF' and count <= 512:
                for i in range(count):
                    key, fmt, size, _, pos = struct.unpack_from('<HHIII', data, 20+16*i)
                    name = data[keys+key:data.index(0, keys+key)].decode()
                    raw = data[values+pos:values+pos+size]
                    if name in ('TITLE_ID','SUBTITLE','PARAMS'):
                        info[name] = raw.rstrip(b'\0').decode('utf8','replace') if fmt == 0x204 else raw
        except (ValueError, struct.error):
            pass
    return info


def parse(data):
    if data[:4] != b'JSAV' or not 16 <= len(data) <= MAX_SIZE:
        raise ValueError('只支持已解密的 JSAV 剧情存档')
    n = sum(struct.unpack_from('<II', data, 8))
    end = 16 + 20*n
    if not 1 <= n <= 8192 or end > len(data):
        raise ValueError('存档目录无效')
    for i in range(n):
        pos, size = struct.unpack_from('<II', data, 28+i*20)
        if pos < end or pos + size > len(data):
            raise ValueError('存档分区越界')
        end = pos + size
    info = money.scan(data)
    try:
        ammo = savedit.ammo(savedit.section(data, money.SEC_INV))
    except Exception:
        ammo = []
    return dict(items=info['items'], ledger=info['ledger'], ammo=ammo, size=len(data))


def stage(path, data):
    temp = tempfile.NamedTemporaryFile(dir=path.parent, prefix='.xc-', delete=False)
    try:
        with temp:
            temp.write(data)
            temp.flush()
            os.fsync(temp.fileno())
        return Path(temp.name)
    except BaseException:
        Path(temp.name).unlink(missing_ok=True)
        raise


class Workspace:
    def __init__(self, location, wid):
        self.root = Path(location).resolve(strict=True) if location else None
        self.wid = wid
        self.issues = []
        self.slots = editor.STATE['slots'] = []
        editor.CACHE.clear()
        self.version = secrets.token_hex(16)
        if self.root:
            self.load()

    def manifest(self):
        path = self.root / 'workspace.json'
        if not safe(self.root, path):
            raise Conflict('工作区清单路径无效')
        return path.read_bytes() if path.exists() else b'{}'

    def load(self):
        self.header = self.manifest()
        manifest = json.loads(self.header.decode('utf-8-sig'))
        if self.wid and manifest.get('id') and manifest['id'] != self.wid:
            raise Conflict('工作区 ID 不匹配')
        images = {i['prefix']:i for i in manifest.get('images') or []}
        for folder in sorted(self.root.glob('image-[0-9][0-9][0-9]/*')):
            if not safe(self.root, folder) or not folder.is_dir():
                continue
            image = folder.parent.name
            row = images.get(image, {})
            if images and row.get('leaf') != folder.name:
                continue
            if row.get('titleId') and row['titleId'] not in TITLE_IDS:
                continue
            meta = metadata(self.root, folder)
            if meta.get('TITLE_ID') and meta['TITLE_ID'] not in TITLE_IDS:
                continue
            for f in sorted(folder.iterdir()):
                if not re.fullmatch(r'SARC[0-9]+|memory\.dat', f.name, re.I):
                    continue
                if not safe(self.root, f) or not f.is_file():
                    continue
                try:
                    if f.stat().st_size > MAX_SIZE:
                        raise ValueError('文件过大')
                    data = f.read_bytes()
                    info = parse(data)
                except Exception as e:
                    self.issues.append(f'{image} / {f.name} · {str(e)[:100]}')
                    continue
                auto = f.name.lower() == 'memory.dat'
                name = savedit.AUTOSAVE_FILE if auto else 'sdimg_SAVEDATA' + f.name.upper()
                if editor.slot_by_file(name):
                    name = image + '/' + folder.name + '/' + name
                subtitle = meta.get('SUBTITLE') or f.name
                self.slots.append(dict(info, file=name, inner=f.name, subtitle=f'{subtitle} · {image}',
                    savedAt=savetimes.from_params(meta.get('PARAMS')), sizeLimit=savedit.AUTOSAVE_MAX if auto else None,
                    modified=False, applied=None, changes=[], _bytes=data, _path=f))

    def public(self):
        return dict(selectionId=self.version, issues=self.issues, hasSession=bool(self.slots),
                    slots=[{k:v for k,v in s.items() if not k.startswith('_')} for s in self.slots],
                    localEdit=True, teleport=True, version=editor.VERSION, itemMax=5492, itemHeadroom=300)

    def verify(self, slot):
        p = slot['_path']
        if (self.manifest() != self.header or not safe(self.root,p) or not p.is_file()
                or p.stat().st_size != slot['size'] or p.read_bytes() != slot['_bytes']):
            raise Conflict('工作区或存档已被其他程序改动，请停止并重新打开模块。')

    def commit(self, body):
        if body.get('selectionId') != self.version:
            raise Conflict('页面已过期，请重新打开模块。')
        items = body.get('items')
        if not isinstance(items, list) or not items or len(items) > len(self.slots):
            raise ValueError('修改列表无效')
        prepared = {}
        for item in items:
            name = item['slot']
            slot = editor.slot_by_file(name)
            if not slot or name in prepared:
                raise ValueError('存档槽不存在或重复')
            self.verify(slot)
            data, log = savedit.apply(slot['_bytes'], editor.patch_edits(item))
            if not log:
                raise ValueError(slot['inner'] + ' 没有可写入的修改')
            if slot['sizeLimit'] and len(data) > slot['sizeLimit']:
                data = savedit.autosave_trim(data)
                if len(data) > slot['sizeLimit']:
                    raise ValueError('自动存档超过大小上限，请减少修改。')
            prepared[name] = (slot, data, parse(data))
        staged, written = {}, []
        try:
            for slot, data, _ in prepared.values():
                p = slot['_path']
                staged[p] = stage(p, data)
            for slot, data, _ in prepared.values():
                self.verify(slot)
                p = slot['_path']
                os.replace(staged[p], p)
                written.append(slot)
                if p.read_bytes() != data:
                    raise OSError('写入后校验失败')
        except Exception:
            for slot in reversed(written):
                p = slot['_path']
                os.replace(stage(p,slot['_bytes']),p)
            raise
        finally:
            for tmp in staged.values():
                tmp.unlink(missing_ok=True)
        for slot, data, info in prepared.values():
            slot.update(info, _bytes=data)
        editor.CACHE.clear()
        self.version = secrets.token_hex(16)
        return {'saved':len(written)}
