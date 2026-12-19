# Adapted from Save Garage test_outfits by NotHGM. GPL v3 + NOTICE.
import guns,items,outfits as O,money as M,compendium
import car as synth
import fixture

J = M.joaat
HIGH = 0x5eed0002                                                  # the console's high 32 bits
SP = (HIGH << 32) | 1
WEAR = '$0x9dac6294'
OUTFIT = 0xcbe62f7c                                                # the game's "Outfit" label, as it names a player's own
OWN = ['49b92d9f', 'ae5dbc02']                                     # two catalogue garments of Lucia's (her own outfit's)
EMPTY_REST = {'$0x6a7e136d': {'$data': '0x9d26590d'}, '$0x8272bc03': {'$data': '0x9d26590d'}, '$0x5e8a4ee1': [],
              '$0x65be54f8': True, '$0x80f2b967': [], '$0xcabbe057': [], '$0x86a96822': {}, '$0xfb82c1d0': 1, '$0x3d5b2169': {}}


def col(kind, vals):
    return {'$content': kind, '$data': vals} if vals else {'$content': kind}


def signed(g):
    return g - (1 << 64) if g >= 1 << 63 else g


def inventory(who, owned=()):
    """One character's inventory: sp_player, the character's row (list 5), its weapon container, the wardrobe container
    and one wardrobe-list row under it per owned garment (8 hex digits, catalogue items or the shop's vest)."""
    n = 0 if who == 'lucia' else 1
    root, base = (HIGH << 32) | (10 + n), 100 + 50 * n
    wardrobe = (HIGH << 32) | (base + 2)
    parents = [SP, root] + ([wardrobe] if owned else [])
    main = [(SP, 0, J('sp_player'), J('slotid_none'), 1), ((HIGH << 32) | base, 1, J('weapon_container'), J('slotid_weapon_container'), 1),
            (wardrobe, 1, J('wardrobe'), J('slotid_wardrobe'), 1)]
    # a garment the catalogue doesn't offer is the shop's Body Armor vest (outfits.OWNED_ONLY), at the vest's wardrobe slot
    wear = [((HIGH << 32) | (base + 10 + k), 2, int(g, 16),
             int(items.ITEMS[int(g, 16)]['s'], 16) if int(g, 16) in items.ITEMS else items.VEST_WORN_SLOT, 1) for k, g in enumerate(owned)]
    chars = [(root, 0, J('character'), J('slotid_character_%d' % n), 1)]

    def lst(rows, extra=()):
        out = {M.K_GUID: col('int64_array', [signed(r[0]) for r in rows]), M.K_PARENT: col('int_array', [r[1] for r in rows]),
               M.K_ITEM: col('int_array', [r[2] for r in rows]), M.K_SLOT: col('int_array', [r[3] for r in rows]),
               M.K_QTY: col('int64_array', [r[4] for r in rows]), M.K_FLAG: [False] * len(rows)}
        for k in extra:
            out[k] = col('int_array', [0] * len(rows)) if k not in guns.BOOL_COLUMNS else [False] * len(rows)
        return out
    entries = [(k << 4) | 1 for k in range(len(main))] + [(k << 4) | 4 for k in range(len(wear))] + [5]
    return {guns.K_INV_ID: guns.INVENTORY_ID[who] - (1 << 32), M.K_MAIN: lst(main), M.K_SUBLISTS[0]: lst([]),
            M.K_SUBLISTS[1]: lst([], guns.WEAPON_COLUMNS[6:]), M.K_SUBLISTS[2]: lst(wear, (WEAR,)), M.K_SUBLISTS[3]: lst(chars),
            M.K_ITEMS: col('int_array', entries), M.K_PARENTS: col('int64_array', [signed(p) for p in parents]), guns.K_HISTORY: []}


def record(slot, kits=(), label=0, flag=0):
    return {'$key': '0x%08x' % slot, '$0xfb5bb20d': [{'$0x65121749': {'$data': '0x%08x' % g}, '$0x3eaddcd7': {'$data': '0x%08x' % s}}
                                                    for g, s in kits],
            '$0x890aca98': [], '$0xce95106e': {'$data': '0x%08x' % label}, '$0xd690d968': flag}


def appearance(lucia=None, jason=None, entries=None):
    """PlayerAppearance: both characters' 31 records, empty but for {slot: (kits, label, flag)}; a game slot holds a kit."""
    def entry(h, over):
        recs = []
        for slot in O.SLOTS:
            kits, label, flag = (over or {}).get(slot, (((0x239be3cc, 0x44e21c90),) if slot == 0x1116fccb else (), 0, 0))
            recs.append(record(slot, kits, label, flag))
        return {'$key': '0x%08x' % h, '$0x05d6ce7c': recs, **EMPTY_REST}
    ents = entries if entries is not None else [entry(0x072b3ff4, jason), entry(0xd058819f, lucia)]
    return synth.code_section(O.SEC, {'$0x32fe6867': ents})


def save(lucia=None, jason=None, lucia_owned=(), jason_owned=(), app=None):
    """The container: the inventories, stats (an int64 row too, as copy-edits' money.scan reads that group), the compendium
    (its weapons list, empty: items.apply looks there for the guns it adds) and PlayerAppearance."""
    invs = [inventory('lucia', lucia_owned), inventory('jason', jason_owned)]
    inv_txt = synth.code_section(M.SEC_INV, {guns.K_INVS: invs, '$0x3521b964': 1})
    stats = M._load(fixture.sample())[1][1]
    comp = synth.code_section(compendium.SEC, {compendium.K_LIST: [{compendium.K_TYPE: compendium.T_WEAPONS,
                                                                    compendium.K_NAMES: {'$content': 'int_array'},
                                                                    compendium.K_FLAGS: {'$content': 'int_array'}}]})
    return synth.container([(M.SEC_INV, inv_txt), (M.SEC_STAT, stats), (compendium.SEC, comp),
                            (O.SEC, app if app is not None else appearance(lucia, jason))])

def add(root):
    import json
    m=root/'workspace.json'
    doc=json.loads(m.read_text())
    leaf='sdimg_SAVEDATASARC0002'
    folder=root/'image-003'/leaf
    folder.mkdir(exist_ok=True,parents=True)
    import charlooks
    def own(who):
        kits = [(int(key,16),0x44e21c90) for group in ('face','hair','body')
                for key in charlooks.OWN_LOOK[who][group]]
        return {0x3db5f65a: (kits,0,0)}
    (folder/'SARC0002').write_bytes(save(own('lucia'),own('jason')))
    fixture.write_sfo(folder)
    doc['images'].append(dict(prefix='image-003',leaf=leaf,titleId='PPSA01547'))
    m.write_text(json.dumps(doc))
