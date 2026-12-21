"""Test talentdata.py on small synthetic DBCs; the output must load in Lua 5.1 with the right values.

    python test_talentdata.py        (needs lua5.1 or lua on PATH)
"""
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import talentdata  # noqa: E402


class Strings:
    def __init__(self, first):
        # Like ChrSpecs.dbc: the block starts with a real string, so offset 0 is not empty.
        self.data = bytearray()
        self.offsets = {}
        self.add(first)
        self.add("")

    def add(self, text):
        if text not in self.offsets:
            self.offsets[text] = len(self.data)
            self.data += text.encode("utf-8") + b"\0"
        return self.offsets[text]


def write_dbc(path, fields, rsize, records, strings):
    with open(path, "wb") as f:
        f.write(struct.pack("<4s4I", b"WDBC", len(records), fields, rsize, len(strings.data)))
        for rec in records:
            assert len(rec) == rsize
            f.write(rec)
        f.write(strings.data)


def dword_record(fields, values):
    rec = bytearray(fields * 4)
    for col, value in values.items():
        struct.pack_into("<I", rec, col * 4, value)
    return bytes(rec)


def build(folder):
    s = Strings("BARBARIAN")
    classes = [dword_record(56, {0: 12, 55: s.offsets["BARBARIAN"]}), dword_record(56, {0: 1, 55: s.add("WARRIOR")})]
    write_dbc(os.path.join(folder, "ChrClasses.dbc"), 56, 224, classes, s)

    s = Strings("None")
    class_types = [dword_record(23, {0: 14, 1: s.add("Barbarian"), 2: 12, 4: 1, 6: s.add("Barbarian")}),
                   dword_record(23, {0: 5, 1: s.add("RebornWarrior"), 2: 1, 4: 0})]
    write_dbc(os.path.join(folder, "CharacterAdvancementClassTypes.dbc"), 23, 92, class_types, s)

    s = Strings("None")
    tabs = [dword_record(19, {0: 87, 1: s.add("Class")}), dword_record(19, {0: 31, 1: s.add("Brutality")})]
    write_dbc(os.path.join(folder, "CharacterAdvancementTabTypes.dbc"), 19, 76, tabs, s)

    s = Strings("BARBARIAN")
    spec = {0: 2, 1: s.offsets["BARBARIAN"], 2: s.add("BRUTALITY"), 3: s.add("Ability_Warrior_BloodFrenzy"), 5: 1,
            8: s.add("Agility"), 9: s.add("None"), 10: s.add("None"), 11: 1, 17: s.add("Normal"),
            18: s.add("ENERGY"), 19: s.add("NONE"), 20: s.add("NONE"), 21: s.add("NONE"), 22: s.add("NONE"),
            23: s.add("NONE"), 24: 802792, 25: 804414, 27: 500059, 28: 4001,
            29: s.add("Brutality"), 46: s.add('Embrace "true" barbarism\\rage\nnext line'), 63: 1, 64: 2}
    # CoA's real rows point every string column somewhere, as offset 0 is a string here.
    for col in list(range(30, 45)) + list(range(47, 62)):
        spec.setdefault(col, s.offsets[""])
    write_dbc(os.path.join(folder, "ChrSpecs.dbc"), 65, 260, [dword_record(65, spec)], s)

    s = Strings("")
    essence = [dword_record(9, {0: 1, 1: 10, 2: 12, 7: 8, 8: 1}), dword_record(9, {0: 2, 1: 11, 2: 12, 7: 9, 8: 2}),
               dword_record(9, {0: 3, 1: 10, 2: 12, 3: 1, 7: 99, 8: 99}),  # flagged: left out
               dword_record(9, {0: 4, 1: 10, 2: 1, 7: 5, 8: 5})]  # stock class: left out
    write_dbc(os.path.join(folder, "CharacterAdvancementEssence.dbc"), 9, 36, essence, s)

    s = Strings("")

    def entry(entry_id, tab, kind, name, spells, x, y, connected=(), flags=0, required=(), class_type=14):
        rec = bytearray(talentdata.CA_RECORD_SIZE)
        put = lambda off, v: struct.pack_into("<I", rec, off, v)
        put(0, entry_id)
        put(4, s.add(kind))
        for i, v in enumerate(required):
            put(8 + 4 * i, v)
        for i, v in enumerate(spells):
            put(20 + 4 * i, v)
        put(56, 1)
        put(104, 20)
        put(112, 10)
        put(128, class_type)
        put(132, tab)
        put(156, 8)
        put(188, s.add(name))
        put(256, s.add("Spell_Nature_MoonGlow"))
        put(260, s.add(""))
        struct.pack_into("<f", rec, 398, x)
        struct.pack_into("<f", rec, 402, y)
        struct.pack_into("<f", rec, 406, 64.0)
        struct.pack_into("<f", rec, 410, 64.0)
        for i, v in enumerate(connected):
            put(415 + 4 * i, v)
        put(479, flags)
        put(604, s.add("TOP"))
        put(608, s.add("TEAL"))
        put(612, s.add("SpendCircle"))
        return bytes(rec)

    entries = [entry(4001, 31, "Ability", "Brutality", [802792], 4.0, 0.0, connected=[4002, 999999], flags=0x2002),
               entry(4002, 31, "Talent", "Blood \"Frenzy\"", [700001, 700002, 700003], 4.5, 1.0, required=[4001]),
               entry(4003, 87, "Talent", "Relentless", [700010], 1.0, 2.0),
               entry(4004, 99, "Talent", "No spec", [700011], 1.0, 2.0),  # unknown tab: left out
               entry(4005, 87, "Talent", "Stock", [700012], 1.0, 2.0, class_type=5)]  # stock class: left out
    write_dbc(os.path.join(folder, "CharacterAdvancement.dbc"), 179, talentdata.CA_RECORD_SIZE, entries, s)


LUA_CHECK = r"""
for line in io.lines(dir .. "/CoATalentData.files") do dofile(dir .. "/" .. line) end
local d = COA_TALENT_DATA
local function check(cond, what) if not cond then error("failed: " .. what) end end
local n = 0 for _ in pairs(d.Entries) do n = n + 1 end
check(n == 3, "3 entries, got " .. n)
local e = d.Entries[4001]
check(e.Class == "Barbarian" and e.ClassID == 12 and e.Tab == "Brutality" and e.SpecID == 2, "entry 4001 identity")
check(e.Type == "Ability" and e.Spells[1] == 802792 and #e.Spells == 1, "entry 4001 spells")
check(e.PositionX == 4 and e.PositionY == 0 and e.SizeX == 64, "entry 4001 position")
check(#e.ConnectedNodes == 1 and e.ConnectedNodes[1] == 4002, "entry 4001 connections")
check(e.Flags == 0x2002 and e.RequiredLevel == 20 and e.RequiredTEInvestment == 8, "entry 4001 flags/level")
check(e.NodeType == "SpendCircle" and e.Color == "TEAL" and e.Anchor == "TOP", "entry 4001 node look")
local t = d.Entries[4002]
check(t.Name == 'Blood "Frenzy"' and #t.Spells == 3 and t.RequiredIDs[1] == 4001 and t.PositionX == 4.5, "entry 4002")
check(d.Entries[4003].SpecID == 0 and d.Entries[4003].Tab == "Class", "class tree entry")
local s = d.Specs[2]
check(s.Class == "BARBARIAN" and s.Spec == "BRUTALITY" and s.Name == "Brutality", "spec identity")
check(s.Description == 'Embrace "true" barbarism\\rage\nnext line', "spec description escaping")
check(s.MeleeDPS == true and s.Tank == false and s.Leather == true and s.Plate == false, "spec roles and armor")
check(s.PrimaryStats[1] == "Agility" and #s.PrimaryStats == 1, "spec stats")
check(s.PrimaryResources[1] == "ENERGY" and #s.SecondaryResources == 0, "spec resources")
check(s.ExampleSpells[1] == 802792 and s.ExampleSpells[2] == 804414 and s.PassiveSpell == 500059, "spec spells")
check(s.PassiveID == 4001 and s.SortOrder == 1 and s.DifficultyRating == "Normal", "spec misc")
check(d.Essence[12][10][1] == 8 and d.Essence[12][11][2] == 2 and d.Essence[1] == nil, "essence")
check(d.ClassTypes[14].Token == "BARBARIAN" and d.ClassTypes[5] == nil, "class types")
check(d.TabTypes[31] == "Brutality", "tab types")
print("ok")
"""


def lua_binary():
    for name in ("lua5.1", "lua"):
        if shutil.which(name):
            return name
    return None


class TalentDataTest(unittest.TestCase):
    def test_output_loads_in_lua(self):
        lua = lua_binary()
        if not lua:
            self.skipTest("no lua5.1 on PATH")
        with tempfile.TemporaryDirectory() as tmp:
            dbc, out = os.path.join(tmp, "dbc"), os.path.join(tmp, "out")
            os.makedirs(dbc)
            build(dbc)
            files, _ = talentdata.write(talentdata.load(dbc), out)
            self.assertEqual(files, ["CoATalentData.lua", "CoATalentData_Barbarian.lua"])
            script = 'local dir = "' + out.replace("\\", "/") + '"\n' + LUA_CHECK
            result = subprocess.run([lua, "-"], input=script, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), "ok")


if __name__ == "__main__":
    unittest.main()
