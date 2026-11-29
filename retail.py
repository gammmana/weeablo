"""Prepare a temporary xdelta source using assets from the verified SLPS-01416 BIN.

The custom build relocated LUMP and repacked the last dungeon's graphics and
sound. Recreate those bytes locally so the patch can copy them from the player.
"""
import shutil
import struct

from cdrom import regenerate
from roster import build_graphics

SECTOR = 2352
DATA = 2048
# Extents of the single supported pressing, verified before this code is called.
LUMP = 81599
LUMP_SECTORS = 31990
DIRECTORY = 113589
RELOCATED = 164706


def extent(image, lba, size):
    image.seek(lba * SECTOR)
    return b''.join(image.read(SECTOR)[24:2072] for _ in range((size + DATA - 1) // DATA))[:size]


def sector_address(lba):
    minutes, rest = divmod(lba + 150, 4500)
    seconds, frames = divmod(rest, 75)
    return bytes(16 * (v // 10) + v % 10 for v in (minutes, seconds, frames))


def store(image, lba, payload):
    for offset in range(0, len(payload), DATA):
        pos = (lba + offset // DATA) * SECTOR
        image.seek(pos)
        existing = image.read(SECTOR)
        raw = bytearray(existing)
        if not existing:
            raw = bytearray(SECTOR)
            raw[1:11] = b'\xff' * 10
            raw[12:15] = sector_address(lba + offset // DATA)
            raw[15] = 2
            raw[18] = raw[22] = 8
        data = payload[offset:offset + DATA]
        if not existing or raw[24:24+len(data)] != data:
            raw[24:24+len(data)] = data
            image.seek(pos)
            image.write(regenerate(raw))


def sound_bank(assets):
    def samples(level):
        data = assets[f'LEVEL{level}.BNK']
        for sound, offset, length, pitch in struct.iter_unpack('<H2xIHH', assets[f'LEVEL{level}.BOF']):
            yield sound, (data[offset:offset + length], pitch)

    donors = dict(samples(15))
    directory, bank = bytearray(), bytearray()
    for sound, (sample, pitch) in samples(16):
        if 869 <= sound <= 872:
            sound += 80
            sample, pitch = donors[sound]
        bank.extend(bytes(-len(bank) % 16))
        directory.extend(struct.pack('<H2xIHH', sound, len(bank), len(sample), pitch))
        bank.extend(sample)
    return {'LEVEL16.BOF': directory, 'LEVEL16.BNK': bank}


def prepare(source, basis):
    with source.open('rb') as original, basis.open('x+b') as image:
        shutil.copyfileobj(original, image, 1024 * 1024)
        directory = extent(original, DIRECTORY, 25308)
        entries = {}
        for index in range(struct.unpack_from('<I', directory, 4)[0]):
            offset, length, name = struct.unpack_from('<II12s', directory, 8 + index * 20)
            entries[name.rstrip(b'\0').decode('ascii')] = (offset, length)

        def read(name):
            offset, length = entries[name]
            if offset % DATA:
                raise ValueError(f'Unexpected unaligned retail asset {name}')
            return extent(original, LUMP + offset // DATA, length + 4)[4:]

        def write(bank, name, data):
            offset = entries[name][0] if name != 'M16D.DAT' else LUMP_SECTORS * DATA
            store(image, bank + offset // DATA, struct.pack('<I', sum(data) & 0xffffffff) + data)

        # Copy pristine sectors, updating the CD timecode. Mode 2 Form 1 parity
        # excludes the address. The last retail sector has a distinct subheader.
        original.seek(LUMP * SECTOR)
        for index in range(LUMP_SECTORS):
            raw = bytearray(original.read(SECTOR))
            raw[12:15] = sector_address(RELOCATED + index)
            if raw[16:24] != b'\x00\x00\x08\x00' * 2:
                raw[16:24] = b'\x00\x00\x08\x00' * 2
                raw = regenerate(raw)
            image.write(raw)

        # Same fixed-width normalization as the English build. Each copy of
        # the databases in the BIN must come from the original Japanese disc.
        main = read('MAINTXT.ENG').replace(b'Fran\xe7ais\0', b'French\0\0\0')
        main = main.replace(b'\x93\xfa\x96{\x8c\xea\0', b'Japan\0\0')
        books = read('BACKTXT.ENG')
        start = struct.unpack_from('<I', books)[0]
        books = books[:start] + books[start:].replace(b'\x91', b"'").replace(b'\x92', b"'")
        for bank in (LUMP, RELOCATED):
            write(bank, 'MAINTXT.ENG', main)
            write(bank, 'BACKTXT.ENG', books)

        assets = {name: read(name) for name in entries if name.split('.')[0] in
                  ('M14QB', 'M16D', 'LEVEL15', 'LEVEL16') and
                  name.split('.')[-1] in ('TP', 'DAT', 'HDR', 'BNK', 'BOF')}
        replacements = {**build_graphics(assets), **sound_bank(assets)}
        for name, payload in replacements.items():
            write(RELOCATED, name, payload)
