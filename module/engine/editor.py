# Save Garage - Copyright (C) 2026 CoreyLyu76 (gta6-save-editor) and NotHGM - GNU GPL v3; NotHGM's parts also carry
# Modified for XC Save, 2026-12-23. Editor functions only.
import json, math, re, threading
from pathlib import Path
from urllib.parse import parse_qs
import money, savedit
DATA = None
def scrub(msg):
    return msg

VERSION = "1.68.0"
UI = Path(__file__).resolve().parents[1] / 'ui'
STATE = {'session': True, 'slots': []}
CACHE = {}
LOCK = threading.RLock()

def slot_by_file(name):
    return next((s for s in STATE['slots'] if s['file'] == name), None)

def slot_bytes(slot):
    return slot['_bytes']

def is_ps5_session():
    return True

def mm_base_words(slot):
    return {}

WORLD_KEYS = ('time', 'health', 'armour', 'lucia', 'jason', 'relationship', 'relationshipForce', 'levels', 'growth',
              'fog', 'radio', 'contacts', 'news') + (('teleport',) if savedit.TELEPORT else ())
class Fail(Exception):
    """part and field: for save_bad_request, the part of the edit that was refused and what in it (savedit.named), which
    the page's message names. slot: the save a refusal is about (save_autosave_too_big: always the Autosave), in the job's
    error, so the page can say which save it was when another one is open (1.51.0: "I'm not editing my autosave")."""
    def __init__(self, code, detail='', part=None, field=None, slot=None, info=None):
        super().__init__(code); self.code, self.detail, self.part, self.field, self.slot = code, detail, part, field, slot
        self.info = info or {}                  # more for the page, in the job's error as it is (disk_full: 'free', 'need')

def build_preset_store():
    """The Garage's build presets (buildpreset.py, 1.60.0), kept in the data folder, never in a save."""
    import buildpreset
    return buildpreset.Store(DATA)


def build_presets_list():
    """GET /api/garage/buildpresets: {presets (newest first), kinds, experimental, tested, note}."""
    import buildpreset
    return {'presets': build_preset_store().all(), 'kinds': list(buildpreset.KINDS), 'experimental': True,
            'tested': False, 'note': buildpreset.NOTE}


def build_presets_post(path, body):
    """BUILD PRESETS (buildpreset.py, 1.60.0). /api/garage/buildpresets: {"action": "save", "file", "key", "name",
    "pending"} keeps a new preset taken from a car of that save; {"action": "delete" | "rename", "id", "name"}. Answers
    build_presets_list() (with "saved" and "left" after a save). /api/garage/buildpreset-preview: {"file", "id" (a kept
    preset), "keys", "kinds"}: buildpreset.plan with its trial run on the save (nothing written). A refusal is
    {"refused": code, "detail"}, as the share codes have it."""
    import buildpreset
    import featurelib as _fl
    if not isinstance(body, dict):
        raise Fail('bad_request')
    store = build_preset_store()
    try:
        if path == '/api/garage/buildpreset-preview':
            slot = slot_by_file(body.get('file') or '') if STATE['session'] else None
            if not slot:
                raise Fail('bad_slot')
            p = store.get(body.get('id'))
            if p is None:
                raise _fl.FeatureError('preset_gone')
            return buildpreset.plan(slot_bytes(slot), p, body.get('keys'), body.get('kinds'))
        act = body.get('action')
        if act == 'save':
            slot = slot_by_file(body.get('file') or '') if STATE['session'] else None
            if not slot:
                raise Fail('bad_slot')
            got = buildpreset.take(slot_bytes(slot), body.get('key'), body.get('name'), body.get('pending'))
            try:
                store.put(got['preset'])
            except OSError as e:                 # the data folder can't be written
                raise _fl.FeatureError('preset_not_kept', repr(e)[:200])
            return dict(build_presets_list(), saved=got['preset'], left=got['left'])
        if act in ('delete', 'rename'):
            pid = body.get('id')
            if not isinstance(pid, str) or not buildpreset.ID.fullmatch(pid):
                raise _fl.FeatureError('bad_request')
            try:
                store.drop(pid) if act == 'delete' else store.rename(pid, body.get('name'))
            except OSError as e:
                raise _fl.FeatureError('preset_not_kept', repr(e)[:200])
            return build_presets_list()
        raise _fl.FeatureError('bad_request')
    except _fl.FeatureError as e:
        return {'refused': str(e), 'detail': getattr(e, 'detail', None)}


def ready_slots():
    """The saves of the open download that are decrypted and can be read (all of them, but for one being decrypted on
    demand)."""
    return [s for s in STATE['slots'] if not s.get('decrypt')]



CACHE_BUILDING = {}                             # key -> the lock its one build holds (cached)
_MISSING = object()


def cached(key, fn):
    """fn() for this session, built once: the page asks for the same data from several places at once (four GET
    /api/items when Wardrobe and gear opened, each building it, 1.53.0), so a second request for a key being built
    waits for that build instead of starting its own."""
    k = (STATE['session'],) + key
    got = CACHE.get(k, _MISSING)
    if got is not _MISSING:
        return got
    with LOCK:
        building = CACHE_BUILDING.setdefault(k, threading.Lock())
    with building:
        try:
            got = CACHE.get(k, _MISSING)
            if got is _MISSING:
                got = CACHE[k] = fn()
        finally:
            with LOCK:
                CACHE_BUILDING.pop(k, None)
    return got


def completion_readers(b, parts=None):
    """(key, reader) for every part of the Completion tab. The checklist comes last: run in order with parts = the dict
    the results go into, it checks each line against the other parts' items (itemsAgree) without reading them again."""
    import compendium, discovery, challenges, gyms, activities, checklist, tasks, gangs, robberies, fencing, activities2, hoops, vehicles_compendium, socialposts, storyfixes, sidemissions, hideoutwatches, heistprep, shopintros, rangerewards, storyblock, encounters
    import collectibles2 as collectibles
    readers = [('stunts', lambda: savedit.stunts(savedit.section(b, money.SEC_STAT))), ('compendium', lambda: compendium.read(b)),
               ('discovery', lambda: discovery.read(b)), ('challenges', lambda: challenges.read(b)), ('gyms', lambda: gyms.read(b)),
               ('activities', lambda: activities.read(b)), ('tasks', lambda: tasks.read(b)),
               ('gangs', lambda: gangs.read(b)), ('robberies', lambda: robberies.read(b)), ('fencing', lambda: fencing.read(b)),
               ('activities2', lambda: activities2.read(b)), ('hoops', lambda: hoops.read(b)), ('vehicles', lambda: vehicles_compendium.read(b)),
               ('collectibles', lambda: collectibles.read(b)), ('missedEvents', lambda: socialposts.read(b)), ('storyFixes', lambda: storyfixes.read(b)),
               ('hideoutWatches', lambda: hideoutwatches.read(b)), ('heistPrep', lambda: heistprep.read(b)),
               ('shopIntros', lambda: shopintros.read(b)),
               ('rangeRewards', lambda: rangerewards.read(b)), ('storyBlock', lambda: storyblock.read(b)),
               ('encounters', lambda: encounters.read(b)),
               ('cheats', lambda: challenges.read_cheats(b))]
    if is_ps5_session():
        readers.append(('sidemissions', lambda: sidemissions.read(b)))
    readers.append(('checklist', lambda: checklist.read(b, parts=parts)))
    return readers


def progress_export(b):
    """Export progress (1.60.0, progexport.py): the Completion tab's parts read from b, as the export's document.
    Read only: b is never changed, and nothing is written anywhere."""
    import progexport
    parts = {}
    for key, fn in completion_readers(b, parts):
        try:
            parts[key] = fn()
        except Exception:                      # a part an early save can't show: the export leaves it out ('missing')
            parts[key] = None
    places = cached(('places', 'map'), lambda: progexport.load_places(UI / 'map' / 'places.json'))
    return progexport.build(b, parts, places, app_version=VERSION)


def completion_preview(slot, body):
    """The game's 100% checklist as it would be after these stat, gun, item, garage and Completion edits (guns, items and
    garage cars add to the compendium, which the checklist counts). Nothing is written."""
    import checklist
    c = body.get('completion') or {}
    if not isinstance(c, dict) or not isinstance(body.get('stats') or [], list) or not isinstance(body.get('guns') or {}, dict) \
            or not isinstance(body.get('items') or {}, dict) or not isinstance(body.get('garage') or {}, dict):
        raise ValueError('completion, guns, items and garage must be objects and stats a list')
    if c.get('sidemissions') and not is_ps5_session():
        return {'ok': False, 'failed': ['sidemissions'], 'detail': 'ps5_only'}
    edits = {'stats': body.get('stats') or [], 'completion': {k: c[k] for k in savedit.COMPLETION_KEYS if c.get(k)}}
    for part in ('guns', 'items', 'garage'):
        if body.get(part):
            edits[part] = body[part]
    for part in ('removeItems', 'removeClothing', 'slotsCleanup'):    # 1.57.1: the room they make counts for the adds
        if isinstance(body.get(part), dict) and body[part]:
            edits[part] = body[part]
    b = slot_bytes(slot)
    try:
        nb, _ = savedit.apply(b, edits)
    except Exception as e:                      # find which parts fail on their own, so the page can say which
        failed = []
        for k, v in edits['completion'].items():
            try:
                savedit.apply(b, {'completion': {k: v}})
            except Exception:
                failed.append(k)
        rooms = {k: edits[k] for k in ('removeItems', 'removeClothing', 'slotsCleanup') if k in edits}
        for part in ('guns', 'items', 'garage'):
            if edits.get(part):
                try:
                    savedit.apply(b, dict(rooms, **{part: edits[part]}))
                except Exception:
                    failed.append(part)
        if edits['stats']:
            try:
                savedit.apply(b, {'stats': edits['stats']})
            except Exception:
                failed.append('stats')
        # its repr, then its detail when it has one (item_limit's says who has how many: money.item_detail)
        more = getattr(e, 'detail', None)
        if more and str(e) == 'item_limit':
            more = item_limit_groups(b, more)          # 1.61.0: with what takes the slots (clothing, guns)
        return {'ok': False, 'failed': failed, 'detail': (repr(e)[:200] + (' %s' % more if more else ''))[:300]}
    r = checklist.read(nb, items=False)
    return {'ok': True, 'overall': r['overall'],
            'lines': [{'key': l['key'], 'value': l.get('value'), 'of': l.get('of'), 'percent': l.get('percent'), 'done': l.get('done')} for l in r['lines']]}


def slot_featured(slot):
    return cached(('featured', slot['file']), lambda: savedit.featured(savedit.section(slot_bytes(slot), money.SEC_STAT)))


def varying_keys():
    """Stat keys whose value differs between the slots of this download (a sign the game actually uses them)."""
    slots = ready_slots()                       # the ones decrypted so far (1.56.0): built again as more come

    def build():
        vals = {}
        for s in slots:
            groups, _ = savedit.stat_rows(savedit.section(slot_bytes(s), money.SEC_STAT))
            for g, G in groups.items():
                for r in range(len(G['value'])):
                    vals.setdefault((g, G['base'][r], G['qual'][r], G['owner'][r]), set()).add(json.dumps(G['value'][r]))
        return {k for k, v in vals.items() if len(v) > 1}
    return cached(('varies',) + tuple(x['file'] for x in slots), build)


def slot_weapons(slot):
    return cached(('weapons', slot['file']), lambda: savedit.weapons(savedit.section(slot_bytes(slot), money.SEC_INV)))


def slot_guns(slot):
    """The guns each character can be given (guns.py), or None with the reason when the save can't show them."""
    def build():
        import guns
        try:
            return guns.read(slot_bytes(slot)), None
        except Exception as e:                  # a save this can't read leaves the rest of the Ammo tab working
            return None, repr(e)[:200]
    return cached(('guns', slot['file']), build)


def slot_consumables(slot):
    """Each character's consumables and the most it carries (consumables.py), or None with the reason when the save
    can't show them, for the Ammo tab."""
    def build():
        import consumables
        try:
            return consumables.read(slot_bytes(slot)), None
        except Exception as e:                  # a save this can't read leaves the rest of the Ammo tab working
            return None, repr(e)[:200]
    return cached(('consumables', slot['file']), build)


def slot_missing_ammo(slot):
    """Ordinary ammo types each character doesn't carry yet (ammo.py, experimental), or None with the reason when the
    save can't show them, for the Ammo tab."""
    def build():
        import ammo as ammo_add
        try:
            return ammo_add.read(slot_bytes(slot)), None
        except Exception as e:                  # a save this can't read leaves the rest of the Ammo tab working
            return None, repr(e)[:200]
    return cached(('missingAmmo', slot['file']), build)


def slot_items(slot):
    """What each character has of the item catalogue (items.py), for the Wardrobe and gear section, and the saved outfits
    each can be given (outfits.py, its Saved outfits part: None with the reason in errors when this save can't show them)."""
    def build():
        import items
        b = slot_bytes(slot)
        out = items.read(b)
        out['sizeLimit'] = slot.get('sizeLimit')
        out['removable'] = items.removable_status(b)       # shop cosmetics (hair, make-up, tattoos, piercings) Remove takes out
        try:                                    # 1.52.0: why the salon may be stuck (Show details under the Remove button)
            out['salonReport'] = items.salon_report(b)
        except Exception:
            out['salonReport'] = {'problem': 'items_layout', 'characters': {}}
        try:                                    # owned garments Remove owned clothing can take out (removeclothes.py, issue #129)
            import removeclothes
            out['removableClothing'] = removeclothes.status(b)
        except Exception as e:                  # a save this can't read leaves the rest of the section working
            out['removableClothing'] = {'lucia': {'problem': 'items_layout'}, 'jason': {'problem': 'items_layout'}}
        try:                                    # 1.57.1: what takes each character's inventory slots, and the bank rows
            import invslots                     # the game never uses that Tools & hair can take out (invslots.py)
            out['slots'] = invslots.status(b)
        except Exception:                       # a save this can't read leaves the rest of the section working
            out['slots'] = {'lucia': {'problem': 'items_layout'}, 'jason': {'problem': 'items_layout'}}
        try:                                    # what each gun holds, for its Remove buttons and Reset (gungear.py, GitHub #199)
            import gungear
            out['gunGear'] = gungear.read(b)
        except Exception:                       # a save this can't read leaves the rest of the section working
            out['gunGear'] = {'lucia': {'problem': 'items_layout'}, 'jason': {'problem': 'items_layout'}}
        try:                                    # 1.58.0: what the story missions not finished yet still give or sell (storyblock.py)
            import storyblock
            out['storyBlock'] = storyblock.read(b)
        except Exception:                       # a save this can't read leaves the rest of the section working
            out['storyBlock'] = None
        import weaponunlocks
        out['variantStates'] = weaponunlocks.status(b)     # owned weapon variants the locker won't equip yet (fixVariants)
        import givetools
        out['giveTools'] = givetools.read(b)
        try:
            import outfits
            out['outfits'], out['errors'] = outfits.read(b), {}
        except Exception as e:                  # a save this can't read leaves the rest of the section working
            out['outfits'], out['errors'] = None, {'outfits': repr(e)[:200]}
        try:                                    # an inventory that breaks a rule: what is wrong and what can be repaired
            import invrepair
            out['invRepair'] = invrepair.read(b)
        except Exception as e:                  # a save this can't read leaves the rest of the section working
            out['invRepair'] = None
            out['errors']['invRepair'] = repr(e)[:200]
        try:                                    # Lucia's story hairstyle now and the ones on offer (storyhair.py)
            import storyhair
            out['storyHair'] = storyhair.read(b)
        except Exception as e:                  # a save this can't read leaves the rest of the section working
            out['storyHair'] = None
            out['errors']['storyHair'] = repr(e)[:200]
        try:                                    # the parlours' tattoos, and which ones each character has (tattoos.py)
            import tattoos
            out['tattoos'] = tattoos.read(b)
        except Exception as e:                  # a save this can't read leaves the rest of the section working
            out['tattoos'] = None
            out['errors']['tattoos'] = repr(e)[:200]
        try:                                    # the Barber: hair, colours, beards, brows and lashes now and on offer (barber.py)
            import barber
            out['barber'] = barber.read(b)
        except Exception as e:                  # a save this can't read leaves the rest of the section working
            out['barber'] = None
            out['errors']['barber'] = repr(e)[:200]
        try:                                    # the nail salon: Lucia's manicure and pedicure now, and the sets she owns (nails.py)
            import nails
            out['nails'] = nails.read(b)
        except Exception as e:                  # a save this can't read leaves the rest of the section working
            out['nails'] = None
            out['errors']['nails'] = repr(e)[:200]
        try:                                    # Jason's fursuit: whether it can go on, and its colours now (fursuit.py)
            import fursuit
            out['fursuit'] = fursuit.read(b)
        except Exception as e:                  # a save this can't read leaves the rest of the section working
            out['fursuit'] = None
            out['errors']['fursuit'] = repr(e)[:200]
        try:                                    # 1.66.0 (eyecolour.py, experimental): each character's worn eye kit now and the colours on offer
            import eyecolour
            out['eyeColour'] = eyecolour.read(b)
        except Exception as e:                  # a save this can't read leaves the rest of the section working
            out['eyeColour'] = None
            out['errors']['eyeColour'] = repr(e)[:200]
        try:                                    # 1.66.0 (npcwear.py, experimental): the curated NPC garments (Chrome Hearts
            import npcwear                       # pants, chains) that can be worn now WITH their render-cache entry, per character
            out['npcWear'] = npcwear.read(b)
        except Exception as e:                  # a save this can't read leaves the rest of the section working
            out['npcWear'] = None
            out['errors']['npcWear'] = repr(e)[:200]
        try:                                    # Character looks: the looks on offer and what each character's looks hold (charlooks.py)
            import charlooks
            with charlooks.session_scope(charlooks_customs()):  # 1.65.0: recognise a this-session custom look as 'now'
                out['charLooks'] = charlooks.read(b, lazy=True)     # the generated looks: GET /api/charlooks/presets, once
        except Exception as e:                  # a save this can't read leaves the rest of the section working
            out['charLooks'] = None
            out['errors']['charLooks'] = repr(e)[:200]
        return out
    return cached(('items', slot['file']), build)


def slot_looks_now(slot):
    """1.60.0 (npcnow, GitHub #337): the look each character has in the save as last written (written_path), for NPC
    swap's and Character looks' "Lucia now: ..." line and its warning: {'written': read from the edited copy,
    'characters': {who: {'now', 'cacheMissing', 'problem', 'shape', 'shapeAny'}}} (charlooks.read's fields;
    'shape'/'shapeAny' added by shapesync-164 so the Body sliders panel reflects the save as last written). Until 1.60.0 the line read the
    save as downloaded, so after Save edits it still said "her own look" and players took the write as failed. Nothing
    is written. Cached per session, file, and the edited copy's size and time, so a new Save edits reads it again."""
    written = False

    def build():
        import charlooks
        with charlooks.session_scope(charlooks_customs()):   # 1.65.0: a this-session custom look reads back as 'now'
            r = charlooks.read(slot_bytes(slot), lazy=True)
        # shapesync-164 (GitHub #506): the body-slider kits the save holds as last written, so the Body sliders panel
        # and its Copy code / per-row remove / clear-all / apply act on the effective shape (after a saved body/look
        # swap), not the download's. 'shape' is {layer: kit} shape_now names; 'shapeAny' is any slider-layer kit at all.
        return {'written': written, 'characters': {w: {'now': c.get('now'), 'cacheMissing': bool(c.get('cacheMissing')),
                                                       'problem': c.get('problem'), 'shape': c.get('shape') or {},
                                                       'shapeAny': bool(c.get('shapeAny'))}
                                                   for w, c in (r.get('characters') or {}).items()}}
    return cached(('looksnow', slot['file']), build)


def slot_garage(slot):
    """The Garage section's data for one save (garage.read): its vehicles, garages and spots, every property, the model
    catalogue and the budgets, with the Autosave's size limit."""
    def build():
        import garage
        out = garage.read(slot_bytes(slot))
        out['sizeLimit'] = slot.get('sizeLimit')
        return json.dumps(out, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return cached(('garage', slot['file']), build)


ITEM_CATALOG = {}


def item_catalog():
    """The item catalogue as JSON bytes, built once."""
    if 'b' not in ITEM_CATALOG:
        import items
        ITEM_CATALOG['b'] = json.dumps(items.catalog(), ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return ITEM_CATALOG['b']


def garment_catalog():
    """The clothing catalogue (garments.py, read only: names, categories, outfits, links) as JSON bytes, built once."""
    if 'g' not in ITEM_CATALOG:
        import garments
        ITEM_CATALOG['g'] = json.dumps(garments.build(), ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return ITEM_CATALOG['g']


def garment_names(lang):
    """The wardrobe's garment names in one of the page's languages (garmentnames_i18n.py, display only) as JSON bytes,
    built once per language: {"lang", "names": {item hash: name}, "types": {type token: word}, "gameText": whether the
    game ships text in it}. An unknown language (or English) answers empty maps."""
    key = 'n:' + lang
    if key not in ITEM_CATALOG:
        import garmentnames_i18n as N
        known = lang in N.LANGS
        ITEM_CATALOG[key] = json.dumps({'lang': lang if known else 'en', 'names': N.names(lang), 'types': N.types(lang),
                                        'gameText': bool(N.LANGS.get(lang))}, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return ITEM_CATALOG[key]

def slot_storyblock(slot):
    """What the story missions this save hasn't finished still give or sell (storyblock.py), for the Guns tab's bulk
    picks; None when the save can't show it."""
    def build():
        import storyblock
        try:
            return storyblock.read(slot_bytes(slot))
        except Exception:                       # a save this can't read leaves the rest of the Ammo tab working
            return None
    return cached(('storyBlock', slot['file']), build)


def slot_detail(slot):
    guns, err = slot_guns(slot)
    cons, cerr = slot_consumables(slot)
    mammo, merr = slot_missing_ammo(slot)
    errors = {k: v for k, v in (('guns', err), ('consumables', cerr), ('missingAmmo', merr)) if v}
    return {'file': slot['file'], 'storyBlock': slot_storyblock(slot), 'featured': slot_featured(slot), 'ammo': slot.get('ammo') or [], 'weapons': slot_weapons(slot),
            'guns': guns, 'consumables': cons, 'missingAmmo': mammo, 'errors': errors, 'applied': slot.get('applied'), 'modified': slot['modified']}


def slot_stats(slot):
    def build():
        t = savedit.stats_table(savedit.section(slot_bytes(slot), money.SEC_STAT))
        vk = varying_keys()
        for G in t['groups']:
            G['varies'] = [r for r in range(len(G['value'])) if (G['key'], G['base'][r], G['qual'][r], G['owner'][r]) in vk]
        return json.dumps(t, ensure_ascii=False).encode('utf-8')
    return cached(('stats', slot['file']), build)


def item_limit_groups(b, detail):
    """1.61.0 (qol_161 item 7; Discord, hvll: "my inv is full cause I added all weapon mods"): item_limit's detail
    (money.item_detail, 'lucia: 5492 in use, 400 to add, at most 5792') with the two groups that take most of a
    character's slots in the save as it was, '; clothing 3200, weapons 950' (invslots.status: weapons are the guns, their
    kits and parts), so the page names them and points to both ways out, not only to Remove owned clothing. The detail
    as it was when the inventory can't be read that way. Read only."""
    m = re.match(r'(lucia|jason): ', detail or '')
    if not m:
        return detail
    try:
        import invslots
        groups = (invslots.status(b).get(m.group(1)) or {}).get('groups')
    except Exception:                           # the refusal is said all the same, without the groups
        return detail
    if not groups:
        return detail
    return '%s; clothing %d, weapons %d' % (detail, groups.get('clothing', 0), groups.get('weapons', 0))


def _charlooks_custom_store():
    """The current session's custom-looks dict {'who:id': preset}, emptied when the session changes (a new save opened,
    or the session reset): never persisted, never written to the generated catalogue."""
    with LOCK:
        cur = STATE.get('session')
        if CHARLOOKS_CUSTOM['session'] != cur:
            CHARLOOKS_CUSTOM['session'] = cur
            CHARLOOKS_CUSTOM['items'] = {}
        return CHARLOOKS_CUSTOM['items']


def charlooks_customs():
    """This session's custom looks as {(who, id): preset}, for charlooks.session_scope."""
    return {tuple(k.split(':', 1)): p for k, p in _charlooks_custom_store().items()}


def _charlooks_custom_entry(p):
    """The list entry for one session custom look, the same shape the presets page renders for a generated look
    (charlooks._short), with 'custom' so the page tags it as a this-session add."""
    import charlooks
    return {**charlooks._short(p), 'custom': True, 'who': p['who']}


def _charlooks_custom_list(store):
    """{who: [entry]} of every session custom look, for the page to redraw the list after an add/remove/clear."""
    out = {w: [] for w in ('lucia', 'jason')}
    for key, p in store.items():
        out[p['who']].append(_charlooks_custom_entry(p))
    return out
def patch_edits(body):
    """The edits of a /api/patch body (or one item of /api/patch-many) in the form savedit.apply takes; ValueError for a
    malformed one."""
    if not isinstance(body, dict):
        raise ValueError('edits must be an object')
    edits = {'money': body.get('money', body.get('changes')) or [], 'ammo': body.get('ammo') or [], 'stats': body.get('stats') or []}
    if not all(isinstance(v, list) for v in edits.values()):
        raise ValueError('edits must be lists')
    if any(isinstance(c, dict) and not isinstance(c.get('stacks', False), bool) for c in edits['money']):
        raise ValueError('stacks must be true or false')    # the bank's opt-in to its extra 85,000 stacks
    if any(isinstance(c, dict) and not isinstance(c.get('repair', False), bool) for c in edits['money']):
        raise ValueError('repair must be true or false')    # the BuckMe limit fix (issue #19)
    if body.get('completion'):
        c = body['completion']
        if not isinstance(c, dict):
            raise ValueError('completion must be an object')
        edits['completion'] = {k: c[k] for k in savedit.COMPLETION_KEYS if c.get(k)}
    if body.get('guns'):
        if not isinstance(body['guns'], dict):
            raise ValueError('guns must be an object')
        edits['guns'] = body['guns']
    if body.get('items'):
        if not isinstance(body['items'], dict):
            raise ValueError('items must be an object')
        edits['items'] = body['items']
    if body.get('removeItems'):                 # take out the shop cosmetics that break the hair/make-up/tattoo shops (items.remove)
        if not isinstance(body['removeItems'], dict):
            raise ValueError('removeItems must be an object')
        edits['removeItems'] = body['removeItems']
    if body.get('gunGear'):                     # items taken out from under a gun, or a gun reset (gungear.py, GitHub #199)
        if not isinstance(body['gunGear'], dict):
            raise ValueError('gunGear must be an object')
        edits['gunGear'] = body['gunGear']
    if body.get('removeClothing'):              # take owned garments back out of the wardrobe (removeclothes.py, issue #129)
        if not isinstance(body['removeClothing'], dict):
            raise ValueError('removeClothing must be an object')
        edits['removeClothing'] = body['removeClothing']
    if body.get('slotsCleanup'):                # bank rows the game never uses, taken out (invslots.py, 1.57.1, experimental)
        if not isinstance(body['slotsCleanup'], dict):
            raise ValueError('slotsCleanup must be an object')
        edits['slotsCleanup'] = body['slotsCleanup']
    if body.get('fixVariants') is not None:     # owned weapon variants made equippable (weaponunlocks.py)
        if body['fixVariants'] is not True and body['fixVariants'] is not False:
            raise ValueError('fixVariants must be true or false')
        if body['fixVariants']:
            edits['fixVariants'] = True
    if body.get('giveTools'):
        if not isinstance(body['giveTools'], dict):
            raise ValueError('giveTools must be an object')
        edits['giveTools'] = body['giveTools']
    if body.get('consumables'):                 # the Ammo tab's consumables, to the most a character carries (consumables.py)
        if not isinstance(body['consumables'], dict):
            raise ValueError('consumables must be an object')
        edits['consumables'] = body['consumables']
    if body.get('missingAmmo'):                 # missing ordinary ammo types, at a full load (ammo.py, experimental)
        if not isinstance(body['missingAmmo'], dict):
            raise ValueError('missingAmmo must be an object')
        edits['missingAmmo'] = body['missingAmmo']
    if body.get('outfits'):                     # the Wardrobe's saved outfits, into empty outfit slots (outfits.py, experimental)
        if not isinstance(body['outfits'], dict):
            raise ValueError('outfits must be an object')
        edits['outfits'] = body['outfits']
    if body.get('outfitEditor'):                # the Custom Outfit Editor's saved-outfit slots (outfiteditor.py, experimental)
        if not isinstance(body['outfitEditor'], dict):
            raise ValueError('outfitEditor must be an object')
        # 1.64.0 (noshow-164, GitHub #297): the save's platform, set here from the session, not the client. On Xbox a
        # noshow='xbox' piece stays refused; on PS5/unknown the outfit's experimental switch may let it through. The
        # client's top-level 'allowSlotClash' (slotclash-164, experimental slot-clash relax) rides through unchanged.
        edits['outfitEditor'] = {**body['outfitEditor'], 'xbox': not is_ps5_session()}
    if body.get('equip'):                       # equip/unequip an item by hash (equip.py, experimental)
        if not isinstance(body['equip'], dict):
            raise ValueError('equip must be an object')
        edits['equip'] = body['equip']
    if body.get('fixInventory'):                # a character's inventory repaired (invrepair.py, experimental)
        if not isinstance(body['fixInventory'], dict):
            raise ValueError('fixInventory must be an object')
        edits['fixInventory'] = body['fixInventory']
    if body.get('storyHair'):                   # Lucia's story hairstyle and colour (storyhair.py)
        if not isinstance(body['storyHair'], dict):
            raise ValueError('storyHair must be an object')
        edits['storyHair'] = body['storyHair']
    if body.get('tattoos'):                     # the parlours' tattoos, added or taken off (tattoos.py, 1.55.0)
        if not isinstance(body['tattoos'], dict):
            raise ValueError('tattoos must be an object')
        edits['tattoos'] = body['tattoos']
    if body.get('barber'):                      # the Barber: hair, colours, beards, brows and lashes (barber.py, experimental)
        if not isinstance(body['barber'], dict):
            raise ValueError('barber must be an object')
        edits['barber'] = body['barber']
    if body.get('charLooks'):                   # Character looks: another character's face, hair and body (charlooks.py, experimental)
        if not isinstance(body['charLooks'], dict):
            raise ValueError('charLooks must be an object')
        edits['charLooks'] = body['charLooks']
    if body.get('lookPiercings'):               # 1.62.0 (piercebuy, GitHub #400): every piercing out of the look records
        if not isinstance(body['lookPiercings'], dict):   # (lookrepair.apply_piercings, experimental)
            raise ValueError('lookPiercings must be an object')
        edits['lookPiercings'] = body['lookPiercings']
    if body.get('npcDress'):                    # clothes worn now over an NPC look (npcdress.py, 1.60.0, experimental)
        if not isinstance(body['npcDress'], dict):
            raise ValueError('npcDress must be an object')
        # 1.64.0 (noshow-164, GitHub #297): the save's platform, set here from the session; a noshow='xbox' piece stays
        # refused on Xbox, let through (with force) on a non-Xbox target.
        edits['npcDress'] = {**body['npcDress'], 'xbox': not is_ps5_session()}
    if body.get('npcWear'):                     # 1.66.0 (npcwear.py, experimental): a curated NPC garment worn now (Chrome
        if not isinstance(body['npcWear'], dict):   # Hearts pants, the reported chains), WITH its render-cache entry so the
            raise ValueError('npcWear must be an object')   # game draws it. npcwear._norm rejects any key but experimental
        edits['npcWear'] = body['npcWear']      # and the characters, so this is passed through plain (no xbox flag).
    if body.get('eyeColour'):                   # 1.66.0 (eyecolour.py, experimental, GitHub #694): swap the worn eye kit
        if not isinstance(body['eyeColour'], dict):   # to a chosen colour with its render-cache entry. eyecolour._norm
            raise ValueError('eyeColour must be an object')   # rejects any key but experimental and the characters, so
        edits['eyeColour'] = body['eyeColour']  # pass through plain (no xbox flag), like npcWear. Without this the eye
                                                # colour save path got dropped server-side and returned no_change (#694).
    if body.get('fursuit'):                     # Jason's fursuit in the player's colours (fursuit.py, experimental)
        if not isinstance(body['fursuit'], dict):
            raise ValueError('fursuit must be an object')
        edits['fursuit'] = body['fursuit']
    if body.get('nails'):                       # the nail salon: keep one manicure/pedicure, or take them off (nails.py, experimental)
        if not isinstance(body['nails'], dict):
            raise ValueError('nails must be an object')
        edits['nails'] = body['nails']
    if body.get('mmChar'):                      # Character glitches (mmchar.py, expcodes' fork, experimental)
        if not isinstance(body['mmChar'], dict):
            raise ValueError('mmChar must be an object')
        edits['mmChar'] = body['mmChar']
    if body.get('garage'):                      # the Garage section's cars and properties (garage.py)
        if not isinstance(body['garage'], dict):
            raise ValueError('garage must be an object')
        edits['garage'] = body['garage']
    if body.get('restoreSafehouse'):            # restore Jason's Key Lento house after Chapter 1 (safehouse.py, #499, experimental)
        if not isinstance(body['restoreSafehouse'], dict):
            raise ValueError('restoreSafehouse must be an object')
        edits['restoreSafehouse'] = body['restoreSafehouse']
    if body.get('raw'):
        if not isinstance(body['raw'], list):
            raise ValueError('raw must be a list')
        edits['raw'] = body['raw']
    if body.get('world'):
        if not isinstance(body['world'], dict):
            raise ValueError('world must be an object')
        edits['world'] = {k: body['world'][k] for k in WORLD_KEYS if body['world'].get(k) is not None}
    return edits


CHARLOOKS_CUSTOM = {'session': None, 'items': {}}


class EditorRoutes:
    def editor_get(self, url):
        path = url.path
        if path == '/api/savedata':                     # browse any section of the save
            q = parse_qs(url.query)
            slot = slot_by_file((q.get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import savebrowse
                b = slot_bytes(slot)
                if not q.get('section'):
                    return self._send(200, {'sections': savebrowse.sections(b)})
                p = json.loads((q.get('path') or ['[]'])[0])
                if not isinstance(p, list) or not all(isinstance(x, (str, int)) for x in p):
                    raise ValueError('bad path')
                offset = int((q.get('offset') or ['0'])[0])
                if offset < 0:                  # a slice from the end, not a page of members
                    raise ValueError('bad offset')
                return self._send(200, savebrowse.node(b, int(q['section'][0], 16), p, offset, 200))
            except Exception as e:
                return self._send(400, {'error': 'bad_request', 'detail': repr(e)[:300]})
        if path == '/api/world':                        # time of day, health and armour, the characters, levels, capacities, the map and the position (the Teleport tab, while savedit.TELEPORT is on)
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import world, player, levels, growth, fog, teleport, radio, phonecontacts, newsapp
                b = slot_bytes(slot)
                out = world.read(b)
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
            out['errors'] = {}
            mods = (('player', player), ('levels', levels), ('growth', growth), ('fog', fog), ('radio', radio), ('contacts', phonecontacts),
                    ('news', newsapp)) + ((('teleport', teleport),) if savedit.TELEPORT else ())
            for key, mod in mods:   # each on its own: one that can't be read leaves the rest working
                try:
                    out[key] = mod.read(b)
                except Exception as e:
                    out[key], out['errors'][key] = None, repr(e)[:200]
            return self._send(200, out)
        if path == '/api/teleport/ground':              # where a marker on the Teleport tab's map puts the player (no save needed, nothing written)
            if not savedit.TELEPORT:
                return self._send(404, {'error': 'not_found'})
            q = parse_qs(url.query)
            try:
                import teleport
                x, y = (float((q.get(a) or [''])[0]) for a in ('x', 'y'))
                level = (q.get('level') or ['street'])[0]
                if level not in teleport.LEVELS:
                    raise ValueError(level)
                return self._send(200, dict(teleport.ground(x, y, level), problem=None))
            except ValueError:
                return self._send(400, {'error': 'bad_request'})
            except Exception as e:
                import featurelib
                if isinstance(e, featurelib.FeatureError):      # out_of_range, teleport_water, teleport_no_ground: said on the page
                    return self._send(200, {'problem': str(e)})
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path == '/api/completion':                   # the Completion tab: stunts and their counters
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                b = slot_bytes(slot)
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
            # each part on its own: one a save can't show yet (an early save lacks some records) leaves the rest working
            out, errors = {}, {}
            for key, fn in completion_readers(b, out):
                try:
                    out[key] = fn()
                except Exception as e:
                    out[key], errors[key] = None, repr(e)[:200]
            out['errors'] = errors
            return self._send(200, out)
        if path == '/api/progress-export':              # 1.60.0 Export progress (progexport.py): read only, nothing written
            q = parse_qs(url.query)
            slot = slot_by_file((q.get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            fmt = (q.get('format') or ['json'])[0]
            if fmt not in ('json', 'csv'):
                return self._send(400, {'error': 'bad_request'})
            try:
                import progexport
                doc = progress_export(slot_bytes(slot))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
            name = progexport.file_name(doc, fmt)
            if fmt == 'csv':
                return self._send(200, raw=progexport.to_csv(doc).encode('utf-8'), ctype='text/csv; charset=utf-8',
                                  headers={'Content-Disposition': 'attachment; filename="%s"' % name, 'X-Content-Type-Options': 'nosniff'})
            return self._send(200, raw=json.dumps(doc, ensure_ascii=False, indent=1).encode('utf-8'),
                              headers={'Content-Disposition': 'attachment; filename="%s"' % name, 'X-Content-Type-Options': 'nosniff'})
        if path == '/api/completion/reapply':           # done lines the same pick would still change (reapply.py)
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import reapply
                return self._send(200, {'lines': cached(('reapply', slot['file']), lambda: reapply.check(slot_bytes(slot)))})
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path == '/api/trophies':                   # the Trophies tab: each story trophy's state and what can be set
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import trophydata
                return self._send(200, trophydata.read(slot_bytes(slot)))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path == '/api/missions':                   # the Missions tab: the story's missions and which are done (read only)
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import missions
                return self._send(200, missions.read(slot_bytes(slot)))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path == '/api/items/catalog':               # every item the Wardrobe and gear section can add (static)
            try:
                return self._send(200, raw=item_catalog())
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path == '/api/garments':                    # the clothing catalogue (static, no save needed, nothing written)
            try:
                return self._send(200, raw=garment_catalog())
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path == '/api/garment-names':              # the garments' names in the page's language (static, display only)
            try:
                lang = (parse_qs(url.query).get('lang') or [''])[0]
                return self._send(200, raw=garment_names(lang if re.fullmatch(r'[a-zA-Z]{2}(?:-[A-Za-z]{2})?', lang) else 'en'))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path == '/api/items':                       # what each character of this save has of the catalogue
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                return self._send(200, slot_items(slot))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path == '/api/charlooks/now':              # the look each character has in the save as last written (slot_looks_now, 1.60.0)
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                return self._send(200, slot_looks_now(slot))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path == '/api/charlooks/presets':          # Character looks of the game's other people (charlooks.generated, 1.58.0): no save read
            try:
                import charlooks
                # 1.65.0 (kerosene-165): list this session's pasted custom looks too ("Add a character (Kerosene)")
                with charlooks.session_scope(charlooks_customs()):
                    return self._send(200, charlooks.generated())
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path == '/api/charlooks/hash':             # 1.62.0 (anyhash-162): what a typed custom hash is (charlookshash.check): no save read
            q = parse_qs(url.query)
            try:
                import charlookshash
                import featurelib as _fl
                one = lambda k: (q.get(k) or [''])[0][:120]          # noqa: E731
                return self._send(200, charlookshash.check(one('who'), one('part'), one('hash'), one('slot') or None))
            except _fl.FeatureError as e:
                return self._send(200, {'refused': str(e)})
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path == '/api/modded-looks':               # Saved outfits' Tryhard and modded looks (moddedlooks.py): no save read
            try:
                import moddedlooks
                return self._send(200, moddedlooks.read())
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path in ('/api/outfit-editor', '/api/outfit-editor/export'):   # the outfit editor's data, or one slot as JSON
            q = parse_qs(url.query)
            slot = slot_by_file((q.get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import outfiteditor
                if path == '/api/outfit-editor':          # read once a save (the page asks again after each save and undo)
                    return self._send(200, cached(('outfitEditor', slot['file']), lambda: outfiteditor.read(slot_bytes(slot))))
                return self._send(200, outfiteditor.export(slot_bytes(slot), (q.get('who') or [''])[0], (q.get('slot') or [''])[0]))
            except Exception as e:
                code = str(e) if type(e).__name__ == 'FeatureError' else 'internal'
                return self._send(400 if code != 'internal' else 500, {'error': code, 'detail': self._why(e) if code == 'internal' else scrub(repr(e))[:300]})
        if path == '/api/mymods/char':                # EXPCODES' FORK: Character glitches, the kits and model now, with ?cat=1 what can be put on (mmchar.py)
            q = parse_qs(url.query)
            slot = slot_by_file((q.get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import mmchar
                out = mmchar.read(slot_bytes(slot))
                if (q.get('cat') or [''])[0]:
                    out['catalogue'] = mmchar.catalogue()
                return self._send(200, out)
            except Exception as e:
                code = str(e) if type(e).__name__ == 'FeatureError' else 'internal'
                return self._send(400 if code != 'internal' else 500, {'error': code, 'detail': self._why(e) if code == 'internal' else scrub(repr(e))[:300]})
        if path == '/api/story-hair':                  # Lucia's story hairstyle now, and with ?style= what a swap would change (storyhair.py)
            q = parse_qs(url.query)
            slot = slot_by_file((q.get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import storyhair
                import featurelib as _fl
                out = storyhair.read(slot_bytes(slot))
                style = (q.get('style') or [''])[0]
                if style:                                 # nothing is written
                    try:
                        out['preview'] = storyhair.preview(slot_bytes(slot), {'lucia': {'style': style, 'colour': (q.get('colour') or ['keep'])[0]}})
                    except _fl.FeatureError as e:
                        out['refused'] = str(e)
                return self._send(200, out)
            except Exception as e:
                code = str(e) if type(e).__name__ == 'FeatureError' else 'internal'
                return self._send(400 if code != 'internal' else 500, {'error': code, 'detail': self._why(e) if code == 'internal' else scrub(repr(e))[:300]})
        if path == '/api/equip':                       # look an item hash up for one character, and preview equipping it (equip.py)
            q = parse_qs(url.query)
            slot = slot_by_file((q.get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import equip
                import featurelib as _fl
                who, h = (q.get('who') or [''])[0], (q.get('hash') or [''])[0]
                out = {'item': cached(('equip', slot['file'], who, h), lambda: equip.inspect(slot_bytes(slot), who, h))}
                mode = (q.get('mode') or [''])[0]
                if mode in ('equip', 'unequip'):          # what applying it would do (nothing is written)
                    edit = {who: {mode: [h], 'addIfMissing': (q.get('add') or [''])[0] == '1',
                                  'acknowledgeUnverified': (q.get('ack') or [''])[0] == '1'}}
                    if mode == 'unequip' and (q.get('kept') or [''])[0] == '1':
                        edit[who]['takeOffKept'] = True      # the Outfit editor's "Take off" (an unequip only, equip.py)
                    try:
                        out['preview'] = equip.preview(slot_bytes(slot), edit)
                    except _fl.FeatureError as e:
                        out['refused'] = str(e)
                return self._send(200, out)
            except Exception as e:
                code = str(e) if type(e).__name__ == 'FeatureError' else 'internal'
                return self._send(400 if code != 'internal' else 500, {'error': code, 'detail': self._why(e) if code == 'internal' else scrub(repr(e))[:300]})
        if path == '/api/item-code':                   # 1.57.0 Add by item code: what a code is and which way adds it (itemcode.py)
            try:                                       # static: no save read, nothing written
                import itemcode
                return self._send(200, itemcode.lookup((parse_qs(url.query).get('code') or [''])[0][:160]))
            except Exception as e:
                code = str(e) if type(e).__name__ == 'FeatureError' else 'internal'
                return self._send(400 if code != 'internal' else 500, {'error': code, 'detail': self._why(e) if code == 'internal' else scrub(repr(e))[:300]})
        if path == '/api/garage/mods':                 # the Garage mod editor's slots and options for some models (static data)
            try:
                import garage
                models = [x for v in parse_qs(url.query).get('model') or [] for x in v.split(',') if x][:400]
                return self._send(200, garage.mod_catalogue(models))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path == '/api/garage/buildpresets':         # BUILD PRESETS (buildpreset.py, 1.60.0): the presets kept on this computer
            try:
                return self._send(200, build_presets_list())
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path == '/api/garage/partswap':             # the Mod shop's parts from other cars for a model (static data;
            try:                                       # garage.py PARTS FROM OTHER CARS, EXPERIMENTAL)
                import garage
                q = parse_qs(url.query)
                model, donor = (q.get('model') or [''])[0], (q.get('donor') or [None])[0]
                return self._send(200, garage.partswap_catalogue(model, donor))
            except Exception as e:
                code = str(e) if type(e).__name__ == 'FeatureError' else 'internal'
                return self._send(400 if code != 'internal' else 500, {'error': code, 'detail': self._why(e) if code == 'internal' else scrub(repr(e))[:300]})
        if path == '/api/mymods/origwords':            # EXPCODES' FORK: every car's part words in the save as downloaded (Start fresh)
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import garage as _g
                r = _g.read(slot_bytes(slot))
                return self._send(200, {'words': {v['key']: (v.get('mods') or {}).get('words') for v in r['vehicles'] if v.get('key')}, 'base': mm_base_words(slot)})
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path == '/api/garage':                      # the Garage section: vehicles, spots, properties, the model catalogue
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                return self._send(200, raw=slot_garage(slot))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path in ('/api/slot', '/api/stats'):       # detail data for the editor
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                if path == '/api/slot':
                    return self._send(200, slot_detail(slot))
                return self._send(200, raw=slot_stats(slot))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        return self._send(404, {'error':'not_found'})

    def editor_post(self, path, body):
        if path == '/api/stunt-edits':             # stat edits that mark whole stunt types (or single stunts) done
            slot = slot_by_file(body.get('file') or '') if STATE['session'] else None
            if not slot:
                raise Fail('no_slot')
            ids = [i for i in (body.get('groups') or []) if i in {g[0] for g in savedit.STUNT_GROUPS}]
            # options (pull request #101): only the known keys with a boolean value; anything else is dropped
            opts = body.get('options') if isinstance(body.get('options'), dict) else {}
            opts = {k: v for k, v in opts.items() if k in savedit.STUNT_OPTIONS and isinstance(v, bool)}
            # stunts (1.58.0, GitHub #308): single stunts by key, as savedit.stunts lists them; a key that isn't a
            # stunt is bad_request (savedit.stunt_keys)
            picks = body.get('stunts') or None
            try:
                savedit.stunt_keys(picks)
            except savedit.SaveError:
                raise Fail('bad_request')
            return self._send(200, {'edits': savedit.stunt_edits(savedit.section(slot_bytes(slot), money.SEC_STAT), ids, opts, picks)})
        if path == '/api/preview':                 # the 100% checklist after the edits picked so far (nothing is written)
            slot = slot_by_file(body.get('file') or '')
            if not slot:
                raise Fail('no_slot')
            return self._send(200, completion_preview(slot, body))
        if path == '/api/garage/remove-preview':   # REMOVING A GARAGE (garage.py, #313): what removing would change, nothing written
            import garage
            slot = slot_by_file(body.get('file') or '') if STATE['session'] else None
            if not slot:
                raise Fail('bad_slot')
            pids = body.get('properties')
            if not isinstance(pids, list) or not 1 <= len(pids) <= len(garage.PROPERTIES) or \
                    not all(isinstance(x, str) and len(x) <= 10 for x in pids):
                raise Fail('bad_request')
            return self._send(200, garage.unown_preview(slot_bytes(slot), pids))
        if path == '/api/garage/recover-preview':  # RECOVERY (garage.py, #544): undo an out-of-order safehouse give, nothing written
            import garage
            slot = slot_by_file(body.get('file') or '') if STATE['session'] else None
            if not slot:
                raise Fail('bad_slot')
            pids = body.get('properties')
            if not isinstance(pids, list) or not 1 <= len(pids) <= len(garage.PROPERTIES) or \
                    not all(isinstance(x, str) and len(x) <= 10 for x in pids):
                raise Fail('bad_request')
            return self._send(200, garage.recover_preview(slot_bytes(slot), pids))
        if path in ('/api/garage/buildpresets', '/api/garage/buildpreset-preview'):   # BUILD PRESETS (buildpreset.py, 1.60.0)
            return self._send(200, build_presets_post(path, body))
        if path in ('/api/garage/share', '/api/garage/import'):   # vehicle share codes and files (vehicleshare.py): nothing written
            import vehicleshare
            import featurelib as _fl
            slot = slot_by_file(body.get('file') or '') if STATE['session'] else None
            if not slot:
                raise Fail('bad_slot')
            b = slot_bytes(slot)
            try:
                if path == '/api/garage/share':        # eligible cars of this save -> their codes (and a file for several)
                    keys = body.get('keys') if 'keys' in body else [body.get('key')]
                    if not isinstance(keys, list) or not 1 <= len(keys) <= vehicleshare.MAX_CARS:
                        raise _fl.FeatureError('bad_request')
                    # truckcode-160 (SHARE WHAT THE PAGE SHOWS): each car as the page's Garage edit leaves it
                    edits = body.get('garage')
                    if edits is not None and not isinstance(edits, dict):
                        raise _fl.FeatureError('bad_request')
                    got = vehicleshare.share(b, keys, edits or None)
                    cars = got['cars']
                    out = {'cars': cars, 'edits': got['edits'], 'experimental': True,
                           'tested': vehicleshare.TESTED and all(c['spot'] is not None for c in cars),
                           'file': vehicleshare.build_file([dict(c['car'], label=c['label']) for c in cars]),
                           'fileExt': vehicleshare.FILE_EXT}
                    return self._send(200, out)
                # a code, a file or one car -> each car held against this save; with "target" ({"spot"} or
                # {"replace"}) and one car, a trial of the whole Garage edit (garage.apply, nothing kept)
                if isinstance(body.get('car'), dict):
                    cars = [body['car']]
                else:
                    # "file" names the save here, as everywhere: a vehicle file's text comes as "text"
                    cars = vehicleshare.read({'code': body['code']} if 'code' in body else {'file': body['text']} if 'text' in body else {})
                target = body.get('target')
                if target is not None and (not isinstance(target, dict) or len(cars) != 1):
                    raise _fl.FeatureError('bad_request')
                return self._send(200, {'cars': [vehicleshare.preview(b, c, target, body.get('plate'), body.get('name'))
                                                 for c in cars], 'experimental': True, 'tested': vehicleshare.TESTED})
            except _fl.FeatureError as e:
                return self._send(200, {'refused': str(e), 'detail': getattr(e, 'detail', None)})
        if path == '/api/charlooks/check':          # 1.61.0 (lookback): can the kept own look go back? Nothing written
            import charlooks
            import featurelib as _fl
            slot = slot_by_file(body.get('file') or '') if STATE['session'] else None
            if not slot:
                raise Fail('bad_slot')
            try:
                return self._send(200, charlooks.restore_check(slot_bytes(slot), body.get('who'), body.get('restore')))
            except _fl.FeatureError as e:
                return self._send(200, {'refused': str(e)})
        if path == '/api/charlooks/custom':         # 1.65.0 (kerosene-165): "Add a character (Kerosene)" (charlooksadd.py): no save read
            import charlooksadd
            import featurelib as _fl
            store = _charlooks_custom_store()
            if body.get('clear') is True:           # drop every session custom
                store.clear()
                return self._send(200, {'ok': True, 'looks': _charlooks_custom_list(store)})
            rm = body.get('remove')                 # drop one by its id
            if isinstance(rm, str):
                for k in [k for k in store if k.split(':', 1)[1] == rm]:
                    store.pop(k, None)
                return self._send(200, {'ok': True, 'looks': _charlooks_custom_list(store)})
            who = body.get('who')
            dump = body.get('dump') if isinstance(body.get('dump'), str) else body.get('text')
            try:
                built = charlooksadd.add(store, who, dump, body.get('name'))
            except _fl.FeatureError as e:
                return self._send(200, {'refused': str(e), 'detail': getattr(e, 'detail', None)})
            added = [{'look': _charlooks_custom_entry(x['preset']), 'dropped': x['dropped'],
                      'model': charlooksadd.resolve_model(x['preset'].get('model'))} for x in built]
            return self._send(200, {'ok': True, 'added': added, 'look': added[0]['look'], 'dropped': added[0]['dropped'],
                                    'model': added[0]['model'], 'looks': _charlooks_custom_list(store)})
        if path in ('/api/outfit-editor/check', '/api/outfit-editor/import'):   # nothing written
            import outfiteditor
            import featurelib as _fl
            if path == '/api/outfit-editor/import':
                if 'code' in body or 'file' in body:      # a share code or an outfit file (outfitshare.py): read, nothing checked against a save yet
                    import outfitshare
                    try:
                        return self._send(200, outfitshare.read(body))
                    except _fl.FeatureError as e:
                        return self._send(200, {'refused': str(e), 'detail': getattr(e, 'detail', None)})
                try:
                    who, sk, target = outfiteditor.from_export(body.get('data'))
                except _fl.FeatureError as e:
                    return self._send(200, {'refused': str(e)})
                return self._send(200, {'character': who, 'slot': sk, 'target': target})
            slot = slot_by_file(body.get('file') or '') if STATE['session'] else None
            if not slot:
                raise Fail('bad_slot')
            b = slot_bytes(slot)
            # 1.64.0 (noshow-164, GitHub #297): the save's platform, set here from the session (not the client), so
            # the preview refuses a noshow='xbox' piece on Xbox and lets it through the experimental switch on PS5,
            # exactly as the real write (patch_edits) does.
            raw = body.get('edit') or {}
            xbox = not is_ps5_session()
            # 1.64.0 (slotclash-164): the client's top-level 'allowSlotClash' must ride through to the preview too,
            # exactly as the real write (patch_edits) carries it, or oeGate's pre-save check keeps refusing a
            # slot-clash outfit the write would allow. Passed through unchanged so _norm validates it (bad_request).
            clash = {'allowSlotClash': raw['allowSlotClash']} if 'allowSlotClash' in raw else {}
            edit = {**{w: v for w, v in raw.items() if w in outfiteditor.WHO}, 'xbox': xbox, **clash}
            try:
                pieces = outfiteditor.check_pieces(b, edit)
            except _fl.FeatureError:
                pieces = None
            try:
                problems = outfiteditor.check(b, edit)
                _, plog = outfiteditor.apply(b, {**{w: {**v, 'acknowledgeUnverified': True} for w, v in raw.items() if w in outfiteditor.WHO}, 'xbox': xbox, **clash})
                return self._send(200, {'problems': problems, 'preview': plog, 'pieces': pieces})
            except _fl.FeatureError as e:
                return self._send(200, {'refused': str(e), 'detail': getattr(e, 'detail', None), 'field': getattr(e, 'field', None),
                                        'pieces': pieces})
        return self._send(404, {'error':'not_found'})
