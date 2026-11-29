"""Repack level 14 and 16 sprites from the Japanese disc into the level 16 bank."""

import struct
from collections import defaultdict, deque
from struct import pack


def encode(data):
    data = bytes(data)
    chains = defaultdict(lambda: deque(maxlen=32))
    tokens = []
    p = 0
    while p < len(data):
        best = 0
        dist = 0
        key = data[p : p + 3]
        if len(key) == 3:
            for old in reversed(chains[key]):
                d = p - old
                if d > 4095:
                    break
                n = 3
                while n < 263 and p + n < len(data) and data[old + n] == data[p + n]:
                    n += 1
                if n > best:
                    best = n
                    dist = d
                if n == 263:
                    break
        if best >= 3:
            if best >= 8:
                code = bytes([0x50 | (dist >> 8), dist & 255, best - 8])
            else:
                code = bytes([((best - 3) << 4) | (dist >> 8), dist & 255])
            tokens.append((1, code))
            end = p + best
        else:
            tokens.append((0, data[p : p + 1]))
            end = p + 1
        while p < end:
            if p + 3 <= len(data):
                chains[data[p : p + 3]].append(p)
            p += 1
    tokens.append((1, b"\0\0"))
    out = bytearray()
    for i in range(0, len(tokens), 8):
        t = tokens[i : i + 8]
        out.append(sum(flag << j for j, (flag, _) in enumerate(t)))
        for _, b in t:
            out += b
    return bytes(out)


def upload(pixels, x, y):
    h = len(pixels)
    w = len(pixels[0])
    ww = ((w + 7) // 8) * 2
    ps = []
    # PsyQ SetDrawLoad disables packets with 13 or more pixel DWORDs.
    # Every packet therefore carries at most 24 VRAM words, with even width.
    rows = max(1, 24 // ww)
    for yy in range(0, h, rows):
        hh = min(rows, h - yy)
        for left in range(0, ww, 24):
            chunk = min(24, ww - left)
            raw = bytearray()
            for row in pixels[yy : yy + hh]:
                padded = row + bytes(ww * 4 - len(row))
                part = padded[left * 4 : (left + chunk) * 4]
                raw += bytes(
                    part[i] | (part[i + 1] << 4) for i in range(0, len(part), 2)
                )
            raw += bytes((-len(raw)) % 4)
            size = 16 + len(raw) + 4
            assert (chunk * hh + 1) // 2 < 13
            ps.append(
                pack("<II4H", size // 4 << 24, 0xA0000000, x + left, y + yy, chunk, hh)
                + raw
                + pack("<I", 0x01000000)
            )
    return pack("<I", len(ps)) + b"".join(ps)


def decode(data, offset):
    p = offset
    out = bytearray()
    while True:
        flags = data[p]
        p += 1
        for bit in range(8):
            if not (flags >> bit) & 1:
                out.append(data[p])
                p += 1
                continue
            a = data[p]
            p += 1
            if a >= 96:
                d = 256 - a
                n = 2
            else:
                n = a >> 4
                d = ((a & 15) << 8) | data[p]
                p += 1
                if not d:
                    return bytes(out)
                if n == 5:
                    n = 8 + data[p]
                    p += 1
                else:
                    n += 3
            assert 0 < d <= len(out)
            for _ in range(n):
                out.append(out[-d])


def packets(b):
    count = struct.unpack_from("<I", b)[0]
    p = 4
    for _ in range(count):
        tag, code = struct.unpack_from("<II", b, p)
        x, y, w, h = struct.unpack_from("<4H", b, p + 8)
        size = (tag >> 24) * 4
        assert code == 0xA0000000 and size >= 16 + w * h * 2 and p + size <= len(b)
        yield x, y, w, h, b[p + 16 : p + 16 + w * h * 2]
        p += size
    assert p == len(b)


def load(assets, name):
    h = assets[name + ".HDR"]
    d = assets[name + ".DAT"]
    tp = assets[name + ".TP"]
    v = list(struct.unpack_from("<8I2H4B", h))
    frames = [struct.unpack_from("<III", h, v[3] + i * 12) for i in range(v[8])]
    vram = bytearray(1024 * 512 * 2)
    dx = (v[5] & 15) * 64
    dy = (v[5] >> 4) * 256
    p = 0
    for ty in range(v[11]):
        for tx in range(v[10]):
            for y in range(256):
                at = ((dy + ty * 256 + y) * 1024 + dx + tx * 64) * 2
                vram[at : at + 128] = tp[p : p + 128]
                p += 128
    assert p == len(tp)
    creatures = []
    p = v[1]
    for _ in range(v[7]):
        start = p
        n = struct.unpack_from("<I", h, p)[0]
        p += 4
        for __ in range(n):
            p += (12 + h[p + 2] + 3) & ~3
        creatures.append(h[start:p])
    assert p == v[0]
    return h, d, v, frames, vram, creatures


def resident_rect(fr):
    off, flags, wh = fr
    u = off & 255
    vv = (off >> 8) & 255
    tpage = off >> 16
    x = (tpage & 15) * 64 * 4 + u
    y = ((tpage >> 4) & 1) * 256 + vv
    w = wh & 511
    h = (wh >> 9) & 511
    if flags & (1 << 25):
        w, h = h, w
    assert u + w <= 256 and vv + h <= 256
    return x, y, w, h


def pixel(vram, x, y):
    b = vram[(y * 1024 * 4 + x) // 2]
    return (b >> (4 * (x & 1))) & 15


def get_sprite(fr, d, vram):
    off, flags, wh = fr
    w = wh & 511
    h = (wh >> 9) & 511
    if flags & (1 << 26):
        x, y, w, h = resident_rect(fr)
        return [
            bytes(pixel(vram, x + xx, y + yy) for xx in range(w)) for yy in range(h)
        ], bool(flags & (1 << 25))
    b = decode(d, off + 2)
    assert len(b) == struct.unpack_from("<H", d, off)[0]
    ps = list(packets(b))
    x, y = ps[0][:2]
    image = bytearray(1024 * 512 * 2)
    for xx, yy, ww, hh, raw in ps:
        assert (
            x <= xx and y <= yy and xx + ww <= x + (w + 3) // 4 + 1 and yy + hh <= y + h
        )
        for row in range(hh):
            at = ((yy + row) * 1024 + xx) * 2
            image[at : at + ww * 2] = raw[row * ww * 2 : (row + 1) * ww * 2]
    return [
        bytes(pixel(image, x * 4 + xx, y + yy) for xx in range(w)) for yy in range(h)
    ], False


def canonical(pix, rot):
    if not rot:
        return pix
    return [
        bytes(pix[len(pix) - 1 - x][y] for x in range(len(pix)))
        for y in range(len(pix[0]))
    ]


class Packer:
    def __init__(self):
        self.free = [(320 + 64 * i, 256, 64, 256) for i in range(11)]

    def occupy(self, x, y, w, h):
        result = []
        for a, b, c, d in self.free:
            if x >= a + c or a >= x + w or y >= b + d or b >= y + h:
                result.append((a, b, c, d))
                continue
            if x > a:
                result.append((a, b, x - a, d))
            if x + w < a + c:
                result.append((x + w, b, a + c - x - w, d))
            if y > b:
                result.append((a, b, c, y - b))
            if y + h < b + d:
                result.append((a, y + h, c, b + d - y - h))
        result = list(dict.fromkeys(result))
        self.free = [
            r
            for r in result
            if not any(
                r != s
                and r[0] >= s[0]
                and r[1] >= s[1]
                and r[0] + r[2] <= s[0] + s[2]
                and r[1] + r[3] <= s[1] + s[3]
                for s in result
            )
        ]

    def fit(self, w, h):
        choices = []
        for x, y, ww, hh in self.free:
            for rw, rh, rot in [((w + 3) // 4, h, False), ((h + 3) // 4, w, True)]:
                if rw <= ww and rh <= hh:
                    choices.append(
                        (
                            (min(ww - rw, hh - rh), max(ww - rw, hh - rh), y, x),
                            x,
                            y,
                            rw,
                            rh,
                            rot,
                        )
                    )
        if not choices:
            return None
        _, x, y, w, h, rot = min(choices)
        self.occupy(x, y, w, h)
        return x, y, w, h, rot


def build_graphics(assets):
    oh, od, ov, ofs, oram, oc = load(assets, "M16D")
    dh, dd, dv, dfs, dram, dc = load(assets, "M14QB")
    pals = [oh[40 + i * 4 : 44 + i * 4] for i in range(10)]
    pals.append(struct.pack("<HH", 1, (256 << 6) | (384 >> 4)))
    pr = Packer()
    vram = bytearray(len(oram))
    scratch = (352, 258, 28, 98)
    pr.occupy(*scratch)

    def palxy(p):
        marker, clut = struct.unpack("<HH", p)
        assert marker == 1
        return (clut & 63) * 16, clut >> 6

    for i, p in enumerate(pals):
        x, y = palxy(p)
        pr.occupy(x, y, 16, 1)
        src = oram
        sx, sy = x, y
        if i in (6, 10):
            donor = 1 if i == 6 else 2
            sx, sy = palxy(dh[dv[2] + 4 * donor : dv[2] + 4 * donor + 4])
            src = dram
        vram[(y * 1024 + x) * 2 : (y * 1024 + x) * 2 + 32] = src[
            (sy * 1024 + sx) * 2 : (sy * 1024 + sx) * 2 + 32
        ]
    originals = (
        [(ofs[i], od, oram, "original", i) for i in range(127)]
        + [(dfs[i], dd, dram, "knight", i) for i in range(84, 169)]
        + [(ofs[i], od, oram, "original", i) for i in range(235, 316)]
    )
    original_offsets = sorted({f[0] for f in ofs if not f[1] & (1 << 26)} | {len(od)})
    items = []
    for i, (fr, data, vr, kind, source) in enumerate(originals):
        pix, rot = get_sprite(fr, data, vr)
        pix = canonical(pix, rot)
        w = len(pix[0])
        h = len(pix)
        packet = upload(pix, *scratch[:2])
        compressed = struct.pack("<H", len(packet)) + encode(packet)
        # Keep the retail encoder's smaller packets whenever they can be reused intact.
        if kind == "original" and not fr[1] & (1 << 26):
            oldpacket = decode(od, fr[0] + 2)
            ps = list(packets(oldpacket))
            assert ps[0][:2] == scratch[:2]
            end = original_offsets[original_offsets.index(fr[0]) + 1]
            old = od[fr[0] : end]
            if len(old) < len(compressed):
                packet = oldpacket
                compressed = old
        assert decode(compressed, 2) == packet
        items.append(
            {
                "i": i,
                "fr": fr,
                "pix": pix,
                "packet": packet,
                "compressed": compressed,
                "kind": kind,
                "source": source,
                "area": min((w + 3) // 4 * h, (h + 3) // 4 * w),
            }
        )
    allocations = {}
    # Every action/direction needs a resident pose for the renderer's upload budget.
    # The retail banks guarantee fallback availability; a rebuilt bank must too.
    groups = []

    def add_groups(creature, delta):
        pos = 4
        for _ in range(struct.unpack_from("<I", creature)[0]):
            base, nf, np = struct.unpack_from("<HBB", creature, pos)
            dirs = creature[pos + 4 : pos + 12]
            ranks = {d: i for i, d in enumerate(sorted(set(dirs)))}
            remap = creature[pos + 12 : pos + 12 + nf]
            for dr in range(8):
                groups.append({base + delta + ranks[dirs[dr]] * np + a for a in remap})
            pos += (12 + nf + 3) & ~3

    add_groups(oc[0], 0)
    add_groups(dc[1], 43)
    add_groups(oc[2], -23)
    required = set()
    for group in sorted(groups, key=len):
        if not group & required:
            required.add(
                min(
                    group,
                    key=lambda i: (items[i]["area"], -len(items[i]["compressed"])),
                )
            )
    for i in sorted(required, key=lambda i: items[i]["area"], reverse=True):
        it = items[i]
        rect = pr.fit(len(it["pix"][0]), len(it["pix"]))
        assert rect is not None, ("mandatory fallback does not fit", i)
        allocations[i] = rect
    # Save the most compressed-data bytes per VRAM word; packing uses both orientations.
    power = 0.9
    for it in sorted(
        items, key=lambda t: len(t["compressed"]) / (t["area"] ** power), reverse=True
    ):
        if it["i"] in allocations:
            continue
        rect = pr.fit(len(it["pix"][0]), len(it["pix"]))
        if rect:
            allocations[it["i"]] = rect
    assert all(group & allocations.keys() for group in groups)
    nd = bytearray()
    nfs = []
    resident = 0
    for it in items:
        i = it["i"]
        off, flags, wh = it["fr"]
        pal = (flags >> 16) & 255
        if it["kind"] == "knight":
            pal = {1: 6, 2: 10}[pal]
        flags = (flags & ~((255 << 16) | (1 << 25) | (1 << 26) | (3 << 27))) | (
            pal << 16
        )
        if i in allocations:
            x, y, ww, hh, rot = allocations[i]
            pix = it["pix"]
            resident += 1
            if rot:
                pix = [
                    bytes(pix[yy][len(pix[0]) - 1 - xx] for yy in range(len(pix)))
                    for xx in range(len(pix[0]))
                ]
            assert len(pix) == hh and (len(pix[0]) + 3) // 4 == ww
            for yy, row in enumerate(pix):
                for xx, val in enumerate(row):
                    p = ((y + yy) * 4096 + x * 4 + xx) // 2
                    shift = 4 * (xx & 1)
                    vram[p] = (vram[p] & ~(15 << shift)) | (val << shift)
            off = (
                ((x % 64) * 4)
                | ((y % 256) << 8)
                | ((((y // 256) << 4) | (x // 64)) << 16)
            )
            flags |= 1 << 26
            if rot:
                flags |= 1 << 25
        else:
            off = len(nd)
            nd += it["compressed"]
            nd += bytes((-len(nd)) % 4)
            flags |= 2 << 27
        nfs.append((off, flags, wh))
    # Validate all DMA upload packets against the retail SetDrawLoad limit.
    for off, flags, wh in nfs:
        if not flags & (1 << 26):
            for x, y, ww, hh, _ in packets(decode(nd, off + 2)):
                assert (
                    (ww * hh + 1) // 2 < 13
                    and 352 <= x
                    and x + ww <= 380
                    and 258 <= y
                    and y + hh <= 356
                )
    # Verify every physical image, including rotated and compressed representations.
    for it, fr in zip(items, nfs):
        pix, rot = get_sprite(fr, nd, vram)
        assert canonical(pix, rot) == it["pix"], it["i"]
    # Verify no resident image intersects palettes, dynamic uploads or another image.
    rects = (
        [scratch]
        + [(*palxy(p), 16, 1) for p in pals]
        + [r[:4] for r in allocations.values()]
    )
    for i, (x, y, w, h) in enumerate(rects):
        for xx, yy, ww, hh in rects[:i]:
            assert x + w <= xx or xx + ww <= x or y + h <= yy or yy + hh <= y

    def remap(cr, delta):
        cr = bytearray(cr)
        p = 4
        for _ in range(struct.unpack_from("<I", cr)[0]):
            base = struct.unpack_from("<H", cr, p)[0]
            struct.pack_into("<H", cr, p, base + delta)
            p += (12 + cr[p + 2] + 3) & ~3
        return bytes(cr)

    cs = [oc[0], remap(dc[1], 43), remap(oc[2], -23)]
    nv = ov[:]
    nv[9] = 11
    nv[8] = 293
    nv[2] = 40
    nv[3] = 84
    nv[1] = 84 + 293 * 12
    nv[0] = nv[1] + sum(map(len, cs))
    nh = (
        struct.pack("<8I2H4B", *nv)
        + b"".join(pals)
        + b"".join(struct.pack("<III", *f) for f in nfs)
        + b"".join(cs)
        + oh[ov[0] :]
    )
    tp = bytearray()
    for page in range(11):
        for row in range(256):
            at = ((256 + row) * 1024 + 320 + page * 64) * 2
            tp += vram[at : at + 128]
    return {"M16D.HDR": nh, "M16D.DAT": bytes(nd), "M16D.TP": bytes(tp)}
