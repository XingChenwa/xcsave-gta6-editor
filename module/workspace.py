"""XC Save workspace adapter. All mutations go through commit()."""
from hashlib import sha256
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


def sfo_bytes(root, folder):
    path = folder / 'sce_sys' / 'param.sfo'
    if not safe(root, path):
        raise ValueError('路径异常')
    if not path.is_file():
        raise ValueError('缺少文件，请重新导入该镜像')
    with path.open('rb') as f:
        data = f.read((1 << 20) + 1)
    if not data:
        raise ValueError('文件为空，请重新导入该镜像')
    if len(data) > 1 << 20:
        raise ValueError('文件过大')
    return data


def metadata(data, title):
    """Parse only this image's PSF. Never substitute metadata from another image."""
    invalid = '文件损坏或格式不支持'
    if len(data) < 20:
        raise ValueError(invalid)
    magic, _, keys, values, count = struct.unpack_from('<4sIIII', data)
    if (magic != b'\0PSF' or not 1 <= count <= 512
            or not 20 + 16*count <= keys < values < len(data)):
        raise ValueError(invalid)
    info = {}
    for i in range(count):
        key, fmt, size, capacity, pos = struct.unpack_from('<HHIII', data, 20+16*i)
        start = keys + key
        end = data.find(b'\0', start, values)
        if end <= start or size > capacity or values + pos + size > len(data):
            raise ValueError(invalid)
        name = data[start:end]
        if name not in (b'TITLE_ID', b'SUBTITLE', b'PARAMS'):
            continue
        if name in info:
            raise ValueError(invalid)
        raw = data[values+pos:values+pos+size]
        if name == b'PARAMS':
            info[name] = raw
        elif fmt == 0x204:
            info[name] = raw.rstrip(b'\0').decode('utf8','replace')
    actual = info.get(b'TITLE_ID','').strip().upper()
    if not actual:
        raise ValueError('无法读取游戏 ID')
    if actual != title:
        raise ValueError('游戏 ID 与工作区清单不一致')
    return info.get(b'SUBTITLE'), savetimes.from_params(info.get(b'PARAMS'))


class InvalidSave(ValueError):
    pass


def parse(data):
    if data[:4] != b'JSAV':
        raise InvalidSave('格式不支持，请先导入已解密的 JSAV 剧情存档')
    if not 16 <= len(data) <= MAX_SIZE:
        raise InvalidSave('存档文件长度异常，文件可能损坏')
    n = sum(struct.unpack_from('<II', data, 8))
    end = 16 + 20*n
    if not 1 <= n <= 8192 or end > len(data):
        raise InvalidSave('存档目录无效，文件可能损坏')
    for i in range(n):
        pos, size = struct.unpack_from('<II', data, 28+i*20)
        if pos < end or pos + size > len(data):
            raise InvalidSave('存档分区越界，文件可能损坏')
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
        self.scope = None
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
        # XC Save 0.1.5 omits this field. The number of images never implies a scope.
        scope = manifest.get('decryptScope')
        self.scope = scope if scope in ('slot', 'game', 'all') else None
        seen = set()
        other_game = matched = False
        for row in manifest['images']:
            if not isinstance(row, dict):
                raise Conflict('工作区镜像信息无效')
            title = str(row.get('titleId') or '').strip().upper()
            if title and title not in TITLE_IDS:
                other_game = True
                continue
            image, leaf = row.get('prefix'), row.get('leaf')
            if (not isinstance(image, str) or not re.fullmatch(r'image-[0-9]{3,}', image)
                    or not isinstance(leaf, str) or not leaf or leaf.endswith(('.', ' '))
                    or re.search(r'[\\/:*?"<>|\x00-\x1f]', leaf)):
                raise Conflict('工作区镜像路径无效')
            folder = self.root / image / leaf
            if folder in seen:
                raise Conflict('工作区镜像路径重复')
            seen.add(folder)
            if not title:
                self.issues.append(f'{image} · 清单缺少游戏 ID，无法确认是 GTA VI 存档')
                continue
            matched = True
            try:
                if not safe(self.root, folder) or not folder.is_dir():
                    self.issues.append(f'{image} · 找不到可用的镜像目录，请检查备份是否已完整导入')
                    continue
                self.load_image(folder, title)
            except OSError:
                self.issues.append(f'{image} · 无法读取镜像目录，请检查文件权限')
        if not self.slots and not self.issues:
            if other_game and not matched:
                self.issues.append('游戏不匹配，请选择受支持的 PS5 版 GTA VI 备份')
            else:
                self.issues.append('备份中未找到剧情存档槽，请检查是否只有系统数据')

    def load_image(self, folder, title):
        image = folder.parent.name
        try:
            sfo = sfo_bytes(self.root, folder)
            subtitle, saved_at = metadata(sfo, title)
        except (OSError, ValueError) as e:
            reason = '读取失败，请检查文件权限' if isinstance(e, OSError) else str(e)
            self.issues.append(f'{image} / sce_sys/param.sfo · {reason}')
            return
        fingerprint = sha256(sfo).digest()
        # GTA VI stores manual and automatic JSAV files at the root of the image.
        files = [p for p in sorted(folder.iterdir()) if re.fullmatch(r'SARC[0-9]+|memory\.dat', p.name, re.I)]
        if not files:
            self.issues.append(f'{image} · 未找到 SARC 或 memory.dat，可能只有系统数据或不支持的存档')
        for f in files:
            try:
                if not safe(self.root, f) or not f.is_file() or f.stat().st_nlink != 1:
                    raise InvalidSave('不是独立的常规存档文件')
                if f.stat().st_size > MAX_SIZE:
                    raise InvalidSave('文件过大')
                data = f.read_bytes()
                info = parse(data)
            except Exception as e:
                reason = '文件读取失败' if isinstance(e, OSError) else '无法解析剧情进度，文件可能损坏'
                self.issues.append(f'{image} / {f.name} · {str(e) if isinstance(e, InvalidSave) else reason}')
                continue
            auto = f.name.lower() == 'memory.dat'
            name = savedit.AUTOSAVE_FILE if auto else 'sdimg_SAVEDATA' + f.name.upper()
            if editor.slot_by_file(name):
                name = image + '/' + folder.name + '/' + name
            self.slots.append(dict(info, file=name, inner=f.name, subtitle=f'{subtitle or f.name} · {image}',
                savedAt=saved_at, sizeLimit=savedit.AUTOSAVE_MAX if auto else None,
                modified=False, applied=None, changes=[], _bytes=data, _path=f, _sfo=fingerprint))

    def public(self):
        return dict(selectionId=self.version, decryptScope=self.scope, issues=self.issues, hasSession=bool(self.slots),
                    slots=[{k:v for k,v in s.items() if not k.startswith('_')} for s in self.slots],
                    localEdit=True, teleport=True, version=editor.VERSION, itemMax=5492, itemHeadroom=300)

    def verify(self, slot):
        p = slot['_path']
        try:
            if self.manifest() != self.header or not safe(self.root,p) or not p.is_file():
                raise Conflict('工作区已变动，请停止并重新打开模块。')
            if sha256(sfo_bytes(self.root, p.parent)).digest() != slot['_sfo']:
                raise Conflict('该镜像的 sce_sys/param.sfo 已变动，请重新打开备份。')
            st = p.stat()
            if st.st_nlink != 1 or st.st_size != slot['size'] or p.read_bytes() != slot['_bytes']:
                raise Conflict('存档已被其他程序改动，请停止并重新打开模块。')
        except Conflict:
            raise
        except (OSError, ValueError) as e:
            raise Conflict('无法复核工作区、同槽 sce_sys/param.sfo 或存档文件，已取消写入。') from e

    def commit(self, body):
        if body.get('selectionId') != self.version:
            raise Conflict('页面已过期，请重新打开模块。')
        items = body.get('items')
        if not isinstance(items, list) or not items or len(items) > len(self.slots):
            raise ValueError('修改列表无效')
        prepared = {}
        for item in items:
            name = item['slot']
            slot = next((s for s in self.slots if s['file'] == name), None)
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
