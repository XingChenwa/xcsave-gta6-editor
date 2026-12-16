# Synthetic garage adapted from Save Garage by NotHGM, GPL v3 + NOTICE.
import json, struct, zlib
import garage, money, featurelib as fl
from fixture import container
def code_section(sec_hash, payload):
    """A code-block section {"$0x7a47cb05": {"$0x<hash>": payload}} as compact JSON bytes."""
    return json.dumps({fl.CODE: {fl.key(sec_hash): payload}}, separators=(',', ':')).encode()
M32 = 0xffffffff


def record(plate=b'EN4  76T', street=False, words=(0x11111111, 0x22222222), end=0x00a10000, spec='chavosxs'):
    """A vehicle record in the game's layout: header, the parts words, the plate TLV alone (the garage form) or tags 2-9
    (the street form, tags 3, 4 and 5 flagged as the game writes them), and the end marker."""
    body = bytearray(42 + 4 * len(words))
    struct.pack_into('<IIII', body, 4, 0, 10, 1, garage.J(spec + '_base_spec'))
    struct.pack_into('<I', body, 20, garage.J(spec))
    struct.pack_into('<HHHH', body, 24, 0x1234, 1, 0, 4 * len(words) + 4)
    struct.pack_into('<H', body, 38, len(words))
    for i, w in enumerate(words):
        struct.pack_into('<I', body, 42 + 4 * i, w)
    tags = [(7, plate)] if not street else [(t, plate if t == 7 else bytes(4 * t)) for t in range(2, 10)]
    for t, data in tags:
        body += struct.pack('<III', t, len(data), int(t in (3, 4, 5))) + data
    body += struct.pack('<III', M32, end, 0)
    struct.pack_into('<I', body, 0, len(body))
    return bytes(body)


def section(recs):
    """A Vehicles section (7e56d644) holding these records, compact as the game writes it."""
    rows = [{garage.K_REC_ID: rid, garage.K_REC_VER: 1, garage.K_REC_CRC: crc, garage.K_REC_BYTES: {'$content': 'char_array', '$data': list(raw)}}
            for rid, crc, raw in recs]
    return code_section(garage.SEC_VEH, {garage.K_RECORDS: rows})
M32 = 0xffffffff
PREFIX = 0x1122334400000000


def _col(content, vals):
    return {'$content': content, '$data': list(vals)}


def _make_garage_save(cars_spec):
    """Build a minimal synthetic JSAV save with one 3-spot garage holding cars_spec.

    Each entry in cars_spec is a dict:
      model: str (e.g. 'chavosxs')
      spot: int (0..2)
      key: int (SaveKey / record id)
      plate: bytes (8 bytes, default b'EN4  76T')
      street: bool (default False)
      words: tuple of u32 (default (0x11111111, 0x22222222))
      kids: list of (slot_hash, item_hash) direct children under the vehicle
      signed_crc: bool (write CRC as signed int32)
    """
    # Pick one 2-spot garage and one 1-spot garage from garagedata.PROPERTIES (3 spots total)
    prop2 = next(p for p in garage.PROPERTIES.values()
                 if p['kind'] == 'garage' and len(p['containers']) == 1 and p['containers'][0][3] == garage.J('garage_02'))
    prop1 = next(p for p in garage.PROPERTIES.values()
                 if p['kind'] == 'garage' and len(p['containers']) == 1 and p['containers'][0][3] == garage.J('garage_01'))

    main_rows = []
    veh_rows = []
    parents = []
    items = []

    def p_idx(pg):
        if pg not in parents:
            parents.append(pg)
        return parents.index(pg)

    def add_main(guid, pg, item, slot, qty=1, eq=False):
        idx = len(main_rows)
        main_rows.append((guid, p_idx(pg), item & M32, slot & M32, qty, eq))
        items.append((idx << 4) | 1)

    def add_veh(guid, pg, item, slot, park, serial, key, bits, pid):
        idx = len(veh_rows)
        veh_rows.append((guid, p_idx(pg), item & M32, slot & M32, 1, False,
                         0, garage._s32(park), garage._s32(serial), 0, 0, garage._s32(key),
                         bits, 0, garage._s32(pid), 0, 0, True, 0))
        items.append((idx << 4) | 2)

    g_root = PREFIX | 1
    g_prop_store = PREFIX | 2
    g_impound = PREFIX | 3
    g_excl = PREFIX | 4

    add_main(g_root, g_root, garage.J('character'), garage.J('slotid_root'))
    add_main(g_prop_store, g_root, garage.PROPERTY_STORAGE, garage.J('slotid_storage'))
    add_main(g_impound, g_root, garage.IMPOUND_STORAGE, garage.J('slotid_storage'))
    add_main(g_excl, g_root, garage.EXCLUSIVE, garage.J('slotid_storage'))

    def mount_prop(p, base):
        ci, cs, co, gi, go = p['containers'][0]
        gp_id, gc_id, gg_id = PREFIX | base, PREFIX | (base + co), PREFIX | (base + go)
        add_main(gp_id, g_prop_store, p['id'], garage.S_PROPERTY)
        add_main(gc_id, gp_id, ci, cs)
        add_main(gg_id, gc_id, gi, garage.S_GARAGE)
        return gg_id, p['id']

    g_gar2, pid2 = mount_prop(prop2, 10)
    g_gar1, pid1 = mount_prop(prop1, 20)
    spot_map = {0: (g_gar2, pid2, 0), 1: (g_gar2, pid2, 1), 2: (g_gar1, pid1, 0)}

    recs = []
    next_g = 100
    for i, c in enumerate(cars_spec):
        m = next(x for x in garage.MODELS.values() if x['name'] == c['model'])
        vg = PREFIX | next_g
        next_g += 1
        gar_guid, pid, k_spot = spot_map[c['spot']]
        spot_h = garage.SPOT[k_spot]
        key = c['key']
        add_veh(vg, gar_guid, m['item'], spot_h, spot_h, 0x5000 + i, key, garage.PARKED_BITS if key else 0, pid)
        for sl, it in c.get('kids', ()):
            kg = PREFIX | next_g
            next_g += 1
            add_main(kg, vg, it, sl, qty=1, eq=False)
        if key:
            raw = record(plate=c.get('plate', b'EN4  76T'), street=c.get('street', False),
                            words=c.get('words', (0x11111111, 0x22222222)), spec=c['model'])
            crc = zlib.crc32(raw) & M32
            if c.get('signed_crc'):
                crc = garage._s32(crc)
            recs.append((key, crc, raw))

    main_obj = {
        garage.G: _col('int64_array', [r[0] for r in main_rows]),
        garage.P: _col('int_array', [r[1] for r in main_rows]),
        garage.I: _col('uint_array', [r[2] for r in main_rows]),
        garage.S: _col('uint_array', [r[3] for r in main_rows]),
        garage.Q: _col('int_array', [r[4] for r in main_rows]),
        garage.F: [r[5] for r in main_rows],
    }
    veh_types = ('int64_array', 'int_array', 'uint_array', 'uint_array', 'int_array', None,
                 'int_array', 'int_array', 'int_array', 'int_array', 'int_array', 'int_array',
                 'uint_array', 'int_array', 'int_array', 'int_array', 'int_array', None, 'int_array')
    veh_obj = {}
    for ci, col_key in enumerate(garage.VEH_COLUMNS):
        vals = [r[ci] for r in veh_rows]
        veh_obj[col_key] = vals if veh_types[ci] is None else _col(veh_types[ci], vals)

    empty_sub = {k: ([] if k == garage.F else _col('int_array', [])) for k in garage.MAIN_COLUMNS}
    inv0 = {
        garage.K_INV_ID: garage.LUCIA,
        money.K_MAIN: main_obj,
        garage.K_VEH: veh_obj,
        money.K_SUBLISTS[1]: dict(empty_sub),
        money.K_SUBLISTS[2]: dict(empty_sub),
        money.K_SUBLISTS[3]: dict(empty_sub),
        money.K_ITEMS: _col('int_array', items),
        money.K_PARENTS: _col('int64_array', parents),
    }

    return [(money.SEC_INV,code_section(money.SEC_INV,{garage.K_INVS:[inv0]})),(garage.SEC_VEH,section(recs))]

def sample():
    import fixture
    ents,secs,*_=money._load(fixture.sample())
    extra=[(e[0],s) for e,s in zip(ents,secs) if e[0]!=money.SEC_INV]
    return container(_make_garage_save([dict(model='chavosxs',spot=0,key=0x2001)])+extra)
