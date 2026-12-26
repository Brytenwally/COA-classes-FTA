"""Drop CoA's attached-model rows that name no effect from a merged SpellVisualKitModelAttach.dbc.

Usage: python attachfix.py FTA_DBC_DIR MERGED_DBC_DIR OUT_DBC

CoA has some 250 rows whose SpellVisualEffectName is 0 (or not in the table): the kit gets nothing from
them. They are the suspect of a crash of the FTA client (null read at 0x728179) while the kit is on a unit, as
with the Cultist's Rift (806250, kit 26224, row 882). FTA's own rows stay as they are.
"""
import struct
import sys


def load(path):
    data = open(path, "rb").read()
    magic, rows, fields, size, strings = struct.unpack_from("<4s4I", data)
    assert magic == b"WDBC" and len(data) == 20 + rows * size + strings, path
    return fields, size, [data[20 + i * size:20 + (i + 1) * size] for i in range(rows)], data[20 + rows * size:]


def first(row, column=0):
    return struct.unpack_from("<I", row, 4 * column)[0]


def convert(fta_attach, merged_attach, merged_effects, out):
    """Returns the IDs of the rows left out."""
    own = {first(row) for row in load(fta_attach)[2]}
    effects = {first(row) for row in load(merged_effects)[2]}
    fields, size, rows, strings = load(merged_attach)
    keep = [row for row in rows if first(row) in own or first(row, 2) in effects]
    with open(out, "wb") as f:
        f.write(struct.pack("<4s4I", b"WDBC", len(keep), fields, size, len(strings)) + b"".join(keep) + strings)
    kept = {first(row) for row in keep}
    return [first(row) for row in rows if first(row) not in kept]


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    fta, merged, out = sys.argv[1:]
    name = "/SpellVisualKitModelAttach.dbc"
    dropped = convert(fta + name, merged + name, merged + "/SpellVisualEffectName.dbc", out)
    print(f"{len(dropped)} rows without an effect left out: {dropped[:10]}...")


if __name__ == "__main__":
    main()
