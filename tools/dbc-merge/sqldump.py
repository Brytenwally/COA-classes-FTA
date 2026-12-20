"""Reader for a mysqldump file (plain or .gz), without a MySQL server.

    python sqldump.py DUMP schema DB                 tables and columns of database DB
    python sqldump.py DUMP rows DB TABLE [TABLE...]  rows as JSON lines, one file per table, into ./dump_rows/

Used by worldimport.py to read Conquest of Azeroth's clean database snapshot. Values come back as Python
str (quoted values, unescaped), int, float or None; hex literals as str "0x...".
"""
import gzip, json, os, re, sys

_TOKEN = re.compile(r"'((?:[^'\\]|\\.)*)'|(NULL)|(0x[0-9A-Fa-f]+)|(-?[0-9][0-9.eE+-]*)|(\()|(\))|(,)")
_ESC = {"0": "\0", "n": "\n", "r": "\r", "t": "\t", "Z": "\x1a", "b": "\b"}
_UNESC = re.compile(r"\\(.)", re.S)


def _unescape(s):
    return _UNESC.sub(lambda m: _ESC.get(m.group(1), m.group(1)), s) if "\\" in s else s


def _open(path):
    if path.endswith(".gz"):
        return gzip.open(path, "rt", encoding="utf-8", errors="surrogateescape", newline="\n")
    return open(path, "rt", encoding="utf-8", errors="surrogateescape", newline="\n")


def parse_values(text):
    """Rows of one `INSERT ... VALUES (...),(...);` tail."""
    rows, cur, depth = [], None, 0
    for m in _TOKEN.finditer(text):
        q, null, hexv, num, op, cl, _ = m.groups()
        if op:
            depth += 1
            cur = []
        elif cl:
            depth -= 1
            rows.append(cur)
            cur = None
        elif cur is None:
            continue
        elif q is not None:
            cur.append(_unescape(q))
        elif null:
            cur.append(None)
        elif hexv:
            cur.append(hexv)
        elif num is not None:
            cur.append(float(num) if any(c in num for c in ".eE") else int(num))
    return rows


def parse_keyed(text, keys, ncols):
    """The rows of a VALUES tail whose first value is one of the int keys, without parsing the rest."""
    rows = []
    for key in keys:
        needle = "(%d," % key
        pos = text.find(needle)
        while pos >= 0:
            if pos == 0 or text[pos - 1] in ", ":
                row = parse_values(_one_row(text, pos))
                if row and len(row[0]) == ncols and row[0][0] == key:
                    rows.append(row[0])
                    break
            pos = text.find(needle, pos + 1)
    return rows


def _one_row(text, pos):
    """text from pos (a row's opening parenthesis) to its closing one."""
    for m in _TOKEN.finditer(text, pos):
        if m.group(6):
            return text[pos:m.end()]
    return text[pos:]


def scan(path, want_db, want_tables=None, keys=None):
    """Yields ('columns', table, [names]) and ('rows', table, [rows]) for database want_db.

    keys ({table: set of ints}) keeps only the rows of that table whose first column is one of them."""
    db = None
    table = None
    cols = []
    in_create = False
    with _open(path) as f:
        for line in f:
            if line.startswith("USE `"):
                db = line[5:line.index("`", 5)]
                continue
            if db != want_db:
                continue
            if line.startswith("CREATE TABLE `"):
                table = line[14:line.index("`", 14)]
                cols = []
                in_create = True
                continue
            if in_create:
                s = line.strip()
                if s.startswith("`"):
                    cols.append(s[1:s.index("`", 1)])
                elif s.startswith(")"):
                    in_create = False
                    if want_tables is None or table in want_tables:
                        yield "columns", table, cols
                continue
            if line.startswith("INSERT INTO `"):
                t = line[13:line.index("`", 13)]
                if want_tables is not None and t in want_tables:
                    tail = line[line.index(" VALUES ") + 8:]
                    if keys and t in keys:
                        yield "rows", t, parse_keyed(tail, keys[t], len(cols))
                    else:
                        yield "rows", t, parse_values(tail)


def load(path, db, tables, keys=None):
    """{table: (columns, rows)} for the given tables (keys: as for scan)."""
    tables = set(tables)
    out = {t: ([], []) for t in tables}
    for kind, t, data in scan(path, db, tables, keys):
        if kind == "columns":
            out[t] = (data, out[t][1])
        else:
            out[t][1].extend(data)
    return out


def main(argv):
    if len(argv) < 4:
        print(__doc__)
        return 2
    path, cmd, db = argv[1], argv[2], argv[3]
    if cmd == "schema":
        for kind, t, cols in scan(path, db, None):
            print(t + "\t" + ",".join(cols))
        return 0
    if cmd == "rows":
        os.makedirs("dump_rows", exist_ok=True)
        data = load(path, db, argv[4:])
        for t, (cols, rows) in data.items():
            with open(os.path.join("dump_rows", t + ".jsonl"), "w", encoding="utf-8") as f:
                f.write(json.dumps(cols) + "\n")
                for r in rows:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
            print(t, len(cols), "columns,", len(rows), "rows")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
