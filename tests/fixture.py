# Based on Save Garage by NotHGM, GPL v3 + NOTICE. Synthetic fixture only.
import json, struct
import money as M

def container(sections):
    """JSAV bytes from [(section hash, section text)], in that order, padded to 16 bytes."""
    head = bytearray(b'JSAV' + struct.pack('<III', 3, len(sections), 0) + b'\0' * (20 * len(sections)))
    entries = []
    for h, text in sections:
        entries.append([h, 1, 0, len(head), len(text)])
        head += text
    out = bytearray(head)
    for i, e in enumerate(entries):
        struct.pack_into('<IIIII', out, 16 + 20 * i, *e)
    out += b'\0' * ((-len(out)) % 16)
    return bytes(out)

def col(kind, vals):
    return {'$content': kind, '$data': list(vals)}


def inventory(cash, bank=None):
    """One protagonist: a wallet's cash row, and a checking account with one money row when bank is given."""
    rows = [(100, 0, M.joaat('sp_player'), M.joaat('slotid_none'), 1)]
    parents = [100]
    if bank is not None:
        box, slot, _ = M.CHECKING_BOXES[1]                  # the 85,000 box
        rows += [(101, 0, M.joaat('bank_checking'), M.joaat('slotid_banks'), 1), (102, 1, box, M.BOX_SLOT, 1),
                 (200, 2, M.MONEY_CAT, slot, bank)]
        parents += [101, 102]
    rows.append((201, 0, M.MONEY_CAT, M.CASH_SLOT, cash))
    return {M.K_MAIN: {M.K_GUID: col('int64_array', [r[0] for r in rows]), M.K_PARENT: col('int_array', [r[1] for r in rows]),
                       M.K_ITEM: col('int_array', [r[2] for r in rows]), M.K_SLOT: col('int_array', [r[3] for r in rows]),
                       M.K_QTY: col('int64_array', [r[4] for r in rows]), M.K_FLAG: [False] * len(rows)},
            M.K_ITEMS: col('int_array', [(k << 4) | 1 for k in range(len(rows))]), M.K_PARENTS: col('int64_array', parents)}


def save(cash, banks=(None, None), stats=(), names=None, rows=None):
    """cash: (Lucia's, Jason's) wallet; stats: [(base index, owner, value)] in the int64 group, in that order, or with
    rows (a number of rows) [(row, base index, owner, value)], the other rows empty; names: the base-name table, or None
    for a save without one."""
    invs = [inventory(c, b) for c, b in zip(cash, banks)]
    inv_txt = json.dumps({'$0x7a47cb05': {'$0xd3f59a5e': {'$0x789bdd41': invs}}}, separators=(',', ':')).encode()
    if rows is not None:
        table = [(0, 0, 0)] * rows
        for r, base, owner, value in stats:
            table[r] = (base, owner, value)
        stats = table
    group = {'$0x92f37a48': col('int_array', [s[0] for s in stats]), '$0x4d20ff5b': col('int_array', [0] * len(stats)),
             '$0x46be9d78': col('int_array', [s[1] for s in stats]), '$0x450ce2f0': col('int64_array', [s[2] for s in stats])}
    root = {'$0x97232209': group}
    if names is not None:
        root.update({M.K_STAT_NAMES: list(names), '$0x592f1d24': [0], '$0xe93457ea': [0, M.joaat('charlucia'), M.joaat('charjason')]})
    st_txt = json.dumps({'$0x7a47cb05': {'$0x0635cbd9': root}}, separators=(',', ':')).encode()
    return container([(M.SEC_INV, inv_txt), (M.SEC_STAT, st_txt)])
def item(b, inv, kind):
    return next(x for x in M.scan(b)['items'] if x['inv']==inv and x['kind']==kind)

def change(b, inv, kind, value, **kw):
    x = item(b, inv, kind)
    return dict({'inv': inv, 'idx': x['idx'], 'value': x['value'], 'newValue': value}, **kw)


CASH, BANK, BOTH = M.STAT_CASH, M.STAT_CHECKING, M.STAT_CASH_PLUS_CHECKING

def sample():
    import world as w
    names = [M.joaat('stat_%d' % i) for i in range(300)]
    for index, name in [(BANK,'moneyownednowbank'),(CASH,'moneyownednowpocket'),(BOTH,'moneyownednow')]:
        names[index] = M.joaat(name)
    b = save((5000,100), banks=(10000,None), names=names,
             stats=[(BANK,1,10000),(CASH,1,5000),(BOTH,1,15000),(9,1,37)])
    ents, secs, *_ = M._load(b)
    sections = [(e[0], sec) for e,sec in zip(ents,secs)]
    clock = dict(zip(w.K.values(), [13,15,0,7,8,2026]))
    for key, obj in [(w.SIMPLE,clock),(w.PERSIST,clock),(w.PED,{w.HEALTH:90.0}),(w.LOOKS,{w.OUTFITS:{}})]:
        sections.append((key,json.dumps({w.CODE:{'$0x%08x'%key:obj}},separators=(',',':')).encode()))
    spawn = {w.SCRIPT:{'$0x%08x'%w.SPAWN:{'$0x45a134ec':{w.SPAWN_DATA:{w.LAST_TIME:1788786900}}}}}
    sections.append((w.SPAWN,json.dumps(spawn,separators=(',',':')).encode()))
    return container(sections)

def write_sfo(folder, title='PPSA01547'):
    path = folder/'sce_sys'/'param.sfo'
    path.parent.mkdir(exist_ok=True)
    value = title.encode('ascii')+b'\0'
    path.write_bytes(struct.pack('<4sIIII', b'\0PSF', 0x101, 36, 48, 1)
                     + struct.pack('<HHIII', 0, 0x204, len(value), len(value), 0)
                     + b'TITLE_ID\0\0\0\0' + value)
    return path


def setup(root):
    root.mkdir(exist_ok=True,parents=True)
    images=[]
    for i, (leaf,name) in enumerate([('sdimg_SAVEDATASARC0000','SARC0000'),('sdimg_sce_sdmemory','memory.dat')]):
        folder = root/f'image-{i:03}'/leaf
        folder.mkdir(exist_ok=True,parents=True)
        (folder/name).write_bytes(sample())
        write_sfo(folder)
        (folder/'chives.dat').write_bytes(b'untouched')
        images.append(dict(prefix=folder.parent.name,leaf=leaf,titleId='PPSA01547'))
    import car
    leaf='sdimg_SAVEDATASARC0001'
    folder=root/'image-002'/leaf
    folder.mkdir(exist_ok=True, parents=True)
    (folder/'SARC0001').write_bytes(car.sample())
    write_sfo(folder)
    images.append(dict(prefix='image-002',leaf=leaf,titleId='PPSA01547'))
    (root/'workspace.json').write_text(json.dumps(dict(id='smoke', images=images)))

