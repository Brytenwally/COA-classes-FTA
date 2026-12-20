"""Check a merge made by dbcmerge.py (read-only).

Usage: python verifymerge.py FTA_DBC_DIR COA_DBC_DIR MERGED_DIR
- every FTA row is in the merged table unchanged (strings compared as text)
- IDs are unique
- every output table has the field count and record size of its source table
- references that point at no row: counted in the merged data and, for comparison, in the FTA
  and CoA originals (both already have some). A merged count above FTA + CoA is a merge problem.
Exit code 1 when a problem is found.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(__file__))
import dbcmerge as R  # noqa: E402  (tables, string columns and reference map)
from dbclib import Dbc, detect_string_columns  # noqa: E402


def rows_of(d, scols):
    if d.raw:
        if d.rsize % 4:
            return [[r[0]] for r in d.records]
        return [list(struct.unpack_from("<" + "I" * (d.rsize // 4), r[0])) for r in d.records]
    return [[d.string(v) if c in scols else v for c, v in enumerate(r)] for r in d.records]


def dangling(tables):
    out = {}
    for name, by in tables.items():
        for row in by.values():
            for c, target in R.refs_of(name, row):
                v = row[c]
                if v and target in tables and v not in tables[target]:
                    out[(name, c, target)] = out.get((name, c, target), 0) + 1
    return out


def main():
    fta_dir, coa_dir, merged = sys.argv[1:4]
    problems = 0
    sets = {"fta": {}, "coa": {}, "merged": {}}
    for name in R.GENERIC + R.REFERENCED + R.CLASS:
        f = Dbc(os.path.join(fta_dir, name + ".dbc"))
        c = Dbc(os.path.join(coa_dir, name + ".dbc"))
        m = Dbc(os.path.join(merged, "dbc", name + ".dbc"))
        scols = R.KNOWN_STRING_COLS.get(name)
        if scols is None:
            scols = set() if f.raw else detect_string_columns(f, c)
        fr, cr, mr = rows_of(f, scols), rows_of(c, scols), rows_of(m, scols)
        mby = {}
        dup = 0
        for r in mr:
            dup += r[0] in mby
            mby[r[0]] = r
        # CharBaseInfo may drop the stock classes (dbcmerge without --keep-stock-classes)
        changed = sum(1 for r in fr if mby.get(r[0]) != r
                      and not (name == "CharBaseInfo" and r[0][1] in R.STOCK_CLASSES))
        sets["fta"][name] = {r[0]: r for r in fr}
        sets["coa"][name] = {r[0]: r for r in cr}
        sets["merged"][name] = mby
        bad = bool(dup or changed)
        problems += bad
        print(f"{name}: {len(fr)} FTA rows, {len(mr)} merged rows, duplicate ids {dup}, "
              f"FTA rows changed or missing {changed} [{'PROBLEM' if bad else 'ok'}]")

    d = {k: dangling(v) for k, v in sets.items()}
    # Every output table must keep the header of its source (field count and record size): the
    # server refuses a table whose field count differs, even when the records are right.
    print("\nheaders:")
    for fn in sorted(os.listdir(os.path.join(merged, "dbc"))):
        src = os.path.join(fta_dir, fn)
        if not os.path.exists(src):
            src = os.path.join(coa_dir, fn)
        m = Dbc(os.path.join(merged, "dbc", fn))
        s = Dbc(src)
        if (m.hdr_fields, m.rsize) != (s.hdr_fields, s.rsize):
            problems += 1
            print(f"  {fn}: fields {m.hdr_fields}, record size {m.rsize}; "
                  f"source has fields {s.hdr_fields}, record size {s.rsize} !!")
    print("  done")

    print("\nreferences to missing rows: merged (FTA original + CoA original)")
    for key in sorted(set().union(*d.values()), key=lambda k: -d["merged"].get(k, 0)):
        m, f, c = d["merged"].get(key, 0), d["fta"].get(key, 0), d["coa"].get(key, 0)
        flag = "  <-- more than the originals" if m > f + c else ""
        problems += bool(flag)
        print(f"  {key}: {m} ({f} + {c}){flag}")
    print("\nproblems:", problems)
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
