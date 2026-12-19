"""Packs the merged DBCs into a client patch MPQ.

    python buildpatch.py <FTA server dbc folder> <merged dbc folder> <patch.mpq> [--client-patch <mpq>]

Only tables the merge changed go in, as DBFilesClient\\<name>.dbc. Tables the FTA server does not have
(CoA's own tables, such as CharacterAdvancement or SpellCharges) are left out: the FTA client never reads
them. They stay in the merged folder for the server.

With --client-patch (the FTA client's own DBC patch, Patch-I.mpq) it first checks that each changed
table's copy in that patch is the FTA server's: if one is not, the merge started from a different file
than the client uses, and the patch would undo the client's change. It stops instead.

After writing, it reads the archive back and checks every file.
"""

import os
import sys

from mpqlib import MpqReader, write_mpq


def main():
    args = sys.argv[1:]
    client_patch = None
    if "--client-patch" in args:
        at = args.index("--client-patch")
        client_patch = args[at + 1]
        del args[at:at + 2]
    server_dir, merged_dir, out_path = args

    files, skipped_same, skipped_coa = [], [], []
    for table in sorted(os.listdir(merged_dir)):
        if not table.lower().endswith(".dbc"):
            continue
        merged = open(os.path.join(merged_dir, table), "rb").read()
        server_path = os.path.join(server_dir, table)
        if not os.path.exists(server_path):
            skipped_coa.append(table)
            continue
        if open(server_path, "rb").read() == merged:
            skipped_same.append(table)
            continue
        files.append(("DBFilesClient\\" + table, merged, server_path))

    if client_patch:
        reader = MpqReader(client_patch)
        bad = []
        for name, _, server_path in files:
            client = reader.read(name)
            if client is not None and client != open(server_path, "rb").read():
                bad.append(name)
        reader.close()
        if bad:
            print("client patch copy differs from the FTA server DBC:", ", ".join(bad))
            return 1

    write_mpq(out_path, [(name, data) for name, data, _ in files])

    reader = MpqReader(out_path)
    listed = set(reader.names())
    for name, data, _ in files:
        if name not in listed or reader.read(name) != data:
            print("read-back failed:", name)
            return 1
    reader.close()

    total = sum(len(data) for _, data, _ in files)
    print("wrote %s: %d tables, %.1f MB of DBC in %.1f MB" % (
        out_path, len(files), total / 1e6, os.path.getsize(out_path) / 1e6))
    for name, data, _ in files:
        print("  %s" % name)
    print("unchanged by the merge (left out): %s" % (", ".join(skipped_same) or "-"))
    print("not FTA client tables (left out): %s" % (", ".join(skipped_coa) or "-"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
