"""Builds the client patch for the CoA classes' starter gear, and the server's Item tables to match.

    python itempatch.py <AscensionStarterData.h> <FTA server dbc> <FTA client Data> <CoA client Data>
                        <merge out folder>

The starter gear (LiveStarterItems in the module's AscensionStarterData.h) is mostly CoA's own items.
The FTA client needs, for each of them:

* an Item.dbc row (class, inventory type and display of the item; the client draws a worn item from it);
* the ItemDisplayInfo row of its look, when FTA's client has none with that ID;
* the files of that look: the inventory icon, the weapon or shield model and its textures, the armor
  textures of each body region.

FTA has precedence, as in the DBC merge. A look whose ID FTA uses for another look comes in under a new
ID (from 900000, free in FTA's client and server tables); the item's Item.dbc row points at it, and
remap/ItemDisplayInfo.tsv lists the new IDs for worldimport.py (item_template.displayid). An item ID
FTA's Item.dbc already has stays FTA's (listed). A file FTA's client already has is not packed.

Writes into <merge out folder>:

* client/patch-N.mpq: DBFilesClient\\Item.dbc and ItemDisplayInfo.dbc (the FTA client's own, with the rows
  added) and the files of the looks; with .files.tsv and .missing.txt next to it. FTA's client already
  has a Patch-M.mpq.
* items_dbc/Item.dbc and ItemDisplayInfo.dbc: FTA's server tables with the same rows, for DataDir/dbc.
* remap/ItemDisplayInfo.tsv: CoA look ID, new ID.
"""

import os
import re
import struct
import sys

from artpatch import m2_files, normal, open_archives
from dbclib import HDR
from mpqlib import MpqWriter

ITEM_FIELDS = 8
NEW_DISPLAY_BASE = 900000
DISPLAY_FIELDS = 25
DISPLAY_STRINGS = [1, 2, 3, 4, 5, 6] + list(range(15, 23))
REGIONS = ["ArmUpperTexture", "ArmLowerTexture", "HandTexture", "TorsoUpperTexture", "TorsoLowerTexture",
           "LegUpperTexture", "LegLowerTexture", "FootTexture"]
# Inventory types -> the ObjectComponents folder of their model.
MODEL_DIRS = {1: "Head", 3: "Shoulder", 13: "Weapon", 14: "Shield", 15: "Weapon", 17: "Weapon", 21: "Weapon",
              22: "Weapon", 23: "Weapon", 25: "Weapon", 26: "Weapon", 16: "Cape"}


def read_dbc(data, string_cols):
    """{id: row} with strings decoded (bytes), and the header's field count."""
    _, count, fields, size, _ = HDR.unpack_from(data)
    strings = 20 + count * size
    rows = {}
    for i in range(count):
        row = list(struct.unpack_from("<%dI" % fields, data, 20 + i * size))
        for c in string_cols:
            start = strings + row[c]
            row[c] = data[start:data.index(b"\0", start)]
        rows[row[0]] = row
    return rows, fields, size


def write_dbc(rows, fields, size, string_cols):
    block = bytearray(b"\0")
    offsets = {b"": 0}
    packed = []
    for key in sorted(rows):
        row = list(rows[key])
        for c in string_cols:
            s = row[c]
            if s not in offsets:
                offsets[s] = len(block)
                block += s + b"\0"
            row[c] = offsets[s]
        rec = struct.pack("<%dI" % len(row), *row)
        packed.append(rec + b"\0" * (size - len(rec)))
    return HDR.pack(b"WDBC", len(rows), fields, size, len(block)) + b"".join(packed) + bytes(block)


def client_table(archives, name):
    """The highest-priority copy of DBFilesClient\\<name>.dbc in a client's archives."""
    path = "DBFilesClient\\%s.dbc" % name
    for archive, reader in reversed(archives):
        if reader.has(path):
            return reader.read(path), archive
    raise SystemExit("%s not in the client" % path)


def look_files(display, inventory_type, coa_names):
    """Files a look asks for, as client paths (the archives' listfiles settle the variants)."""
    wanted = []
    icon = display[5].decode("latin-1")
    if icon:
        wanted.append("Interface\\Icons\\%s.blp" % icon)
    folder = MODEL_DIRS.get(inventory_type)
    for model, texture in ((display[1], display[3]), (display[2], display[4])):
        model, texture = model.decode("latin-1"), texture.decode("latin-1")
        if folder and model:
            stem = os.path.splitext(model)[0]
            base = "ITEM\\OBJECTCOMPONENTS\\%s\\%s" % (folder.upper(), stem.upper())
            # Helmets and shoulders come per race and gender (Helm_HuM.m2 and so on).
            wanted += [n for n in coa_names if n.endswith(".M2") and (n == base + ".M2" or n.startswith(base + "_"))]
        if folder and texture:
            wanted.append("Item\\ObjectComponents\\%s\\%s.blp" % (folder, texture))
    for region, value in zip(REGIONS, display[15:23]):
        value = value.decode("latin-1")
        if value:
            base = "ITEM\\TEXTURECOMPONENTS\\%s\\%s_" % (region.upper(), value.upper())
            wanted += [n for n in coa_names if n.startswith(base) and n.endswith(".BLP")
                       and len(n) - len(base) == 5]  # _U.blp, _M.blp, _F.blp
    return wanted


def main():
    if len(sys.argv) != 6:
        print(__doc__)
        return 2
    header, fta_server_dbc, fta_data, coa_data, merge_out = sys.argv[1:]
    os.makedirs(os.path.join(merge_out, "client"), exist_ok=True)
    os.makedirs(os.path.join(merge_out, "remap"), exist_ok=True)
    out_path = os.path.join(merge_out, "client", "patch-N.mpq")
    server_out = os.path.join(merge_out, "items_dbc")
    server_disp, _, _ = read_dbc(open(os.path.join(fta_server_dbc, "ItemDisplayInfo.dbc"), "rb").read(),
                                 DISPLAY_STRINGS)
    text = open(header, encoding="utf-8").read()
    text = text[text.index("LiveStarterItems ="):]
    items = sorted({int(m) for m in re.findall(r"\{\d+, (\d+), 255, \d+, \d+\}", text)})

    print("opening the FTA client archives")
    fta = open_archives(fta_data)
    print("opening the CoA client archives")
    coa = open_archives(coa_data)
    data, src = client_table(fta, "Item")
    fta_item, item_fields, item_size = read_dbc(data, [])
    data, src2 = client_table(fta, "ItemDisplayInfo")
    fta_disp, disp_fields, disp_size = read_dbc(data, DISPLAY_STRINGS)
    print("FTA client: Item.dbc from %s (%d rows), ItemDisplayInfo.dbc from %s (%d rows)"
          % (src, len(fta_item), src2, len(fta_disp)))
    data, src = client_table(coa, "Item")
    coa_item, _, _ = read_dbc(data, [])
    data, src2 = client_table(coa, "ItemDisplayInfo")
    coa_disp, _, _ = read_dbc(data, DISPLAY_STRINGS)
    print("CoA client: Item.dbc from %s, ItemDisplayInfo.dbc from %s" % (src, src2))

    add_items, add_displays, notes = {}, {}, []
    display_map = {}  # CoA look -> merged look
    next_display = [NEW_DISPLAY_BASE]

    def new_display():
        while next_display[0] in fta_disp or next_display[0] in server_disp:
            next_display[0] += 1
        next_display[0] += 1
        return next_display[0] - 1
    for item in items:
        row = coa_item.get(item)
        if row is None:
            notes.append("item %d: not in CoA's Item.dbc" % item)
            continue
        if item in fta_item:
            if fta_item[item][:ITEM_FIELDS] != row[:ITEM_FIELDS]:
                notes.append("item %d: FTA's Item.dbc has another item with this ID (FTA's kept)" % item)
            continue
        row = list(row)
        display = row[5]
        if display in display_map:
            row[5] = display_map[display]
        elif display not in coa_disp:
            if display not in fta_disp:
                notes.append("item %d: look %d is in neither client" % (item, display))
        elif display in fta_disp and fta_disp[display][1:23] == coa_disp[display][1:23]:
            display_map[display] = display  # the same look: FTA's row
        else:
            merged = display if display not in fta_disp and display not in server_disp else new_display()
            look = list(coa_disp[display])
            look[0] = merged
            add_displays[merged] = (look, row[6])
            display_map[display] = row[5] = merged
        add_items[item] = row
    moved = {c: m for c, m in display_map.items() if c != m}
    print("items to add to Item.dbc: %d; looks to add to ItemDisplayInfo.dbc: %d, %d of them under new IDs"
          % (len(add_items), len(add_displays), len(moved)))
    with open(os.path.join(merge_out, "remap", "ItemDisplayInfo.tsv"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("coa_id\tnew_id\ticon\n")
        for c, m in sorted(moved.items()):
            fh.write("%d\t%d\t%s\n" % (c, m, coa_disp[c][5].decode("latin-1")))

    coa_names = set()
    for _, reader in coa:
        coa_names |= {n.upper() for n in reader.names() if n.upper().startswith(("ITEM\\", "INTERFACE\\ICONS\\"))}
    queue = []
    for display, (row, inventory_type) in sorted(add_displays.items()):
        queue += [(path, "look %d" % display) for path in look_files(row, inventory_type, coa_names)]

    fta_readers = [reader for _, reader in fta]
    coa_readers = list(reversed(coa))
    writer = MpqWriter(out_path, level=6)
    merged_item = dict(fta_item)
    merged_item.update(add_items)
    merged_disp = dict(fta_disp)
    merged_disp.update({d: row for d, (row, _) in add_displays.items()})
    writer.add("DBFilesClient\\Item.dbc", write_dbc(merged_item, item_fields, item_size, []))
    writer.add("DBFilesClient\\ItemDisplayInfo.dbc", write_dbc(merged_disp, disp_fields, disp_size, DISPLAY_STRINGS))

    done, missing, in_fta = set(), [], 0
    listing = open(out_path + ".files.tsv", "w", encoding="utf-8")
    while queue:
        path, asker = queue.pop()
        path = normal(path)
        if path.upper() in done:
            continue
        done.add(path.upper())
        if any(reader.has(path) for reader in fta_readers):
            in_fta += 1
            continue
        source = next(((name, reader) for name, reader in coa_readers if reader.has(path)), None)
        if source is None:
            missing.append((path, asker))
            continue
        data = source[1].read(path)
        writer.add(path, data)
        listing.write("%s\t%s\t%s\n" % (path, source[0], asker))
        if path.lower().endswith(".m2"):
            deps, _ = m2_files(path, data)
            queue += [(dep, path) for dep in deps]
    listing.close()
    packed = len(writer.names)
    writer.close()
    with open(out_path + ".missing.txt", "w", encoding="utf-8") as report:
        for path, asker in sorted(missing):
            report.write("%s\t%s\n" % (path, asker))

    # The server's tables: FTA's own server copies with the same rows.
    os.makedirs(server_out, exist_ok=True)
    for name, add, cols in (("Item", add_items, []), ("ItemDisplayInfo", {d: r for d, (r, _) in add_displays.items()},
                                                       DISPLAY_STRINGS)):
        rows, fields, size = read_dbc(open(os.path.join(fta_server_dbc, name + ".dbc"), "rb").read(), cols)
        added = {k: v[:fields] for k, v in add.items() if k not in rows}
        rows.update(added)
        open(os.path.join(server_out, name + ".dbc"), "wb").write(write_dbc(rows, fields, size, cols))
        print("server %s.dbc: %d rows added" % (name, len(added)))

    print("wrote %s: %d files (2 tables); already in the FTA client: %d; in neither client: %d"
          % (out_path, packed - 2, in_fta, len(missing)))
    for note in notes:
        print("  " + note)
    return 0


if __name__ == "__main__":
    sys.exit(main())
