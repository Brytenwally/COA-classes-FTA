import os
import struct
import subprocess
import sys
import tempfile

from mpqlib import MpqReader, write_mpq

row = lambda kit: struct.pack("<38i", kit, *range(1, 17), 13, -1, 7, -1, *range(21, 38))
table = struct.pack("<4s4I", b"WDBC", 2, 38, 152, 1) + row(219) + row(220) + b"\0"
with tempfile.TemporaryDirectory() as d:
    a, b = os.path.join(d, "a.mpq"), os.path.join(d, "b.mpq")
    write_mpq(a, [("DBFilesClient\\SpellVisualKit.dbc", table), ("DBFilesClient\\Spell.dbc", b"x" * 9000)])
    here = os.path.dirname(os.path.abspath(__file__))
    run = lambda *k: subprocess.run([sys.executable, os.path.join(here, "kitfix.py"), a, b, *k], capture_output=True)
    assert run().returncode == 0
    r = MpqReader(b)
    out = r.read("DBFilesClient\\SpellVisualKit.dbc")
    assert r.read("DBFilesClient\\Spell.dbc") == b"x" * 9000
    r.close()
    assert out[:20 + 152] == table[:20 + 152]
    new = struct.unpack_from("<38i", out, 20 + 152)
    assert new == (220, *range(1, 17), -1, -1, -1, -1, *range(21, 38))
    assert run("5").returncode != 0
print("ok")
