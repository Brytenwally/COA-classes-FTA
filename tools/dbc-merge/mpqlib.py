"""Minimal MPQ reader and writer for the client patch (no extra packages).

Reader: format versions 1 to 4 that keep the classic hash and block tables (the 3.3.5 client's own
archives and the patches made for it). It lists files through (listfile) and extracts files stored
plain or compressed with zlib or bzip2, encrypted or not.

Writer: a format-1 archive, the kind the 3.3.5 client loads as a patch: every file compressed with zlib
in 4 KiB sectors, plus a (listfile).
"""

import bz2
import struct
import zlib

_CRYPT = []


def _crypt_table():
    if _CRYPT:
        return _CRYPT
    seed = 0x00100001
    table = [0] * 0x500
    for index1 in range(0x100):
        index2 = index1
        for _ in range(5):
            seed = (seed * 125 + 3) % 0x2AAAAB
            high = (seed & 0xFFFF) << 16
            seed = (seed * 125 + 3) % 0x2AAAAB
            table[index2] = high | (seed & 0xFFFF)
            index2 += 0x100
    _CRYPT.extend(table)
    return _CRYPT


HASH_OFFSET, HASH_NAME_A, HASH_NAME_B, HASH_FILE_KEY = 0, 1, 2, 3


def hash_string(name, hash_type):
    table = _crypt_table()
    seed1, seed2 = 0x7FED7FED, 0xEEEEEEEE
    for ch in name.upper().replace("/", "\\").encode("ascii"):
        seed1 = (table[(hash_type << 8) + ch] ^ (seed1 + seed2)) & 0xFFFFFFFF
        seed2 = (ch + seed1 + seed2 + (seed2 << 5) + 3) & 0xFFFFFFFF
    return seed1


def _crypt(data, key, encrypt):
    table = _crypt_table()
    count = len(data) // 4
    values = struct.unpack("<%dI" % count, data[:count * 4])
    out = []
    seed1, seed2 = key, 0xEEEEEEEE
    for value in values:
        seed2 = (seed2 + table[0x400 + (seed1 & 0xFF)]) & 0xFFFFFFFF
        result = (value ^ (seed1 + seed2)) & 0xFFFFFFFF
        plain = value if encrypt else result
        seed1 = ((((~seed1) << 0x15) + 0x11111111) | (seed1 >> 0x0B)) & 0xFFFFFFFF
        seed2 = (plain + seed2 + (seed2 << 5) + 3) & 0xFFFFFFFF
        out.append(result)
    return struct.pack("<%dI" % count, *out) + data[count * 4:]


def encrypt(data, key):
    return _crypt(data, key, True)


def decrypt(data, key):
    return _crypt(data, key, False)


FLAG_IMPLODE = 0x00000100
FLAG_COMPRESS = 0x00000200
FLAG_ENCRYPTED = 0x00010000
FLAG_FIX_KEY = 0x00020000
FLAG_SINGLE_UNIT = 0x01000000
FLAG_DELETE_MARKER = 0x02000000
FLAG_SECTOR_CRC = 0x04000000
FLAG_EXISTS = 0x80000000


def _decompress(data, size):
    if len(data) >= size:
        return data[:size]
    method, body = data[0], data[1:]
    if method == 0x02:
        return zlib.decompress(body)
    if method == 0x10:
        return bz2.decompress(body)
    raise ValueError("unsupported compression 0x%02X" % method)


class MpqReader:
    def __init__(self, path):
        self.file = open(path, "rb")
        self.base = self._find_header()
        f = self.file
        f.seek(self.base)
        header = f.read(44)
        (_, header_size, _, version, shift, hash_pos, block_pos,
         hash_count, block_count) = struct.unpack("<4sIIHHIIII", header[:32])
        hash_pos_hi = block_pos_hi = 0
        hi_block_pos = 0
        if version >= 1:
            hi_block_pos, hash_pos_hi, block_pos_hi = struct.unpack("<QHH", header[32:44])
        self.version = version
        self.sector_size = 512 << shift
        hash_pos |= hash_pos_hi << 32
        block_pos |= block_pos_hi << 32

        f.seek(self.base + hash_pos)
        raw = decrypt(f.read(hash_count * 16), hash_string("(hash table)", HASH_FILE_KEY))
        self.hashes = {}
        for i in range(hash_count):
            name_a, name_b, locale, _, block = struct.unpack_from("<IIHHI", raw, i * 16)
            if block < 0xFFFFFFFE:
                self.hashes.setdefault((name_a, name_b), []).append((locale, block))

        f.seek(self.base + block_pos)
        raw = decrypt(f.read(block_count * 16), hash_string("(block table)", HASH_FILE_KEY))
        his = [0] * block_count
        if hi_block_pos:
            f.seek(self.base + hi_block_pos)
            his = struct.unpack("<%dH" % block_count, f.read(block_count * 2))
        self.blocks = []
        for i in range(block_count):
            pos, csize, size, flags = struct.unpack_from("<IIII", raw, i * 16)
            self.blocks.append((pos | (his[i] << 32), csize, size, flags))

    def _find_header(self):
        f = self.file
        offset = 0
        while True:
            f.seek(offset)
            magic = f.read(4)
            if not magic:
                raise ValueError("no MPQ header")
            if magic == b"MPQ\x1a":
                return offset
            if magic == b"MPQ\x1b":
                f.seek(offset + 8)
                return offset + struct.unpack("<I", f.read(4))[0]
            offset += 512

    def _block(self, name):
        entries = self.hashes.get((hash_string(name, HASH_NAME_A), hash_string(name, HASH_NAME_B)))
        if not entries:
            return None
        # Prefer the neutral locale, as the client does for enUS.
        entries = sorted(entries, key=lambda e: e[0] != 0)
        block = self.blocks[entries[0][1]]
        if not block[3] & FLAG_EXISTS or block[3] & FLAG_DELETE_MARKER:
            return None
        return block

    def has(self, name):
        return self._block(name) is not None

    def read(self, name):
        block = self._block(name)
        if block is None:
            return None
        pos, csize, size, flags = block
        if size == 0:
            return b""
        if flags & FLAG_IMPLODE:
            raise ValueError("%s: PKWARE implode is not supported" % name)
        key = 0
        if flags & FLAG_ENCRYPTED:
            key = hash_string(name.replace("/", "\\").split("\\")[-1], HASH_FILE_KEY)
            if flags & FLAG_FIX_KEY:
                key = ((key + pos) ^ size) & 0xFFFFFFFF
        f = self.file
        f.seek(self.base + pos)
        data = f.read(csize)
        if flags & FLAG_SINGLE_UNIT:
            if key:
                data = decrypt(data, key)
            return _decompress(data, size) if flags & FLAG_COMPRESS else data[:size]
        if not flags & FLAG_COMPRESS:
            if key:
                out = bytearray()
                for n, start in enumerate(range(0, size, self.sector_size)):
                    out += decrypt(data[start:start + self.sector_size], (key + n) & 0xFFFFFFFF)
                return bytes(out[:size])
            return data[:size]
        sectors = (size + self.sector_size - 1) // self.sector_size
        table_len = (sectors + 1 + (1 if flags & FLAG_SECTOR_CRC else 0)) * 4
        table = data[:table_len]
        if key:
            table = decrypt(table, (key - 1) & 0xFFFFFFFF)
        offsets = struct.unpack("<%dI" % (sectors + 1), table[:(sectors + 1) * 4])
        out = bytearray()
        for n in range(sectors):
            chunk = data[offsets[n]:offsets[n + 1]]
            if key:
                chunk = decrypt(chunk, (key + n) & 0xFFFFFFFF)
            out += _decompress(chunk, min(self.sector_size, size - n * self.sector_size))
        return bytes(out)

    def names(self):
        data = self.read("(listfile)")
        if data is None:
            return []
        text = data.decode("latin-1").replace("\r", "\n").replace(";", "\n")
        return [line.strip() for line in text.split("\n") if line.strip()]

    def close(self):
        self.file.close()


class MpqWriter:
    """Writes a format-1 MPQ to disk file by file; close() adds the (listfile) and the tables."""

    def __init__(self, path, sector_shift=3, level=9):
        self.out = open(path, "wb")
        self.out.write(bytes(32))
        self.sector_shift = sector_shift
        self.sector_size = 512 << sector_shift
        self.level = level
        self.names = []
        self.seen = set()
        self.blocks = []

    def add(self, name, data):
        name = name.replace("/", "\\")
        if name.upper() in self.seen:
            raise ValueError("duplicate file name " + name)
        self.seen.add(name.upper())
        self.names.append(name)
        self._store(data)

    def _store(self, data):
        pos = self.out.tell()
        size = len(data)
        sectors = max(1, (size + self.sector_size - 1) // self.sector_size)
        chunks = []
        for n in range(sectors):
            plain = data[n * self.sector_size:(n + 1) * self.sector_size]
            packed = b"\x02" + zlib.compress(plain, self.level)
            chunks.append(packed if len(packed) < len(plain) else plain)
        offset = (sectors + 1) * 4
        offsets = []
        for chunk in chunks:
            offsets.append(offset)
            offset += len(chunk)
        offsets.append(offset)
        self.out.write(struct.pack("<%dI" % len(offsets), *offsets))
        for chunk in chunks:
            self.out.write(chunk)
        self.blocks.append((pos, offset, size, FLAG_EXISTS | FLAG_COMPRESS))

    def close(self):
        entries = self.names + ["(listfile)"]
        self._store("".join(n + "\r\n" for n in self.names).encode("latin-1"))
        hash_count = 16
        while hash_count < len(entries) * 2:
            hash_count *= 2
        empty = (0xFFFFFFFF, 0xFFFFFFFF, 0xFFFF, 0xFFFF, 0xFFFFFFFF)
        hash_table = [empty] * hash_count
        for index, name in enumerate(entries):
            slot = hash_string(name, HASH_OFFSET) % hash_count
            while hash_table[slot][4] != 0xFFFFFFFF:
                slot = (slot + 1) % hash_count
            hash_table[slot] = (hash_string(name, HASH_NAME_A), hash_string(name, HASH_NAME_B), 0, 0, index)
        hash_raw = b"".join(struct.pack("<IIHHI", *e) for e in hash_table)
        block_raw = b"".join(struct.pack("<IIII", *b) for b in self.blocks)
        hash_pos = self.out.tell()
        block_pos = hash_pos + len(hash_raw)
        archive_size = block_pos + len(block_raw)
        if archive_size >= 1 << 32:
            raise ValueError("archive over 4 GiB: split it")
        self.out.write(encrypt(hash_raw, hash_string("(hash table)", HASH_FILE_KEY)))
        self.out.write(encrypt(block_raw, hash_string("(block table)", HASH_FILE_KEY)))
        self.out.seek(0)
        self.out.write(struct.pack("<4sIIHHIIII", b"MPQ\x1a", 32, archive_size, 0, self.sector_shift,
                                   hash_pos, block_pos, hash_count, len(self.blocks)))
        self.out.close()

    def size(self):
        return self.out.tell()


def write_mpq(path, files, sector_shift=3):
    """Writes a format-1 MPQ. files: list of (archive name, bytes); a (listfile) is added."""
    writer = MpqWriter(path, sector_shift)
    for name, data in files:
        writer.add(name, data)
    writer.close()
