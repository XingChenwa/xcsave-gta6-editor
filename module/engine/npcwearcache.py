# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Render-cache entries ($0xcabbe057) for the npcwear expansion set (engine/npcweardata.py), built from the
game's wardrobe records by tools/gen_npcwearcache.py; do not edit. SEPARATE from charlookscache.py on
purpose: only npcwear.py reads this, so charlooks presets and the playaswrite round-trip are untouched.

cache(): {kit: entry text} for 4580 expansion pieces. SKIPPED is {kit: why}, empty since npcweardata only lists buildable kits.
"""
# XC Save: read the bundled compressed catalogue on demand.
from pathlib import Path
import json
import zlib

SKIPPED = {}

_C = None


def cache():
    global _C
    if _C is None:
        _C = json.loads(zlib.decompress(Path(__file__).with_suffix('.zlib').read_bytes()))
    return _C
