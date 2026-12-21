"""Checks uipatch.py's XML edits and path handling on synthetic input.

    python test_uipatch.py
"""
import os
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
        self.assertIn("<OnTextChanged>Box_OnTextChanged(self)</OnTextChanged>", out)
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


class Paths(unittest.TestCase):
    def test_norm(self):
        self.assertEqual(uipatch.norm("Interface\\FrameXML\\..\\SharedXML\\./Util/Mixin.lua"),
                         "Interface\\SharedXML\\Util\\Mixin.lua")

    def test_relocate(self):
        self.assertEqual(uipatch.relocate("Interface\\AddOns\\Descension_CoATalents\\CoATalentFrame.xml"),
                         "Interface\\FrameXML\\CoA\\AddOns\\Descension_CoATalents\\CoATalentFrame.xml")


if __name__ == "__main__":
    unittest.main()
