"""EDC/ECC for raw PlayStation Mode 2 Form 1 sectors."""
import struct

def tables():
    forward, backward, edc = [0]*256, [0]*256, [0]*256
    for i in range(256):
        j = (i << 1) ^ (0x11d if i & 0x80 else 0)
        forward[i] = j
        backward[i ^ j] = i
        value = i
        for _ in range(8):
            value = (value >> 1) ^ (0xd8018001 if value & 1 else 0)
        edc[i] = value
    return forward, backward, edc

F, B, E = tables()
def ecc(source, major_count, minor_count, major_mult, minor_inc):
    size = major_count * minor_count
    result = bytearray(major_count * 2)
    for major in range(major_count):
        index = (major >> 1) * major_mult + (major & 1)
        a = b = 0
        for _ in range(minor_count):
            value = source[index]
            index = (index + minor_inc) % size
            a ^= value; b ^= value; a = F[a]
        a = B[F[a] ^ b]
        result[major] = a
        result[major + major_count] = a ^ b
    return result

def regenerate(raw):
    raw = bytearray(raw)
    if len(raw) != 2352 or raw[15] != 2 or raw[18] & 0x20:
        raise ValueError('expected Mode 2 Form 1 sector')
    value = 0
    for byte in raw[16:2072]:
        value = (value >> 8) ^ E[(value ^ byte) & 255]
    struct.pack_into('<I', raw, 2072, value)
    header = raw[12:16]
    raw[12:16] = bytes(4)
    raw[2076:2248] = ecc(raw[12:2076], 86, 24, 2, 86)
    raw[2248:2352] = ecc(raw[12:2248], 52, 43, 86, 88)
    raw[12:16] = header
    return raw
