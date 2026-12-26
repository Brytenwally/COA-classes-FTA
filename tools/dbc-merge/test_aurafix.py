import os
import struct
import tempfile

import aurafix


def dbc(path, rows):
    with open(path, "wb") as f:
        f.write(struct.pack("<4s4I", b"WDBC", len(rows), 234, 936, 1))
        for spell, auras in rows:
            row = [0] * 234
            row[0], row[95:98] = spell, auras
            f.write(struct.pack("<234I", *row))
        f.write(b"\0")


with tempfile.TemporaryDirectory() as d:
    p = lambda n: os.path.join(d, n)
    dbc(p("fta"), [(1, [354, 0, 0])])
    dbc(p("in"), [(1, [354, 0, 0]), (2, [354, 107, 42]), (3, [316, 317, 4])])
    changed, kept = aurafix.convert(p("fta"), p("in"), p("out"))
    assert dict(changed) == {354: 1, 317: 1} and kept == [1]
    data = open(p("out"), "rb").read()
    assert [struct.unpack_from("<3I", data, 20 + i * 936 + 380) for i in range(3)] == [(354, 0, 0), (4, 107, 42), (316, 4, 4)]
    assert len(data) == os.path.getsize(p("in"))
print("ok")
