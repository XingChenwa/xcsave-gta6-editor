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
    if data[:4] != b'JSAV':
        raise ValueError('格式不支持，请先导入已解密的 JSAV 剧情存档')
    if not 16 <= len(data) <= MAX_SIZE:
        raise ValueError('存档文件长度异常，文件可能损坏')
    n = sum(struct.unpack_from('<II', data, 8))
    end = 16 + 20*n
    if not 1 <= n <= 8192 or end > len(data):
        raise ValueError('存档目录无效，文件可能损坏')
    for i in range(n):
        pos, size = struct.unpack_from('<II', data, 28+i*20)
        if pos < end or pos + size > len(data):
            raise ValueError('存档分区越界，文件可能损坏')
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
        if not safe(self.root, path) or not path.is_file():
            raise Conflict('工作区清单缺失或路径无效，请通过 XC Save 重新打开备份')
        return path.read_bytes()

    def load(self):
        self.header = self.manifest()
        try:
            manifest = json.loads(self.header.decode('utf-8-sig'))
        except ValueError as e:
            raise Conflict('工作区清单损坏，请通过 XC Save 重新打开备份') from e
        if not isinstance(manifest, dict) or not isinstance(manifest.get('images'), list):
            raise Conflict('工作区清单缺少有效的镜像列表')
        if not self.wid or manifest.get('id') != self.wid:
            raise Conflict('工作区 ID 不匹配')
        seen = set()
        other_game = matched = False
        for row in manifest['images']:
            if not isinstance(row, dict):
                raise Conflict('工作区镜像信息无效')
            image, leaf = row.get('prefix'), row.get('leaf')
            if (not isinstance(image, str) or not re.fullmatch(r'image-[0-9]{3,}', image)
                    or not isinstance(leaf, str) or not leaf or leaf.endswith(('.', ' '))
                    or re.search(r'[\\/:*?"<>|\x00-\x1f]', leaf)):
                raise Conflict('工作区镜像路径无效')
            folder = self.root / image / leaf
            if folder in seen:
                raise Conflict('工作区镜像路径重复')
            seen.add(folder)
            title = str(row.get('titleId') or '').strip().upper()
            if title and title not in TITLE_IDS:
                other_game = True
                continue
            if not safe(self.root, folder) or not folder.is_dir():
                self.issues.append(f'{image} · 找不到可用的镜像目录，请检查备份是否已完整导入')
                continue
            meta = metadata(self.root, folder)
            sfo_title = str(meta.get('TITLE_ID') or '').strip().upper()
            if sfo_title and sfo_title not in TITLE_IDS:
                other_game = True
                continue
            if not title and not sfo_title:
                self.issues.append(f'{image} · 缺少游戏 ID，无法确认是 GTA VI 存档')
                continue
            if title and sfo_title and title != sfo_title:
                self.issues.append(f'{image} · 清单和存档的游戏 ID 不一致')
                continue
            matched = True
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
        if not self.slots and not self.issues:
            if other_game and not matched:
                self.issues.append('游戏不匹配，请选择受支持的 PS5 版 GTA VI 备份')
            else:
                self.issues.append('备份中未找到剧情存档槽，请检查是否只有系统数据')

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
