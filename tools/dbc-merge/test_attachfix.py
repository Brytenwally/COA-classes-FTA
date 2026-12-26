import os
import struct
import tempfile

import attachfix


def dbc(path, rows):
    with open(path, "wb") as f:
        f.write(struct.pack("<4s4I", b"WDBC", len(rows), 3, 12, 1) + b"".join(struct.pack("<3I", *r) for r in rows) + b"\0")


with tempfile.TemporaryDirectory() as d:
    p = lambda n: os.path.join(d, n)
    dbc(p("fta"), [(1, 10, 0)])
    dbc(p("merged"), [(1, 10, 0), (2, 11, 0), (3, 11, 5), (4, 12, 99)])
    dbc(p("effects"), [(5, 0, 0)])
    assert attachfix.convert(p("fta"), p("merged"), p("effects"), p("out")) == [2, 4]
    assert [attachfix.first(r) for r in attachfix.load(p("out"))[2]] == [1, 3]
print("ok")
