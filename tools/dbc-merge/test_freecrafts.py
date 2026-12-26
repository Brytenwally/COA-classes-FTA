"""python test_freecrafts.py"""
import os
import struct
import tempfile

import freecrafts as fc


def table(path, rows):
    strings = bytearray(b"\0")
    out = b""
    for row in rows:
        fields = [0] * 234
        for field, value in row.items():
            if isinstance(value, str):
                strings_at = len(strings)
                strings += value.encode() + b"\0"
                value = strings_at
            fields[field] = value & 0xFFFFFFFF
        out += struct.pack("<234I", *fields)
    open(path, "wb").write(struct.pack("<4s4I", b"WDBC", len(rows), 234, 936, len(strings)) + out + strings)


def recipe(spell, name="Recipe", family=0, flags=0):
    return {0: spell, fc.ATTRIBUTES: 0x10020, fc.CAST_TIME: 14, fc.COST_PCT: 40, fc.REAGENTS: 2000155,
            fc.REAGENTS + 8: 3, fc.EFFECT: 24, 107: 11521, fc.NAME: name, fc.TEXT: "Create one.", fc.FAMILY: family,
            fc.FLAGS + 2: flags}


def main():
    assert fc.retarget("${$m1+0+$AP*1} $s2% $/5;s1 $808967h% for $d. $ghis:her; $o1", 7) == \
        "${$7m1+0+$AP*1} $7s2% $/5;7s1 $808967h% for $7d. $ghis:her; $7o1"
    with tempfile.TemporaryDirectory() as folder:
        source, out, again = (os.path.join(folder, n) for n in ("a", "b", "c"))
        table(source, [
            recipe(803766, "Create Bone Reliquary"), {0: 803767, fc.EFFECT: 136, fc.CAST_TIME: 1, fc.TEXT: "Restores $s1%."},
            recipe(802811, "Bushcraft Glider", 27, 1), recipe(803673, "2 Bushcraft Gliders", 27),
            {0: 803648, fc.ATTRIBUTES: 0x10000000, fc.FAMILY: 27, fc.FLAGS + 2: 0x40000000, fc.TEXT: "Hop on."},
            recipe(807926), {0: 807954, fc.TARGETS: 0x10, fc.EQUIPPED: 2, fc.EFFECT: 54, fc.MISC: 1009, fc.DURATION: 42, fc.TEXT: "Oil $d"},
            recipe(804682), {0: 807955, fc.EFFECT: 50, fc.TARGET_A: 47, fc.DURATION: 6, fc.TEXT: "x"}, {0: 997616},
            {0: 5, fc.EFFECT: 24, fc.REAGENTS: 9, fc.TEXT: "stock"}])
        before = fc.Spells(source)
        spells = fc.Spells(source)
        done, left = fc.convert(spells)
        assert done == [802811, 803673, 803766, 804682, 807926] and len(done) + len(left) == len(fc.CRAFTS) + len(fc.COPIES)
        spells.save(out)
        new = fc.Spells(out)
        for spell in done:
            assert not any(new.get(spell, f) for f in range(fc.REAGENTS, fc.REAGENTS + 16)) and not new.get(spell, fc.COST_PCT)
            assert not new.get(spell, fc.ATTRIBUTES) & 0x20 and new.get(spell, 107) == 0
        assert (new.get(803766, fc.EFFECT), new.get(803766, fc.TRIGGER), new.get(803766, fc.COOLDOWN)) == (64, 803767, 60000)
        assert new.text(803766, fc.NAME) == "Bone Reliquary" and new.text(803766, fc.TEXT) == "Restores $803767s1%."
        assert new.text(803673, fc.NAME) == "Bushcraft Glider" and new.get(802811, fc.FLAGS + 2) == 0x40000001
        assert new.get(802811, fc.ATTRIBUTES) == 0x10010000
        assert (new.get(807926, fc.EFFECT), new.get(807926, fc.MISC), new.get(807926, fc.TARGETS)) == (54, 1009, 0x10)
        assert (new.get(804682, fc.EFFECT), new.get(804682, fc.MISC), new.get(804682, fc.TRIGGER + 1)) == (50, 31511, 997616)
        for spell in (5, 803767, 807955):  # nothing else moves
            assert all(before.get(spell, f) == new.get(spell, f) for f in range(234)) and before.text(spell, fc.TEXT) == new.text(spell, fc.TEXT)
        assert fc.convert(new)[0] == []
        new.save(again)
        assert open(out, "rb").read() == open(again, "rb").read()
    print("ok")


main()
