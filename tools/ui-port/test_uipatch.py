"""Checks uipatch.py's XML edits and path handling on synthetic input.

    python test_uipatch.py
"""
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import uipatch  # noqa: E402


class EditXml(unittest.TestCase):
    PATH = "Interface\\SharedXML\\Panels.xml"
    NEED = {"INTERFACE\\SHAREDXML\\PANELS.LUA", "INTERFACE\\SHAREDXML\\UTIL\\MIXIN.LUA"}

    def edit(self, text):
        return uipatch.edit_xml(text, self.PATH, self.NEED)

    def test_function_handlers(self):
        out = self.edit('<Scripts><OnLoad function="Panel_OnLoad"/>'
                        '<OnEvent function="OnEventToMethod"/>'
                        '<OnEnter function="FrameUtil.PassOnEnterToParent"/>'
                        '<OnClick function="Panel_OnClick" />'
                        '<OnTextChanged function="Box_OnTextChanged"/></Scripts>')
        self.assertIn("<OnLoad>Panel_OnLoad(self)</OnLoad>", out)
        self.assertIn("<OnEvent>OnEventToMethod(self, event, ...)</OnEvent>", out)
        self.assertIn("<OnEnter>FrameUtil.PassOnEnterToParent(self, motion)</OnEnter>", out)
        self.assertIn("<OnClick>Panel_OnClick(self, button, down)</OnClick>", out)
        self.assertIn("<OnTextChanged>Box_OnTextChanged(self, userInput)</OnTextChanged>", out)
        self.assertNotIn("function=", out)

    def test_body_handlers_stay(self):
        text = "<OnShow>\n  self:Update()\n</OnShow>"
        self.assertEqual(self.edit(text), text)

    def test_mixins_dropped(self):
        out = self.edit('<Button name="T" mixin="UIButtonMixin" virtual="true"><Frame mixin=""/></Button>')
        self.assertEqual(out, '<Button name="T" virtual="true"><Frame/></Button>')

    def test_includes(self):
        out = self.edit('<Script file="Panels.lua"/>\n<Script file="Missing.lua"/>\n'
                        '<Include file="Interface\\SharedXML\\Util\\Mixin.lua"/>')
        self.assertIn('<Script file="Panels.lua"/>', out)
        self.assertNotIn("Missing.lua", out)
        self.assertIn('<Include file="Interface\\FrameXML\\CoA\\SharedXML\\Util\\Mixin.lua"/>', out)


class Extract(unittest.TestCase):
    LUA = """local function Helper() return 1 end
CAP = 10
-- function Wanted() end
LIST = {
    "a", -- function LIST2 = {
    b = function() if x then return 1 end end,
}
function Wanted(a, b)
    for i = 1, 3 do if a then b = "end" end end
    return function() return b end
end
function Wanted_More() end
LONG = CAP
    + 1
AFTER = 2"""

    def test_lua(self):
        self.assertEqual(uipatch.lua_statement(self.LUA, "CAP"), "CAP = 10")
        self.assertTrue(uipatch.lua_statement(self.LUA, "LIST").endswith("end end,\n}"))
        got = uipatch.lua_statement(self.LUA, "Wanted")
        self.assertTrue(got.startswith("function Wanted(a, b)") and got.endswith("return b end\nend"))
        self.assertEqual(uipatch.lua_statement(self.LUA, "LONG"), "LONG = CAP\n    + 1")
        self.assertEqual(uipatch.lua_statement(self.LUA, "AFTER"), "AFTER = 2")
        self.assertIsNone(uipatch.lua_statement(self.LUA, "Helper"))
        mixin = "M = {}\nfunction M:A(x)\n  if x then return end\nend\nfunction N:A() end\nfunction M.B() return 1 end\nX = 1"
        self.assertEqual(uipatch.lua_methods(mixin, "M"),
                         ["function M:A(x)\n  if x then return end\nend", "function M.B() return 1 end"])

    def test_xml(self):
        xml = ('<Ui><Font name="F" inherits="G" virtual="true"/><Frame name="T" virtual="true"><Frames><Frame name="x"/>'
               '<Frame name="y"></Frame></Frames></Frame><Frame name="U"/></Ui>')
        self.assertEqual(uipatch.xml_element(xml, "F"), '<Font name="F" inherits="G" virtual="true"/>')
        self.assertTrue(uipatch.xml_element(xml, "T").endswith('<Frame name="y"></Frame></Frames></Frame>'))
        self.assertIsNone(uipatch.xml_element(xml, "Z"))


class Strings(unittest.TestCase):
    def dbc(self, rows):
        import struct
        table = b"\0"
        offsets = {}
        for _, tag, text in rows:
            for value in (tag, text):
                if value not in offsets:
                    offsets[value] = len(table)
                    table += value.encode("latin-1") + b"\0"
        fields = 20
        body = b"".join(struct.pack("<%dI" % fields, i, 1, offsets[tag], offsets[text], *([0] * 16))
                        for i, tag, text in rows)
        return b"WDBC" + struct.pack("<4I", len(rows), fields, fields * 4, len(table)) + body + table

    def test_reads_tag_and_text(self):
        body = self.dbc([(1, "COA_CA_TITLE", "Character Advancement"), (2, "bad tag!", "x"),
                         (3, "TALENT_FRAME_GATE_TOOLTIP_FORMAT", 'Spend %d more "points"\nin %s')])

        class Reader:
            def has(self, name):
                return name == uipatch.GLOBAL_STRINGS_DBC

            def read(self, name):
                return body
        pairs = uipatch.coa_strings([("patch-M.MPQ", Reader())])
        self.assertEqual(pairs, [("COA_CA_TITLE", "Character Advancement"),
                                 ("TALENT_FRAME_GATE_TOOLTIP_FORMAT", 'Spend %d more "points"\nin %s')])

    def test_lua_quote(self):
        self.assertEqual(uipatch.lua_quote('a "b"\\c\nd'), '"a \\"b\\"\\\\c\\nd"')


class Atlases(unittest.TestCase):
    def test_nine_slice_layouts(self):
        text = 'NineSliceLayouts = {\n\tA = {\n\t\tX = { atlas = "a-1" },\n\t},\n\tB = {\n\t\tX = { atlas = "b-1" }\n\t}\n};\n'
        layouts = uipatch.nine_slice_layouts(text)
        self.assertEqual(sorted(layouts), ["A", "B"])
        self.assertIn('"a-1"', layouts["A"])
        self.assertNotIn('"b-1"', layouts["A"])

    def test_exact_match(self):
        self.assertFalse(uipatch.exact_match_ok("Class"))
        self.assertTrue(uipatch.exact_match_ok("ui-x"))
        self.assertTrue(uipatch.exact_match_ok("EnchantSlotBorder"))


class Globals(unittest.TestCase):
    @unittest.skipUnless(__import__("shutil").which("lua5.1"), "needs lua5.1")
    def test_fta_values_win_tables_merge(self):
        import subprocess
        lua = ("CoACompat = {}\nA = {1, 2}; B = {x = 1}; F = function() return 'fta' end; N = 5\n"
               + uipatch.snapshot_lua(["A", "B", "F", "N", "Z"])
               + "A = {2, 3}; B = {x = 9, y = 2}; F = function() return 'coa' end; N = 9; Z = 1\n"
               + uipatch.RESTORE_LUA
               + "print(table.concat(A, ','), B.x, B.y, F(), N, Z, CoACompat.CoAGlobals.F())\n")
        out = subprocess.run(["lua5.1", "-"], input=lua, capture_output=True, text=True)
        self.assertEqual(out.stdout.split(), ["1,2,3", "1", "2", "fta", "5", "1", "coa"])

    def test_classes_without_a_name_leave_the_list(self):
        import subprocess
        lua = ("CoACompat = {}\nCLASS_SORT_ORDER = {'WARRIOR', 'MAGE'}\n"
               "LOCALIZED_CLASS_NAMES_MALE = {WARRIOR = 'Warrior', MAGE = 'Mage', TINKER = 'Tinker'}\n"
               + uipatch.snapshot_lua(["CLASS_SORT_ORDER"])
               + "CLASS_SORT_ORDER = {'HERO', 'WARRIOR', 'TINKER'}\n"
               + uipatch.RESTORE_LUA
               + "print(table.concat(CLASS_SORT_ORDER, ','))\n")
        out = subprocess.run(["lua5.1", "-"], input=lua, capture_output=True, text=True)
        self.assertEqual(out.stdout.strip(), "WARRIOR,MAGE,TINKER")

    def test_no_power_functions_left(self):
        import subprocess
        lua = ("CoACompat = {FTAGlobals = {}}\nUnitPvEPower = print; UnitPvPPower = print\n"
               + uipatch.RESTORE_LUA + "print(UnitPvEPower, UnitPvPPower)\n")
        out = subprocess.run(["lua5.1", "-"], input=lua, capture_output=True, text=True)
        self.assertEqual(out.stdout.split(), ["nil", "nil"])


class ArchiveOrder(unittest.TestCase):
    def test_locale_patches_in_client_order(self):
        import tempfile
        import artpatch
        folder = tempfile.mkdtemp()
        os.mkdir(os.path.join(folder, "enUS"))
        names = ["common.MPQ", "patch.MPQ", "patch-2.MPQ", "patch-O.MPQ", "enUS/locale-enUS.MPQ",
                 "enUS/patch-enUS-3.MPQ", "enUS/patch-enUS.MPQ", "enUS/patch-enUS-2.MPQ"]
        for name in names:
            open(os.path.join(folder, name), "wb").close()
        reader, artpatch.MpqReader = artpatch.MpqReader, lambda path: None
        try:
            order = [rel.replace(os.sep, "/") for rel, _ in artpatch.open_archives(folder)]
        finally:
            artpatch.MpqReader = reader
        self.assertEqual(order, ["common.MPQ", "enUS/locale-enUS.MPQ", "enUS/patch-enUS.MPQ",
                                 "enUS/patch-enUS-2.MPQ", "enUS/patch-enUS-3.MPQ", "patch.MPQ",
                                 "patch-2.MPQ", "patch-O.MPQ"])


class Toc(unittest.TestCase):
    def test_string_functions_first_window_last(self):
        toc = "# comment\r\n## Interface: 30300\r\nGlobalStrings.lua\r\nRestrictedExecution.lua\r\n"
        self.assertEqual(uipatch.toc_with_window(toc).split("\r\n"),
                         ["# comment", "## Interface: 30300", "CoA\\SharedXML\\TypeExtensions\\string.lua",
                          "GlobalStrings.lua", "RestrictedExecution.lua", "CoATalents.xml", ""])


class Paths(unittest.TestCase):
    def test_norm(self):
        self.assertEqual(uipatch.norm("Interface\\FrameXML\\..\\SharedXML\\./Util/Mixin.lua"),
                         "Interface\\SharedXML\\Util\\Mixin.lua")

    def test_relocate(self):
        self.assertEqual(uipatch.relocate("Interface\\AddOns\\Descension_CoATalents\\CoATalentFrame.xml"),
                         "Interface\\FrameXML\\CoA\\AddOns\\Descension_CoATalents\\CoATalentFrame.xml")


class Resources(unittest.TestCase):
    def test_edits(self):
        text = ('local buff = 500706\nif IsSpellIDKnown(804584) or IsSpellKnown(92112) then\n'
                '\tprint("CoAResourceOrbMixinPrimalist:SetShowText")\n'
                'C_CharacterAdvancement.IsKnownID(31183) x = 1500706 y = 0.500706\n'
                'x = AuraUtil.GetDebuff("player", 500706, true) y = AuraUtil.GetDebuff("target", 1)\n'
                'self.UpdateTooltip = CoAMultiCastFlyoutButtonMixin.OnEnter(self)\n')
        out = uipatch.edit_resource(text, {500706: 692094, 31183: 1})
        self.assertEqual(out, 'local buff = 692094\nif CoACompat.IsSpellLineKnown(804584) or '
                         'CoACompat.IsSpellLineKnown(92112) then\n'
                         'C_CharacterAdvancement.IsKnownID(31183) x = 1500706 y = 0.500706\n'
                         'x = CoACompat.GetPlayerAura("player", 692094, true) y = AuraUtil.GetDebuff("target", 1)\n'
                         'self.UpdateTooltip = nil\n')

    def test_spell_stacks(self):
        def row(**columns):
            values = [0] * 234
            for name, value in columns.items():
                values[int(name[1:])] = value & 0xFFFFFFFF
            return struct.pack("<234I", *values)
        rows = [row(c0=10, c49=4, c208=32, c210=1),                                             # the resource
                row(c0=11, c96=107, c111=31, c126=1, c75=1, c81=1, c208=32),                     # +2, effect 2
                row(c0=12, c95=107, c110=31, c122=1, c74=1, c80=0, c208=32),                     # another aura's
                row(c0=13, c95=107, c110=31, c123=1, c74=1, c80=0, c208=33),                     # another family
                row(c0=14)]
        body = struct.pack("<4s4I", b"WDBC", len(rows), 234, 936, 1) + b"".join(rows) + b"\0"
        stacks, unknown = uipatch.spell_stacks(body, {10, 14, 99})
        self.assertEqual((stacks, unknown), ({10: [4, 11, 2]}, [99]))
        self.assertIn("[10] = { 4, 11, 2 },", uipatch.stacks_lua(stacks))

    def test_layer_leaves_coa_files_in(self):
        # A name the layer defines keeps CoA's file with that name out of the patch: Spell.lua needs C_Spell.lua.
        layer = uipatch.compat_files()
        names = set(uipatch.layer_names(layer))
        for _, body in layer:
            names |= uipatch.uideps.lua_names(body.decode("latin-1"))[0]
        self.assertIn("ExtraActionButtonMixin", names)
        self.assertNotIn("C_Spell", names)

    def test_bindings(self):
        out = uipatch.with_bindings('<Bindings>\n<Binding name="JUMP">\n</Binding>\n</Bindings>\n')
        self.assertEqual(out.count("</Bindings>"), 1)
        self.assertEqual(out.count('header="COA_MULTICAST"'), 1)
        self.assertIn("ActionButtonUp(6);", out)
        self.assertTrue(out.endswith("</Bindings>\n"))


if __name__ == "__main__":
    unittest.main()
