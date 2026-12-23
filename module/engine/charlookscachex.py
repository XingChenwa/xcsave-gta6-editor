# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Extra render-cache entries ($0xcabbe057) for the Custom hash / version (state) feature ONLY. NOT part of
engine/charlookscache.py's entries() and deliberately NOT folded into charlooks.ALL_CACHE: charlooks presets, looks,
recipes and the restore/way-back path are unchanged by this module (adding ~41k entries to ALL_CACHE reintroduced the
render-cache bloat 1.67.0 fixed, see charlooks.py NPC_WEAR_KITS note). charlooks.CUSTOM_CACHE = ALL_CACHE + these, and
only the experimental Custom hash write (charlooks.custom_extras) and the Custom hash checker/version/where reads
(charlookshash.py) consult it.

Boyley1996 (local change, Save-Garage-Addon): the wardrobe kits of packs.rpf that engine/charlookscache.py does not
already carry (40981 new; none of charlookscache.py's entries are repeated or changed here), built with
tools/gen_charlookscache.py's own entry() rule from SixNG meta dumps of packs.rpf. A piece needs its drawing-data entry
to show on console, so with these almost every clothing piece, tattoo, piercing and accessory can be written. The body
piercings 809a989f (21 versions), Mandy's leopard bikini and the NPC tattoos are here; charlookshash.states_of reads
each entry's $0xebacf18c states and charlookshash.where_of its $0xb53667be category.
"""
# XC Save: read the bundled compressed catalogue on demand.
from pathlib import Path
import json
import zlib



_E = None


def entries():
    global _E
    if _E is None:
        _E = json.loads(zlib.decompress(Path(__file__).with_suffix('.zlib').read_bytes()))
    return _E
