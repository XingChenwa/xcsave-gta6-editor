# Adapted from xcsaveps5/builtin_editor/asav.py for the XC Save GTA VI module (in-memory codec only).
"""Read and write GTA VI ASAV story saves (the console's own file, also kept in each slot's chives.dat).

Credit: the cipher key, counter, integrity-tag states and header checksum seed come from Alfizari's GTA VI save tool
(shared by the owner on 2026-11-29). Before that the editor could only read ASAV, through a keystream recovered from
known plaintext. Verified on 24 game-written ASAVs: tag, checksum and contents all check out, and rebuilding each one
from its own LZ4 block gives back the identical file.

Layout (all little-endian):
  0x000 'ASAV', u32 1, u32 1, u32 3 (mode), u32 flags (0x80 encrypted | 0x100 integrity), u32 0x170 (header size)
  0x018 u32 0x170 + LZ4 block length;  0x01C u32 0x170 + JSAV length;  0x020 u64 timestamp
  0x028 UTF-16 title (0x100 bytes);  0x128 ASCII slot name;  0x160 u32 header checksum (seeded signed joaat,
        computed with this field zeroed);  0x168 u32 logical end (0x170 + ciphertext + 32-byte tag)
  0x170 AES-256-CTR(raw LZ4 block + PKCS#7 padding), then a 32-byte tag = SHA-256 two-pass (HMAC-style, resumed
        from fixed inner/outer states) over everything before it.
The autosave (memory.dat) has a fixed 2 MiB physical size and may retain bytes past its logical end.
"""
from hmac import compare_digest
import struct

HEADER = 0x170
TAG = 32
ENCRYPTED, INTEGRITY = 0x80, 0x100
M32 = 0xFFFFFFFF
_KEY = bytes.fromhex('76a15074d1daeea87a1d19efac61e8bab3cce5a19658c5f5cb998d2261919eb2')
_COUNTER = bytes.fromhex('6370edc3c58aa56eaac4550b68556e06')
_INNER = (0x4710EAAA, 0x037CCC2C, 0x6F0951E4, 0xF47E5CAB, 0x4336B48A, 0xD406CCBD, 0xFFB06142, 0x3AB12B69)
_OUTER = (0x249F1D72, 0x38AF7FB4, 0xFB751A8B, 0x18CC9974, 0x1983CA88, 0x9600194A, 0x1F423665, 0x81B17751)
_JOAAT_SEED = 0x4BF672ED


class AsavError(ValueError):
    pass


# ---- AES-256-CTR (python `cryptography` when installed, otherwise a pure-Python AES) ----
_SBOX = bytes.fromhex(
    '637c777bf26b6fc53001672bfed7ab76ca82c97dfa5947f0add4a2af9ca472c0b7fd9326363ff7cc34a5e5f171d8311504c723c31896059a'
    '071280e2eb27b27509832c1a1b6e5aa0523bd6b329e32f8453d100ed20fcb15b6acbbe394a4c58cfd0efaafb434d338545f9027f503c9fa8'
    '51a3408f929d38f5bcb6da2110fff3d2cd0c13ec5f974417c4a77e3d645d197360814fdc222a908846eeb814de5e0bdbe0323a0a4906245c'
    'c2d3ac629195e479e7c8376d8dd54ea96c56f4ea657aae08ba78252e1ca6b4c6e8dd741f4bbd8b8a703eb5664803f60e613557b986c11d9e'
    'e1f8981169d98e949b1e87e9ce5528df8ca1890dbfe6426841992d0fb054bb16')
_tables = None


def _xtime(x):
    return ((x << 1) ^ 0x1B) & 0xFF if x & 0x80 else x << 1


def _aes_tables():
    global _tables
    if _tables is None:
        t0 = []
        for x in range(256):
            s = _SBOX[x]; s2 = _xtime(s)
            t0.append((s2 << 24) | (s << 16) | (s << 8) | (s2 ^ s))
        ror = lambda v, n: ((v >> n) | (v << (32 - n))) & M32
        sub = lambda t: (_SBOX[t >> 24] << 24) | (_SBOX[(t >> 16) & 255] << 16) | (_SBOX[(t >> 8) & 255] << 8) | _SBOX[t & 255]
        w = list(struct.unpack('>8I', _KEY)); rcon = 1
        for i in range(8, 60):
            t = w[i - 1]
            if i % 8 == 0:
                t = sub(((t << 8) | (t >> 24)) & M32) ^ (rcon << 24); rcon = _xtime(rcon)
            elif i % 8 == 4:
                t = sub(t)
            w.append(w[i - 8] ^ t)
        _tables = (t0, [ror(v, 8) for v in t0], [ror(v, 16) for v in t0], [ror(v, 24) for v in t0], w)
    return _tables


def _aes_block(block):
    T0, T1, T2, T3, rk = _aes_tables(); S = _SBOX
    s0, s1, s2, s3 = struct.unpack('>4I', block)
    s0 ^= rk[0]; s1 ^= rk[1]; s2 ^= rk[2]; s3 ^= rk[3]
    for k in range(4, 56, 4):
        s0, s1, s2, s3 = (T0[s0 >> 24] ^ T1[(s1 >> 16) & 255] ^ T2[(s2 >> 8) & 255] ^ T3[s3 & 255] ^ rk[k],
                          T0[s1 >> 24] ^ T1[(s2 >> 16) & 255] ^ T2[(s3 >> 8) & 255] ^ T3[s0 & 255] ^ rk[k + 1],
                          T0[s2 >> 24] ^ T1[(s3 >> 16) & 255] ^ T2[(s0 >> 8) & 255] ^ T3[s1 & 255] ^ rk[k + 2],
                          T0[s3 >> 24] ^ T1[(s0 >> 16) & 255] ^ T2[(s1 >> 8) & 255] ^ T3[s2 & 255] ^ rk[k + 3])
    out = bytearray()
    for a, b, c, d, r in ((s0, s1, s2, s3, rk[56]), (s1, s2, s3, s0, rk[57]), (s2, s3, s0, s1, rk[58]), (s3, s0, s1, s2, rk[59])):
        out += bytes((S[a >> 24] ^ (r >> 24), S[(b >> 16) & 255] ^ ((r >> 16) & 255),
                      S[(c >> 8) & 255] ^ ((r >> 8) & 255), S[d & 255] ^ (r & 255)))
    return bytes(out)


def ctr(data, pure=False):
    """AES-256-CTR (encrypt == decrypt); the 128-bit big-endian counter starts at _COUNTER for byte 0."""
    data = bytes(data)
    if not pure:
        try:
            from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
            c = Cipher(algorithms.AES(_KEY), modes.CTR(_COUNTER)).encryptor()
            return c.update(data) + c.finalize()
        except ImportError:
            pass
    n = len(data); counter = int.from_bytes(_COUNTER, 'big'); ks = bytearray()
    for _ in range((n + 15) // 16):
        ks += _aes_block(counter.to_bytes(16, 'big')); counter = (counter + 1) & ((1 << 128) - 1)
    return (int.from_bytes(data, 'little') ^ int.from_bytes(bytes(ks[:n]), 'little')).to_bytes(n, 'little')


# ---- integrity tag: SHA-256 resumed from fixed states (inner over the data, outer over the inner digest) ----
_K256 = (
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01,
    0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc,
    0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147,
    0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116, 0x1e376c08,
    0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208,
    0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2)


def _compress(state, block):
    w = list(struct.unpack('>16I', block))
    for i in range(16, 64):
        x, y = w[i - 15], w[i - 2]
        s0 = ((x >> 7) | (x << 25)) ^ ((x >> 18) | (x << 14)) ^ (x >> 3)
        s1 = ((y >> 17) | (y << 15)) ^ ((y >> 19) | (y << 13)) ^ (y >> 10)
        w.append((w[i - 16] + s0 + w[i - 7] + s1) & M32)
    a, b, c, d, e, f, g, h = state
    for i in range(64):
        S1 = (((e >> 6) | (e << 26)) ^ ((e >> 11) | (e << 21)) ^ ((e >> 25) | (e << 7))) & M32
        t1 = (h + S1 + ((e & f) ^ (~e & g)) + _K256[i] + w[i]) & M32
        S0 = (((a >> 2) | (a << 30)) ^ ((a >> 13) | (a << 19)) ^ ((a >> 22) | (a << 10))) & M32
        h, g, f, e, d, c, b, a = g, f, e, (d + t1) & M32, c, b, a, (t1 + S0 + ((a & b) ^ (a & c) ^ (b & c))) & M32
    return [(x + y) & M32 for x, y in zip(state, (a, b, c, d, e, f, g, h))]


def _sha256_resume(state, message):
    total = 64 + len(message)
    padded = bytes(message) + b'\x80' + b'\0' * ((56 - (total + 1) % 64) % 64) + (total * 8).to_bytes(8, 'big')
    mv = memoryview(padded); state = list(state)
    for i in range(0, len(padded), 64):
        state = _compress(state, mv[i:i + 64])
    return b''.join(x.to_bytes(4, 'big') for x in state)


def tag(covered):
    """The 32-byte integrity tag the game stores after the ciphertext."""
    return _sha256_resume(_OUTER, _sha256_resume(_INNER, covered))


def checksum(head):
    """Seeded joaat over signed header bytes, with the checksum field zeroed."""
    h = bytearray(head[:HEADER]); h[0x160:0x164] = bytes(4); x = _JOAAT_SEED
    for c in h:
        x = (x + (c - 256 if c > 127 else c)) & M32; x = (x + (x << 10)) & M32; x ^= x >> 6
    x = (x + (x << 3)) & M32; x ^= x >> 11
    return (x + (x << 15)) & M32


# ---- LZ4 raw block ----
def _lz4_block(src, expected):
    out = bytearray(); i = 0; n = len(src)
    while i < n:
        token = src[i]; i += 1
        length = token >> 4
        if length == 15:
            while True:
                if i >= n: raise AsavError('Truncated LZ4 length.')
                extra = src[i]; i += 1; length += extra
                if extra != 255: break
        if i + length > n: raise AsavError('LZ4 literal run past end of payload.')
        if len(out) + length > expected: raise AsavError('LZ4 output longer than the header says.')
        out += src[i:i + length]; i += length
        if i >= n: break
        if i + 2 > n: raise AsavError('Truncated LZ4 offset.')
        offset = src[i] | (src[i + 1] << 8); i += 2
        if not 0 < offset <= len(out): raise AsavError('Bad LZ4 match offset.')
        match = (token & 15) + 4
        if token & 15 == 15:
            while True:
                if i >= n: raise AsavError('Truncated LZ4 length.')
                extra = src[i]; i += 1; match += extra
                if extra != 255: break
        if len(out) + match > expected: raise AsavError('LZ4 output longer than the header says.')
        start = len(out) - offset
        if offset >= match:
            out += out[start:start + match]
        else:
            for k in range(match): out.append(out[start + k])
        if len(out) > expected: raise AsavError('LZ4 output longer than the header says.')
    if len(out) != expected: raise AsavError('LZ4 output size does not match the header.')
    return bytes(out)


def _lz4_len(out, v):
    while v >= 255:
        out.append(255); v -= 255
    out.append(v)


def lz4_compress(src, pure=False):
    """Raw LZ4 block (greedy, 64 KiB window). Uses the `lz4` package when installed."""
    if not pure:
        try:
            import lz4.block
            return lz4.block.compress(src, mode='high_compression', compression=9, store_size=False)
        except ImportError:
            pass
    n = len(src); out = bytearray(); anchor = i = 0; end = n - 5; limit = n - 12; table = {}
    while i < limit:
        key = src[i:i + 4]; ref = table.get(key); table[key] = i
        if ref is None or i - ref > 0xFFFF:
            i += 1; continue
        while i > anchor and ref > 0 and src[i - 1] == src[ref - 1]:
            i -= 1; ref -= 1
        j, r = i + 4, ref + 4
        while j + 32 <= end and src[j:j + 32] == src[r:r + 32]:
            j += 32; r += 32
        while j < end and src[j] == src[r]:
            j += 1; r += 1
        lit = src[anchor:i]; L, ml = len(lit), j - i - 4
        out.append((min(L, 15) << 4) | min(ml, 15))
        if L >= 15: _lz4_len(out, L - 15)
        out += lit; out += struct.pack('<H', i - ref)
        if ml >= 15: _lz4_len(out, ml - 15)
        if j - 2 > i: table[src[j - 2:j + 2]] = j - 2
        i = anchor = j
    lit = src[anchor:]; out.append(min(len(lit), 15) << 4)
    if len(lit) >= 15: _lz4_len(out, len(lit) - 15)
    return bytes(out + lit)


# ---- container ----
def header(data):
    if len(data) < HEADER or data[:4] != b'ASAV':
        raise AsavError('Not an ASAV file.')
    magic, a, b, mode, flags, size, payload, plain = struct.unpack_from('<4s7I', data, 0)
    end = struct.unpack_from('<I', data, 0x168)[0]
    if (a, b, mode, size) != (1, 1, 3, HEADER) or flags & ~(ENCRYPTED | INTEGRITY) or payload <= HEADER or plain <= HEADER:
        raise AsavError('Unsupported ASAV header.')
    if plain - HEADER > 64 * 1024 * 1024:
        raise AsavError('ASAV JSAV payload exceeds 64 MiB.')
    return {'payload_len': payload - HEADER, 'jsav_len': plain - HEADER, 'flags': flags, 'end': end,
            'counter': struct.unpack_from('<I', data, 0x20)[0],
            'checksum_ok': checksum(data) == struct.unpack_from('<I', data, 0x160)[0]}


def _body(data, info):
    end = info['end']; trailer = TAG if info['flags'] & (ENCRYPTED | INTEGRITY) else 0
    if not HEADER + trailer <= end <= len(data): raise AsavError('ASAV payload is truncated.')
    body = data[HEADER:end - trailer]
    if info['flags'] & ENCRYPTED:
        if not body or len(body) % 16: raise AsavError('ASAV ciphertext length is not a multiple of 16.')
        body = ctr(body)
        padding = body[-1]
        if not 1 <= padding <= 16 or body[-padding:] != bytes([padding]) * padding:
            raise AsavError('Invalid ASAV payload padding.')
        body = body[:-padding]
    if len(body) != info['payload_len']:
        raise AsavError('ASAV compressed size does not match the header.')
    return body


def verify(data):
    """Problems the game would see (empty list = header checksum and integrity tag are good)."""
    info = header(data); problems = []
    if not info['checksum_ok']: problems.append('header checksum does not match')
    end = info['end']
    trailer = TAG if info['flags'] & (ENCRYPTED | INTEGRITY) else 0
    if not HEADER + trailer < end <= len(data):
        problems.append('declared ASAV length does not fit the file')
    elif info['flags'] & INTEGRITY and not compare_digest(tag(data[:end - TAG]), data[end - TAG:end]):
        problems.append('integrity tag does not match')
    return problems


def decode(data):
    """ASAV bytes -> the JSAV bytes inside. Raises AsavError."""
    info = header(data)
    jsav = _lz4_block(_body(data, info), info['jsav_len'])
    if jsav[:4] != b'JSAV': raise AsavError('Decoded ASAV does not contain a JSAV save.')
    return jsav


def encode_story(jsav, template, name):
    """Rebuild an existing story slot using its authenticated ASAV template."""
    autosave = name.casefold() == 'memory.dat'
    header(template)
    slot = template[0x128:0x148].split(b'\0', 1)[0]
    if not autosave and slot.upper() != name.upper().encode('ascii'):
        raise AsavError(f'{name}: the ASAV header names a different manual slot.')
    return encode(jsav, template, autosave=autosave)


def encode(jsav, template, *, autosave=None, new_slot=None):
    """Build a signed ASAV holding `jsav`, taking every other header field from `template` (an ASAV of the same slot).

    Unchanged data reuses the template's own LZ4 block, so an unedited save comes back byte-identical. The physical
    size follows the game: manual slots end exactly at the logical end, and memory.dat retains its original tail (2 MiB).
    The result is decoded and verified before it is returned.
    """
    info = header(template)
    if info['flags'] != ENCRYPTED | INTEGRITY:
        raise AsavError('Template ASAV is not encrypted and signed; refusing to guess its layout.')
    problems = verify(template)
    if problems:
        raise AsavError('Invalid ASAV template: ' + ', '.join(problems))
    from storycheck import Save
    Save(jsav)
    if autosave is None:
        slot = template[0x128:0x148].split(b'\0', 1)[0]
        autosave = slot == b'SARC0015' and len(template) == 2 * 1024 * 1024
    comp = _body(template, info)
    if len(jsav) != info['jsav_len'] or _lz4_block(comp, info['jsav_len']) != jsav:
        comp = lz4_compress(jsav)
        if _lz4_block(comp, len(jsav)) != jsav: raise AsavError('LZ4 self-check failed.')
    pad = 16 - len(comp) % 16
    cipher = ctr(comp + bytes([pad]) * pad)
    head = bytearray(template[:HEADER])
    if new_slot is not None:
        if (autosave or len(new_slot) != 8 or not new_slot.startswith(b'SARC')
                or not new_slot[4:].isdigit()):
            raise AsavError('Invalid destination manual slot.')
        head[0x128:0x130] = new_slot
    struct.pack_into('<I', head, 0x18, HEADER + len(comp))
    struct.pack_into('<I', head, 0x1C, HEADER + len(jsav))
    struct.pack_into('<I', head, 0x168, HEADER + len(cipher) + TAG)
    struct.pack_into('<I', head, 0x160, checksum(head))
    covered = bytes(head) + cipher
    out = covered + tag(covered)
    if autosave:
        capacity = 2 * 1024 * 1024
        if len(template) != capacity or len(out) > capacity:
            raise AsavError('ASAV does not fit the 2 MiB autosave container.')
        out += template[len(out):capacity]
    if verify(out) or decode(out) != jsav: raise AsavError('Re-encoded ASAV failed its own check.')
    return out
