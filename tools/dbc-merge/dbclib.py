"""WDBC reading/writing for the CoA -> FTA DBC merge.

Strings are detected per column: a column is a string column when every non-zero value in the
file points at the start of a string in the string block. detect_string_columns() combines the
detection over several files of the same table so that an int column is only treated as a
string column if it looks like one in all of them.
"""
import struct

HDR = struct.Struct("<4s4I")


class Dbc:
    def __init__(self, path):
        self.path = path
        data = open(path, "rb").read()
        magic, self.rows, self.fields, self.rsize, self.ssize = HDR.unpack_from(data)
        # Field count as the header gives it. Packed tables are read as one raw field below, but a
        # table written back must keep this count: the server and the client check it.
        self.hdr_fields = self.fields
        if magic != b"WDBC":
            raise ValueError(f"{path}: not WDBC")
        self.data = data
        self.sstart = HDR.size + self.rows * self.rsize
        self.strings = data[self.sstart:self.sstart + self.ssize]
        # Tables with packed byte fields (CharBaseInfo: uint8 race, uint8 class) are kept as raw
        # records; the whole record is its key.
        self.raw = self.rsize != self.fields * 4
        if self.raw:
            self.records = [[data[HDR.size + r * self.rsize:HDR.size + (r + 1) * self.rsize]] for r in range(self.rows)]
            self.fields = 1
        else:
            fmt = "<" + "I" * self.fields
            self.records = [list(struct.unpack_from(fmt, data, HDR.size + r * self.rsize)) for r in range(self.rows)]
        starts = {0}
        pos = self.strings.find(b"\0")
        while pos != -1 and pos + 1 < len(self.strings):
            starts.add(pos + 1)
            pos = self.strings.find(b"\0", pos + 1)
        self.string_starts = starts

    def string(self, off):
        if off >= len(self.strings):
            return None
        end = self.strings.find(b"\0", off)
        return self.strings[off:end]

    def candidate_string_columns(self):
        if self.raw:
            return set()
        cols = []
        for c in range(self.fields):
            nonzero = False
            ok = True
            for rec in self.records:
                v = rec[c]
                if v == 0:
                    continue
                nonzero = True
                if v not in self.string_starts:
                    ok = False
                    break
            if ok and nonzero:
                cols.append(c)
        return set(cols)


def detect_string_columns(*dbcs):
    cols = None
    for d in dbcs:
        cand = d.candidate_string_columns()
        # a column that is all zero in this file gives no information either way
        allzero = {c for c in range(d.fields) if all(rec[c] == 0 for rec in d.records)}
        cand |= allzero
        cols = cand if cols is None else cols & cand
    # drop columns that are zero in every file
    return {c for c in cols if any(any(rec[c] for rec in d.records) for d in dbcs)}


def decoded(d, rec, string_cols):
    return tuple(d.string(v) if c in string_cols else v for c, v in enumerate(rec))


def write(path, fields, rows, string_cols):
    """rows: list of decoded tuples (bytes for string columns, int otherwise)."""
    block = bytearray(b"\0")
    offsets = {b"": 0}
    out = []
    for row in rows:
        rec = []
        for c, v in enumerate(row):
            if c in string_cols:
                s = v or b""
                if s not in offsets:
                    offsets[s] = len(block)
                    block += s + b"\0"
                rec.append(offsets[s])
            else:
                rec.append(v)
        out.append(rec)
    with open(path, "wb") as f:
        f.write(HDR.pack(b"WDBC", len(out), fields, fields * 4, len(block)))
        fmt = "<" + "I" * fields
        for rec in out:
            f.write(struct.pack(fmt, *rec))
        f.write(block)
