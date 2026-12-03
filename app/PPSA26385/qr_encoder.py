#!/usr/bin/env python3
"""
Compact pure-Python QR Code encoder (Version 1-10, EC Level M, Byte mode).
Zero external dependencies — works offline on any Python 3.x runtime.

Usage:
    from qr_encoder import encode_qr, ascii_qr
    w, h, pixels = encode_qr("https://example.com", "/tmp/qr.png", size=400)
    print(ascii_qr("https://example.com"))
"""

import struct, zlib
from pathlib import Path

# ── Galois Field (GF(256)) tables ─────────────────────────────────────────────
_EXP = list(range(256))
_LOG = [0] * 256
_v = 1
for _i in range(1, 256):
    _v = (_v << 1) ^ ((_v >> 7) * 0x11D)
    _EXP[_i] = _v
    _LOG[_v] = _i

def _gmul(a, b):
    return 0 if a == 0 or b == 0 else _EXP[(_LOG[a] + _LOG[b]) % 255]

def _poly_mul(p, q):
    r = [0] * (len(p) + len(q) - 1)
    for i, a in enumerate(p):
        if a:
            for j, b in enumerate(q):
                r[i+j] ^= _gmul(a, b)
    return r

def _rs_encode(msg, nsym):
    gen = [1]
    root = 1
    for _ in range(nsym):
        gen = _poly_mul(gen, [1, root])
        root = _gmul(root, 2)
    res = list(msg) + [0] * nsym
    for i in range(len(msg)):
        c = res[i]
        if c:
            for j in range(1, len(gen)):
                res[i+j] ^= _gmul(gen[j], c)
    return res[len(msg):]


# ── QR Capacity Tables (Version 1-10, EC Level M) ────────────────────────────
# Each entry: (num_data_codeword_blocks, data_codewords_per_block, ec_codewords_per_block)
# For versions with multiple groups, there are multiple tuples.
_EC_TABLE = {
    1:  [(1, 19, 7)],
    2:  [(1, 34, 10)],
    3:  [(1, 55, 15)],
    4:  [(1, 80, 20)],
    5:  [(1, 108, 26)],
    6:  [(2, 68, 18)],
    7:  [(2, 78, 20), (4, 64, 18)],
    8:  [(2, 97, 24), (2, 77, 22)],
    9:  [(2, 116, 28), (4, 92, 24)],
    10: [(2, 136, 34), (4, 108, 28)],
}

def _total_data_bytes(version):
    return sum(n * d for n, d, _ in _EC_TABLE[version])

def _find_version(data_bytes):
    # mode indicator (4 bits) + char count (8 bits v1-9, 16 v10+) + data + terminator
    for v in range(1, 11):
        cc_bits = 8 if v <= 9 else 16
        needed = data_bytes * 8 + 4 + cc_bits + 1
        cap = _total_data_bytes(v) * 8
        if needed <= cap:
            return v
    raise ValueError(f"Data too long ({data_bytes} bytes)")


# ── Finder patterns, timing, alignment ────────────────────────────────────────
_FINDER = [
    [1,1,1,1,1,1,1,0,1,0,1,0,1,0,1,1,1,1,1,1,1],
    [1,0,0,0,0,0,1,0,1,0,1,0,1,0,0,0,0,0,1],
    [1,0,1,1,1,0,1,0,0,0,1,0,1,0,1,1,1,0,1],
    [1,0,1,1,1,0,1,0,1,0,1,0,1,0,1,1,1,0,1],
    [1,0,1,1,1,0,1,0,0,0,1,0,1,0,1,1,1,0,1],
    [1,0,0,0,0,0,1,0,1,0,1,0,1,0,0,0,0,0,1],
    [1,1,1,1,1,1,1,0,1,0,1,0,1,0,1,1,1,1,1],
]

_ALIGN = {
    2:[6,18], 3:[6,22], 4:[6,26], 5:[6,30], 6:[6,34],
    7:[6,22,38], 8:[6,24,42], 9:[6,26,46], 10:[6,28,50],
}

_FORMAT_BITS = [
    0x5412,0x5125,0x5E7C,0x5B4B,0x45F9,0x40CE,0x4F97,0x4AA0,
    0x77C4,0x72F3,0x7DAE,0x7899,0x662B,0x631C,0x6C45,0x6972,
]

_MASK_FNS = [
    lambda r,c: (r+c)%2==0,
    lambda r,c: r%2==0,
    lambda r,c: c%3==0,
    lambda r,c: (r+c)%3==0,
    lambda r,c: (r//2+c//3)%2==0,
    lambda r,c: (r*c)%2+(r*c)%3==0,
    lambda r,c: ((r*c)%2+((r*c)%3))%2==0,
    lambda r,c: ((r+c)%2+((r*c)%3))%2==0,
]

def _size(v): return 17 + 4 * v


# ── Build matrix ──────────────────────────────────────────────────────────────
def _build_matrix(version):
    s = _size(version)
    mat = [[None]*s for _ in range(s)]
    return mat

def _place_finders(mat, s):
    for (oy, ox) in [(0,0), (0,s-7), (s-7,0)]:
        for dy in range(7):
            for dx in range(7):
                mat[oy+dy][ox+dx] = _FINDER[dy][dx]

def _place_timing(mat, s):
    for i in range(6, s-6):
        v = i % 2
        mat[6][i] = v
        mat[i][6] = v

def _place_align(mat, s):
    positions = []
    for v in range(2, 11):
        if _size(v) == s:
            positions = _ALIGN.get(v, [])
            break
    for ay in positions:
        for ax in positions:
            if (ax < 9 and ay < 9) or (ax < 9 and ay > s-9) or (ax > s-9 and ay < 9):
                continue
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    mat[ay+dy][ax+dx] = 1 if abs(dx)==2 or abs(dy)==2 or (dx==0 and dy==0) else 0

def _reserve_format(mat, s):
    reserved = set()
    for i in range(9):
        reserved.add((8, i))
        reserved.add((i, 8))
    reserved.add((8, s-1))
    for i in range(7, -1, -1):
        reserved.add((8, i))
        reserved.add((i, 8))
    reserved.add((8, s-8))
    for i in range(s-8, s):
        reserved.add((i, 8))
    for x,y in reserved:
        if 0 <= x < s and 0 <= y < s and mat[y][x] is None:
            mat[y][x] = -1

def _dark_module(mat, s):
    mat[s-8][8] = 1

def _is_reserved(x, y, mat):
    return mat[y][x] is not None and mat[y][x] != 0

def _place_bits(mat, bits, s):
    upward = True
    x = s - 1
    bi = 0
    while x >= 0:
        if x == 6:
            x -= 1
        ys = range(s-1, -1, -1) if upward else range(s)
        for y in ys:
            for dx in (0, -1):
                xx = x + dx
                if 0 <= xx < s and not _is_reserved(xx, y, mat):
                    mat[y][xx] = bits[bi] if bi < len(bits) else 0
                    bi += 1
        upward = not upward
        x -= 2


# ── Encoding ──────────────────────────────────────────────────────────────────
def _encode_text(text):
    data = text.encode('utf-8')
    version = _find_version(len(data))
    cc_bits = 8 if version <= 9 else 16

    bits = []
    # Mode: byte = 0100
    bits.extend([0,1,0,0])
    # Character count
    bits.extend([(len(data) >> (cc_bits-1-i)) & 1 for i in range(cc_bits)])
    # Data
    for b in data:
        bits.extend([(b >> (7-i)) & 1 for i in range(8)])
    # Terminator
    for _ in range(min(4, cc_bits - (len(bits) % 8))):
        bits.append(0)
    # Pad to byte boundary
    while len(bits) % 8:
        bits.append(0)
    # Pad codewords
    pad_pattern = [0xEC, 0x11]
    pi = 0
    total_cap = _total_data_bytes(version) * 8
    while len(bits) < total_cap:
        bits.append(pad_pattern[pi])
        pi ^= 1
    bits = bits[:total_cap]
    return bits, version


def _interleave(bits, version):
    groups = []
    offset = 0
    for num_blocks, data_len, ec_len in _EC_TABLE[version]:
        for _ in range(num_blocks):
            chunk = bits[offset:offset + data_len*8]
            groups.append((chunk, ec_len * 8))
            offset += data_len * 8

    # Interleave data codewords bit-by-bit
    max_dl = max(len(d) for d, _ in groups)
    result = []
    for bi in range(max_dl):
        for d, _ in groups:
            if bi < len(d):
                result.append(d[bi])

    # Append EC codewords per group
    for d, eclen in groups:
        ec = _rs_encode(list(d), eclen // 8)
        for ew in ec:
            result.extend([(ew >> (7-i)) & 1 for i in range(8)])
    return result


# ── Masking & penalty ─────────────────────────────────────────────────────────
def _apply_mask(mat, mask, s):
    fn = _MASK_FNS[mask]
    for y in range(s):
        for x in range(s):
            if mat[y][x] in (0, -1):
                continue
            if fn(y, x):
                mat[y][x] = 1 - mat[y][x]

def _penalty(mat, s):
    score = 0
    # Rule 1: consecutive same-color cells in row/column
    for y in range(s):
        run = 1
        for x in range(1, s):
            if mat[y][x] == mat[y][x-1]:
                run += 1
                if run == 5: score += 3
                elif run > 5: score += 1
            else: run = 1
    for x in range(s):
        run = 1
        for y in range(1, s):
            if mat[y][x] == mat[y-1][x]:
                run += 1
                if run == 5: score += 3
                elif run > 5: score += 1
            else: run = 1
    # Rule 2: 2×2 same-color blocks
    for y in range(s-1):
        for x in range(s-1):
            if mat[y][x] == mat[y][x+1] == mat[y+1][x] == mat[y+1][x+1]:
                score += 3
    # Rule 3: finder-like patterns
    p1 = [1,0,1,1,1,0,1,0,0,0,1]
    p2 = [0,0,0,1,0,1,1,1,0,1,1]
    for y in range(s):
        for x in range(s-10):
            row = [mat[y][x+i] for i in range(11)]
            if row == p1 or row == p2: score += 40
    for x in range(s):
        for y in range(s-10):
            col = [mat[y+i][x] for i in range(11)]
            if col == p1 or col == p2: score += 40
    # Rule 4: dark/light proportion
    dark = sum(sum(row) for row in mat if row[0] != -1)
    pct = dark * 100 // (s * s)
    score += abs(pct - 50) // 5 * 5
    return score

def _place_format(mat, mask, s):
    fmt = _FORMAT_BITS[mask]
    bits = [(fmt >> i) & 1 for i in range(14)][::-1]
    # Around top-left finder
    positions_h = [
        (8,0),(8,1),(8,2),(8,3),(8,4),(8,5),(8,7),(8,8),
        (7,8),(5,8),(4,8),(3,8),(2,8),(1,8),(0,8),
    ]
    positions_v = [
        (8,s-1),(8,s-2),(8,s-3),(8,s-4),(8,s-5),(8,s-6),(8,s-7),
        (s-7,8),(s-6,8),(s-5,8),(s-4,8),(s-3,8),(s-2,8),(s-1,8),
    ]
    for i,(x,y) in enumerate(positions_h):
        mat[y][x] = bits[i] if i < len(bits) else 0
    for i,(x,y) in enumerate(positions_v):
        mat[y][x] = bits[i] if i < len(bits) else 0


# ── Public API ────────────────────────────────────────────────────────────────
def encode_qr(text, filename=None, size=400, quiet=4):
    """
    Encode text into a QR code. Writes PNG to filename if given.
    Returns (width, height, pixel_grid).
    """
    bits, version = _encode_text(text)
    interleaved = _interleave(bits, version)
    s = _size(version)

    best_score, best_mat, best_mask = float('inf'), None, 0

    for mask in range(8):
        mat = _build_matrix(version)
        _place_finders(mat, s)
        _place_timing(mat, s)
        _place_align(mat, s)
        _reserve_format(mat, s)
        _dark_module(mat, s)
        _place_bits(mat, interleaved, s)
        _apply_mask(mat, mask, s)
        _place_format(mat, mask, s)

        # Replace None (reserved) with 0
        for y in range(s):
            for x in range(s):
                if mat[y][x] is None:
                    mat[y][x] = 0

        score = _penalty(mat, s)
        if score < best_score:
            best_score = score
            best_mask = mask
            best_mat = [row[:] for row in mat]

    mat = best_mat

    # Add quiet zone
    full = s + 2 * quiet
    pixels = []
    for y in range(full):
        row = []
        for x in range(full):
            if quiet <= x < quiet+s and quiet <= y < quiet+s:
                row.append(mat[y-quiet][x-quiet])
            else:
                row.append(1)  # white border
        pixels.append(row)

    if filename:
        _write_png(str(filename), pixels, full, size)

    return full, full, pixels


def _write_png(path, pixels, cell_size, target_px):
    scale = max(1, target_px // cell_size)
    rows = []
    for y in range(cell_size):
        line = bytearray()
        for x in range(cell_size):
            val = 255 if pixels[y][x] == 1 else 0
            for _dy in range(scale):
                for _dx in range(scale):
                    nx = min(x * scale + _dx, cell_size - 1)
                    ny = min(y * scale + _dy, cell_size - 1)
                    line.append(255 if pixels[ny][nx] == 1 else 0)
        rows.append(b'\x00' + bytes(line))

    raw = b''.join(rows)
    ihdr = struct.pack('>IIBBBBB', cell_size*scale, cell_size*scale, 8, 0, 0, 0, 0)
    idat = zlib.compress(raw, 9)
    def chunk(name, data):
        c = name + data
        return struct.pack('>I', len(data)) + c + struct.pack('>I', zlib.crc32(c) & 0xffffffff)
    sig = b'\x89PNG\r\n\x1a\n'
    with open(path, 'wb') as f:
        f.write(sig)
        f.write(chunk(b'IHDR', ihdr))
        f.write(chunk(b'IDAT', idat))
        f.write(chunk(b'IEND', b''))


def ascii_qr(text, max_width=50):
    w, h, pix = encode_qr(text)
    scale = max(1, max_width // w)
    lines = []
    for y in range(0, h, scale):
        line = ""
        for x in range(0, w, scale):
            line += "█" if pix[y][x] == 1 else " "
        lines.append(line.rstrip())
    return "\n".join(lines)


if __name__ == "__main__":
    import sys
    txt = sys.argv[1] if len(sys.argv) > 1 else "https://example.com/test?code=ABC123"
    out = sys.argv[2] if len(sys.argv) > 2 else "/tmp/qr_test.png"
    w, h, p = encode_qr(txt, out)
    print(f"QR written → {out}  ({w}×{h}px)")
    print(f"File size: {Path(out).stat().st_size} bytes")
    print("\nPreview:")
    print(ascii_qr(txt))
