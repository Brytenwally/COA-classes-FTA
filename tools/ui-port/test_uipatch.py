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


class Paths(unittest.TestCase):
    def test_norm(self):
        self.assertEqual(uipatch.norm("Interface\\FrameXML\\..\\SharedXML\\./Util/Mixin.lua"),
                         "Interface\\SharedXML\\Util\\Mixin.lua")

    def test_relocate(self):
        self.assertEqual(uipatch.relocate("Interface\\AddOns\\Descension_CoATalents\\CoATalentFrame.xml"),
                         "Interface\\FrameXML\\CoA\\AddOns\\Descension_CoATalents\\CoATalentFrame.xml")


if __name__ == "__main__":
    unittest.main()
