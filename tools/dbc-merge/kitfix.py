"""Takes the special procedures out of single visual kits in a finished client patch-J.

    python kitfix.py <patch-J.mpq> <new patch-J.mpq> [<kit ID> ...]        (default: 220)

Kit 220 (the blood explosion of the Necromancer's Corpse Explosion) has procedure 13 besides its model and sound.
The server plays the kit directly on the corpse (SMSG_PLAY_SPELL_VISUAL), and on the ethereals of the Mana-Tombs the
client crashed in that procedure: 0x007FE1B7, reading 0x00000040. The model and the sound stay.
Every other file in the patch is copied unchanged, and the result is read back and compared.
"""
import struct
import sys

from mpqlib import MpqReader, write_mpq

TABLE = "DBFilesClient\\SpellVisualKit.dbc"
PROCEDURES = range(17, 21)  # 4 procedures, then 4 x 4 parameters
FIELDS = 38


def convert(data, kits):
    """Returns (new table, {kit: the procedures it had})."""
    count, fields, size, _ = struct.unpack_from("<4I", data, 4)
    if fields != FIELDS or size != 4 * FIELDS:
        raise ValueError("unexpected SpellVisualKit.dbc layout: %d fields" % fields)
    out, had = bytearray(data), {}
    for i in range(count):
        row = 20 + i * size
        kit = struct.unpack_from("<I", out, row)[0]
        if kit in kits:
            had[kit] = [struct.unpack_from("<i", out, row + 4 * c)[0] for c in PROCEDURES]
            for c in PROCEDURES:
                struct.pack_into("<i", out, row + 4 * c, -1)
    missing = set(kits) - set(had)
    if missing:
        raise ValueError("no such kit: %s" % sorted(missing))
    return bytes(out), had


def main():
    if len(sys.argv) < 3 or sys.argv[1] == sys.argv[2]:
        sys.exit(__doc__)
    source, target = sys.argv[1:3]
    kits = [int(a) for a in sys.argv[3:]] or [220]
    reader = MpqReader(source)
    files = [(n, reader.read(n)) for n in reader.names() if not n.startswith("(")]
    reader.close()
    at = [i for i, (n, _) in enumerate(files) if n.lower() == TABLE.lower()]
    if len(at) != 1:
        sys.exit("%s is not in %s" % (TABLE, source))
    name, old = files[at[0]]
    new, had = convert(old, kits)
    files[at[0]] = (name, new)
    write_mpq(target, files)
    reader = MpqReader(target)
    bad = [n for n, data in files if reader.read(n) != data]
    reader.close()
    if bad:
        sys.exit("read-back failed: %s" % bad)
    print("kits changed (procedures they had): %s; %d bytes differ; %d files written and read back" % (
        had, sum(a != b for a, b in zip(old, new)), len(files)))


if __name__ == "__main__":
    main()
