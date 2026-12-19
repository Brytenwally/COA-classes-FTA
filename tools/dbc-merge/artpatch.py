"""Builds the client patch with CoA's art for the merged DBC rows.

    python artpatch.py <FTA server dbc> <merged dbc> <FTA client Data> <CoA client Data> <out.mpq>

It starts from the files the merged rows name and the FTA server rows do not: spell icons (SpellIcon),
spell effect models (SpellVisualEffectName) and talent tab backgrounds (TalentTab). Each model brings its
own files: .skin views, external .anim sequences, its textures and the models its particles use.

A file the FTA client already has is left alone (FTA's copy wins). Every other file is taken from the CoA
client archive that the CoA client itself would load it from, the one with the highest priority.

Next to the patch it writes <out>.missing.txt (files neither client has, and who asked for them) and
<out>.files.tsv (each packed file and the CoA archive it came from).
"""

import os
import struct
import sys
from collections import Counter

from mpqlib import MpqReader, MpqWriter


def dbc_rows(path):
    data = open(path, "rb").read()
    _, count, fields, size, _ = struct.unpack("<4s4I", data[:20])
    strings = data[20 + count * size:]
    rows = {}
    for i in range(count):
        record = data[20 + i * size:20 + (i + 1) * size]
        rows[struct.unpack_from("<I", record)[0]] = record
    return rows, strings, fields


def dbc_string(record, strings, column):
    offset = struct.unpack_from("<I", record, column * 4)[0]
    return strings[offset:strings.index(b"\0", offset)].decode("latin-1")


def new_strings(fta_dir, merged_dir, table, column=None):
    """(id, string) of the merged rows the FTA table does not have. column None: the last one."""
    old, _, _ = dbc_rows(os.path.join(fta_dir, table))
    rows, strings, fields = dbc_rows(os.path.join(merged_dir, table))
    column = fields - 1 if column is None else column
    for key, record in sorted(rows.items()):
        if key not in old:
            value = dbc_string(record, strings, column)
            if value:
                yield key, value


def normal(path):
    path = path.replace("/", "\\").strip()
    base, ext = os.path.splitext(path)
    if ext.lower() in (".mdx", ".mdl"):
        return base + ".m2"
    return path


def open_archives(data_dir):
    """The client's archives, lowest priority first."""
    found = []
    for root, _, names in os.walk(data_dir):
        for name in names:
            if not name.lower().endswith(".mpq"):
                continue
            path = os.path.join(root, name)
            relative = os.path.relpath(path, data_dir)
            lower = name.lower()
            depth = relative.count(os.sep)
            locale = depth == 1 and os.path.basename(root).lower() in ("enus", "engb")
            if not lower.startswith("patch"):
                rank = 0
            elif locale:
                rank = 1
            elif depth == 0:
                rank = 2
            else:
                rank = 3  # a realm folder such as area-52 goes over the rest
            key = (rank, "" if lower == "patch.mpq" else lower)
            try:
                found.append((key, relative, MpqReader(path)))
            except Exception as error:  # noqa: BLE001 - report and go on
                print("cannot open %s: %s" % (relative, error))
    found.sort(key=lambda item: item[0])
    return [(relative, reader) for _, relative, reader in found]


def m2_files(path, data):
    """Files a WotLK M2 loads besides itself. Returns (list of paths, version or None)."""
    if data[:4] != b"MD20" or len(data) < 0x130:
        return [], None
    version = struct.unpack_from("<I", data, 4)[0]

    def array(offset):
        return struct.unpack_from("<II", data, offset)

    def text(count, offset):
        return data[offset:offset + count].split(b"\0")[0].decode("latin-1")

    base = os.path.splitext(path)[0]
    out = []
    views = struct.unpack_from("<I", data, 68)[0]
    out += ["%s%02d.skin" % (base, i) for i in range(views)]

    count, offset = array(28)  # sequences, 64 bytes each
    for i in range(count):
        entry = offset + i * 64
        anim_id, variation = struct.unpack_from("<HH", data, entry)
        flags = struct.unpack_from("<I", data, entry + 12)[0]
        if not flags & 0x20 and not flags & 0x40:
            out.append("%s%04d-%02d.anim" % (base, anim_id, variation))

    count, offset = array(80)  # textures, 16 bytes each
    for i in range(count):
        kind, _, name_count, name_offset = struct.unpack_from("<IIII", data, offset + i * 16)
        if kind == 0 and name_count:
            out.append(text(name_count, name_offset))

    count, offset = array(0x128)  # particle emitters, 476 bytes each
    for i in range(count):
        entry = offset + i * 476
        for field in (24, 32):
            name_count, name_offset = struct.unpack_from("<II", data, entry + field)
            if name_count:
                out.append(text(name_count, name_offset))
    return [normal(p) for p in out if p.strip()], version


def main():
    fta_dbc, merged_dbc, fta_data, coa_data, out_path = sys.argv[1:6]

    wanted = []  # (path, asked for by)
    for key, value in new_strings(fta_dbc, merged_dbc, "SpellIcon.dbc", 1):
        wanted.append((normal(value) + ".blp", "SpellIcon %d" % key))
    for key, value in new_strings(fta_dbc, merged_dbc, "SpellVisualEffectName.dbc", 2):
        wanted.append((normal(value), "SpellVisualEffectName %d" % key))
    for key, value in new_strings(fta_dbc, merged_dbc, "TalentTab.dbc"):
        for corner in ("TopLeft", "TopRight", "BottomLeft", "BottomRight"):
            wanted.append(("Interface\\TalentFrame\\%s-%s.blp" % (value, corner), "TalentTab %d" % key))

    print("opening the FTA client archives")
    fta = [reader for _, reader in open_archives(fta_data)]
    print("opening the CoA client archives")
    coa = list(reversed(open_archives(coa_data)))  # highest priority first

    writer = MpqWriter(out_path, level=6)
    done = set()
    in_fta = 0
    missing = []
    sources = Counter()
    versions = Counter()
    failures = []
    listing = open(out_path + ".files.tsv", "w", encoding="utf-8")
    queue = list(wanted)
    while queue:
        path, asker = queue.pop()
        key = path.upper()
        if key in done:
            continue
        done.add(key)
        if any(reader.has(path) for reader in fta):
            in_fta += 1
            continue
        source = next(((name, reader) for name, reader in coa if reader.has(path)), None)
        if source is None:
            missing.append((path, asker))
            continue
        try:
            data = source[1].read(path)
        except Exception as error:  # noqa: BLE001
            failures.append((path, source[0], str(error)))
            continue
        writer.add(path, data)
        sources[source[0]] += 1
        listing.write("%s\t%s\n" % (path, source[0]))
        if path.lower().endswith(".m2"):
            try:
                deps, version = m2_files(path, data)
            except (struct.error, ValueError) as error:
                deps, version = [], "unreadable"
                failures.append((path, source[0], "M2 not parsed: %s" % error))
            versions[version] += 1
            queue.extend((dep, path) for dep in deps)
        if len(writer.names) % 2000 == 0:
            print("  %d files, %.0f MB" % (len(writer.names), writer.size() / 1e6))
    listing.close()
    packed = len(writer.names)
    writer.close()

    with open(out_path + ".missing.txt", "w", encoding="utf-8") as report:
        for path, asker in sorted(missing):
            report.write("%s\t%s\n" % (path, asker))

    print("wrote %s: %d files, %.0f MB" % (out_path, packed, os.path.getsize(out_path) / 1e6))
    print("already in the FTA client (left alone): %d" % in_fta)
    print("in neither client: %d (see %s.missing.txt)" % (len(missing), out_path))
    print("M2 versions: %s" % dict(versions))
    print("taken from:")
    for name, count in sources.most_common():
        print("  %-28s %d" % (name, count))
    if failures:
        print("could not read %d files:" % len(failures))
        for item in failures[:20]:
            print("  %s (%s): %s" % item)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
