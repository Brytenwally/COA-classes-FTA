"""Give CoA's own aura types a stock number in the client's copy of a merged Spell.dbc.

Usage: python aurafix.py FTA_DBC_DIR IN_SPELL_DBC OUT_SPELL_DBC

The 3.3.5a client knows the aura types 0-316; CoA's spells use types up to 366. Effects with such a type
become dummy auras (4), which the client shows but does nothing with. Only for the client patch: the server
needs the real types and must keep its own Spell.dbc. Rows of FTA's Spell.dbc stay as they are.
"""
import collections
import struct
import sys

AURAS, LAST_STOCK, DUMMY = (95, 96, 97), 316, 4


def convert(fta, source, out):
    """Returns ({aura type: effects changed}, [IDs of FTA's own spells with such a type])."""
    data = open(fta, "rb").read()
    count, _, size, _ = struct.unpack_from("<4I", data, 4)
    own = {struct.unpack_from("<I", data, 20 + i * size)[0] for i in range(count)}
    data = bytearray(open(source, "rb").read())
    count, _, size, _ = struct.unpack_from("<4I", data, 4)
    changed, kept = collections.Counter(), []
    for i in range(count):
        row = 20 + i * size
        spell = struct.unpack_from("<I", data, row)[0]
        for column in AURAS:
            aura = struct.unpack_from("<I", data, row + 4 * column)[0]
            if aura <= LAST_STOCK:
                continue
            if spell in own:
                kept.append(spell)
                continue
            struct.pack_into("<I", data, row + 4 * column, DUMMY)
            changed[aura] += 1
    with open(out, "wb") as f:
        f.write(data)
    return changed, kept


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    changed, kept = convert(sys.argv[1] + "/Spell.dbc", sys.argv[2], sys.argv[3])
    print(f"{sum(changed.values())} effects of {len(changed)} aura types made dummies: {sorted(changed.items())}")
    print(f"FTA's own spells with such types, left alone: {len(kept)} {kept[:20]}")


if __name__ == "__main__":
    main()
