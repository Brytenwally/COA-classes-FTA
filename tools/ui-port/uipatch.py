"""Builds patch-O.mpq: CoA's talent window on FTA's client.

    python uipatch.py <CoA client folder> <FTA client folder> <talent data folder> <out.mpq> [report folder]

<talent data folder> is the output of talentdata.py. The patch holds:

* the talent data and the compatibility layer (client/CoACompat in this repository), then CoA's window and
  the framework it needs (the files uideps.py finds, read from the user's CoA client), all under
  Interface\\FrameXML\\CoA\\ so they load from FrameXML: Interface\\FrameXML\\CoATalents.xml lists them in
  CoA's own load order, and FTA's FrameXML.toc (the copy the client loads last) gets that file as its
  last line;
* CoA's interface strings the window uses that FTA lacks (from CoA's GlobalStrings.lua);
* the art: textures the window's files name, and the textures of the atlases they use, where FTA's client
  lacks them. AtlasInfo.lua keeps only those atlases.

It also holds CoA's class resource displays (Interface\\FrameXML\\Ascension_CoAResources: Insanity, Heat and
Embers, Solar Power, the Necromancer's minion bar, ...). Their spell ids are mapped to the merged ones
(docs/spell-id-remap.tsv; a flat copy of the tools keeps the file next to this script) and
Compat\\SpellStacks.lua gives each resource's highest stack count, read from the Spell.dbc of FTA's client
(patch-J must be installed or built into the client folder first).

Left out: CoA's GlobalOverwrites.lua (it replaces stock functions; the layer has the few the window needs)
and the Collections addon (the layer has a stand-in host frame).

CoA's XML is edited for the 3.3.5 parser: <OnX function="F"/> handlers become script bodies calling F,
mixin="..." attributes are dropped (CoA's templates also mix in from OnLoad), and includes of files that
are not in the patch are dropped.

The report folder (default: next to the patch) gets included.tsv (every file in the patch, its size and
why), missing.tsv (names the window uses that nothing defines: to check) and atlases.tsv.
No client file is stored in this repository: the tool reads both clients at build time.
"""

import os
import re
import struct
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "dbc-merge"))
import uideps  # noqa: E402
from artpatch import open_archives  # noqa: E402
from mpqlib import MpqWriter  # noqa: E402

# The repo keeps the layer in client/CoACompat; a flat copy of the tools keeps
# it next to this script, in CoACompat/.
COMPAT_DIR = next((p for p in (
    os.path.normpath(os.path.join(HERE, "..", "..", "client", "CoACompat")),
    os.path.join(HERE, "CoACompat")) if os.path.isdir(p)), None)
# A "%s"/"%d" literal needs this many fixed letters to pick atlases.
PATTERN_MIN_FIXED = 6
NINE_SLICE_LAYOUTS = "INTERFACE\\SHAREDXML\\NINESLICELAYOUTS.LUA"
TARGET = "Interface\\FrameXML\\CoA\\"
LOADER = "Interface\\FrameXML\\CoATalents.xml"
FRAMEXML_TOC = "Interface\\FrameXML\\FrameXML.toc"
GLOBAL_STRINGS_DBC = "DBFilesClient\\GlobalStrings.dbc"
ATLAS_INFO = "INTERFACE\\SHAREDXML\\ATLASINFO.LUA"

BINDINGS = "Interface\\FrameXML\\Bindings.xml"
SPELL_DBC = "DBFilesClient\\Spell.dbc"
RESOURCES = "INTERFACE\\FRAMEXML\\ASCENSION_COARESOURCES\\"
REMAP = next((p for p in (os.path.normpath(os.path.join(HERE, "..", "..", "docs", "spell-id-remap.tsv")),
                          os.path.join(HERE, "spell-id-remap.tsv")) if os.path.isfile(p)), None)

FOLLOW = [f for f in uideps.FOLLOW if "DESCENSION_COLLECTIONS" not in f]
EXCLUDE = [
    "INTERFACE\\FRAMEXML\\UTIL\\GLOBALOVERWRITES.LUA",
    "INTERFACE\\ADDONS\\DESCENSION_COLLECTIONS\\",
    # These two replace the client's error handler, xpcall and PlaySound for everything; the layer
    # (CoACompat_Client.lua) has what the window needs of them.
    "INTERFACE\\SHAREDXML\\UTIL\\SHAREDOVERWRITES.LUA",
    "INTERFACE\\SHAREDXML\\ERRORHANDLER\\",
    RESOURCES + "ASCENSION_TEMPLARRESOURCE.LUA",  # CoA's client does not load it either
]
# Edits of the resource displays (after the spell ids are mapped).
RESOURCE_EDITS = [
    # The client forgets a spell's first rank when it learns the next: ask for any rank.
    (re.compile(r"\bIsSpell(?:ID)?Known\("), "CoACompat.IsSpellLineKnown("),
    (re.compile(r'\bAuraUtil\.Get(?:Buff|Debuff)\("player",'), 'CoACompat.GetPlayerAura("player",'),
    # A debug message left in CoA's file.
    (re.compile(r'^[ \t]*print\("CoAResourceOrbMixinPrimalist:SetShowText"\)[^\n]*\n', re.M), ""),
    # It calls OnEnter instead of naming it: endless once SetHyperlink returns something.
    (re.compile(r"self\.UpdateTooltip = CoAMultiCastFlyoutButtonMixin\.OnEnter\(self\)"), "self.UpdateTooltip = nil"),
]
# Single functions, constants, fonts and templates the window uses from CoA files that stay out (CoA's
# changed copies of stock files). They are copied one by one at build time, when FTA lacks them.
EXTRACT = """
GameTooltip_GenericTooltip GameTooltip_AddSpacer GameTooltip_AddIDLine GetScaledCursorPosition GetScreenSize
CHARACTER_ADVANCEMENT_CLASS_ORDER CA_USE_GATES_DEBUG IS_PRESET_CHANGE_SPELL IS_PRESET_SAVE_SPELL
PRESET_CHANGE_SPELLS PRESET_SAVE_SPELLS MAX_MYSTIC_ENCHANT_PRESETS ILVL_INVALID_SLOTS
PVE_POWER_CAP PVP_POWER_CAP RULESETS StaticPopup_UpdateText MARKUP_AE_ICON MARKUP_TE_ICON MagicButton_OnLoad
SimpleRankMixin AnimatedFontChildMixin GetCreatureIDFromGUID SystemFont16_Shadow_ThickOutline
SimpleRankFrameTemplate SystemFont22_Shadow_ThickOutline SystemFont_Shadow_Huge2 GameFontNormalHuge2
NECROMANCER_SUMMON_SPELLS
""".split()
# CoA's scroll lists have bars of their own kind (buttons with a GetThumbTexture method) that FTA's
# HybridScrollFrame_* functions cannot drive: CoA's files keep CoA's functions, under another name.
OWN_NAMES = [(re.compile(r"\bHybridScrollFrame((?:ScrollButton)?_\w+)"), r"CoAHybridScrollFrame\1")]
# Files the walk misses: they are named only in strings, or by a word Wow.exe also contains ("Item").
EXTRA_ROOTS = [
    "INTERFACE\\FRAMEXML\\OBJECTS\\ITEM.LUA",
    "INTERFACE\\FRAMEXML\\OBJECTS\\SPELL.LUA",
    "INTERFACE\\FRAMEXML\\OBJECTS\\QUEST.LUA",
    "INTERFACE\\FRAMEXML\\OBJECTS\\CREATURE.LUA",
    "INTERFACE\\FRAMEXML\\CURRENCYBAR.XML",
    "INTERFACE\\SHAREDXML\\UTIL\\DRAWUTIL.LUA",
    "INTERFACE\\FRAMEXML\\ICONSELECTORFRAME.XML",
    "INTERFACE\\FRAMEXML\\SPECLISTITEM.XML",
    "INTERFACE\\SHAREDXML\\KEYWORDTOOLTIP.XML",
]
CLASS_TOKENS = """hero barbarian witchdoctor demonhunter witchhunter stormbringer fleshwarden guardian monk sonofarugal
ranger prophet chronomancer pyromancer cultist necromancer suncleric tinker reaper wildwalker starcaller spiritmage warrior
mage rogue druid hunter shaman priest warlock paladin deathknight""".split()
# CoA's client finds "$parentButton" as self.Button; 3.3.5 does not.
XML_EDITS = [
    ('self.Button:SetScript("OnClick", FrameUtil.PassOnClickToParent)',
     'self.Button = self.Button or _G[self:GetName() .. "Button"]; '
     'self.Button:SetScript("OnClick", FrameUtil.PassOnClickToParent)'),
]
# The window's addons, in the order they load (TalentUI's tree base comes first).
ADDONS = ["Descension_TalentUI", "Descension_CoATalents"]
# Names the layer gives without defining them in a way uideps.lua_names sees.
PROVIDED = {"Collections", "UnitClassMask", "UnitClassID", "GetClassInfo"}

# The parameters the 3.3.5 client gives each script handler's body.
HANDLER_ARGS = {
    "OnClick": "self, button, down",
    "PreClick": "self, button, down",
    "PostClick": "self, button, down",
    "OnDoubleClick": "self, button",
    "OnEvent": "self, event, ...",
    "OnUpdate": "self, elapsed",
    "OnEnter": "self, motion",
    "OnLeave": "self, motion",
    "OnMouseDown": "self, button",
    "OnMouseUp": "self, button",
    "OnMouseWheel": "self, delta",
    "OnDragStart": "self, button",
    "OnValueChanged": "self, value",
    "OnAttributeChanged": "self, name, value",
    "OnSizeChanged": "self, width, height",
    "OnVerticalScroll": "self, offset",
    "OnHorizontalScroll": "self, offset",
    "OnScrollRangeChanged": "self, xrange, yrange",
    "OnTextChanged": "self, userInput",
    "OnCursorChanged": "self, x, y, w, h",
    "OnHyperlinkClick": "self, link, text, button",
    "OnHyperlinkEnter": "self, link, text",
    "OnHyperlinkLeave": "self, link, text",
    "OnMinMaxChanged": "self, min, max",
    "OnFinished": "self, requested",
    "OnStop": "self, requested",
    "OnChar": "self, text",
    "OnKeyDown": "self, key",
    "OnKeyUp": "self, key",
}

TEXTURE_REF = re.compile(r"""["']((?:Interface|Fonts)(?:\\\\|\\|/)[^"'<>\r\n]+)["']""", re.I)
STRING_LITERAL = re.compile(r"""["']([!A-Za-z0-9_%.\-]{3,})["']""")
ATLAS_LINE = re.compile(r'^\s*\[\s*"([^"]+)"\s*\]\s*=\s*\{\s*"([^"]+)"')


def norm(path):
    """Backslashes, no "..", original case."""
    parts = []
    for part in path.replace("/", "\\").split("\\"):
        if part == "..":
            if parts:
                parts.pop()
        elif part and part != ".":
            parts.append(part)
    return "\\".join(parts)


def relocate(path):
    """Interface\\X -> Interface\\FrameXML\\CoA\\X"""
    return TARGET + path[len("Interface\\"):]


def last_copy(archives, name, skip=()):
    found = None
    for relative, reader in archives:
        if os.path.basename(relative).lower() in skip:
            continue
        if reader.has(name):
            found = reader.read(name)
    return found


def lua_quote(text):
    out = text.replace("\\", "\\\\").replace('"', '\\"').replace("\r", "\\r").replace("\n", "\\n")
    return '"' + out + '"'


def coa_strings(archives):
    """(tag, enUS text) pairs: CoA's DLL loads its interface strings from
    DBFilesClient\\GlobalStrings.dbc (ID, flags, tag, then the localized texts),
    which the FTA client does not read, so they go into a Lua file instead."""
    body = last_copy(archives, GLOBAL_STRINGS_DBC)
    if not body or body[:4] != b"WDBC":
        return []
    count, fields, size, _ = struct.unpack_from("<4I", body, 4)
    strings = body[20 + count * size:]

    def at(offset):
        end = strings.find(b"\0", offset)
        return strings[offset:end].decode("latin-1") if 0 <= offset < len(strings) and end >= 0 else ""

    pairs = []
    for i in range(count):
        values = struct.unpack_from("<%dI" % fields, body, 20 + i * size)
        tag = at(values[2])
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", tag):
            pairs.append((tag, at(values[3])))
    return pairs


def exact_match_ok(literal):
    """A short plain word ("Class") is more likely a label than an atlas name."""
    return len(literal) >= 8 or re.search(r"[-_0-9!]", literal) is not None


def nine_slice_layouts(text):
    """{layout name: its table text} of SharedXML\\NineSliceLayouts.lua."""
    layouts = {}
    heads = list(re.finditer(r"^\t([A-Za-z_]\w*)\s*=\s*\{", text, re.M))
    for i, m in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        layouts[m.group(1)] = text[m.end():end]
    return layouts


def snapshot_lua(names, attributes=()):
    """Saves FTA's values of names CoA's files are about to redefine; the attribute names of CoA's XML."""
    rows = ",\n".join('    "%s"' % n for n in names)
    return ("local saved = {}\n"
            "CoACompat.FTAGlobals = saved\n"
            "for _, name in ipairs({\n%s\n}) do\n"
            "    if _G[name] ~= nil then saved[name] = _G[name] end\n"
            "end\n" % rows
            + "-- For Frame:GetAllAttributes (CoACompat_Widgets.lua).\n"
            + "CoACompat.AttributeNames = {\n" + "".join('    "%s",\n' % a for a in sorted(attributes)) + "}\n")


RESTORE_LUA = """-- FTA's interface keeps its own globals; CoA's copies stay in CoACompat.CoAGlobals.
local coa = {}
CoACompat.CoAGlobals = coa
local function Contains(list, value)
    for _, v in ipairs(list) do
        if v == value then return true end
    end
    return false
end
for name, fta in pairs(CoACompat.FTAGlobals) do
    local value = _G[name]
    if value ~= fta then
        coa[name] = value
        if type(fta) == "table" and type(value) == "table" then
            -- CoA's colours have methods (GetRGB, WrapText, ...) through their metatable.
            if getmetatable(fta) == nil and type(getmetatable(value)) == "table" then
                setmetatable(fta, getmetatable(value))
            end
            if #fta > 0 then
                for _, v in ipairs(value) do
                    if not Contains(fta, v) then table.insert(fta, v) end
                end
            else
                for k, v in pairs(value) do
                    if fta[k] == nil then fta[k] = v end
                end
            end
        end
        _G[name] = fta
    end
end
-- CoA's list has classes the client does not know (HERO: no name). Addons go through the list and look each
-- name up: WeakAuras stops loading at the first one without.
if CLASS_SORT_ORDER and LOCALIZED_CLASS_NAMES_MALE then
    for i = #CLASS_SORT_ORDER, 1, -1 do
        if not LOCALIZED_CLASS_NAMES_MALE[CLASS_SORT_ORDER[i]] then table.remove(CLASS_SORT_ORDER, i) end
    end
end

-- CoA's PvE and PvP power: FTA's items have none, and they need a client function FTA lacks
-- (GetInventoryItemTrueID). Addons take their presence for CoA's client and call them (DragonUI's tooltip).
UnitPvEPower, UnitPvPPower = nil, nil
"""


STRING_LIBRARY_NAME = "Interface\\SharedXML\\TypeExtensions\\string.lua"


def toc_with_window(text):
    """FTA's FrameXML.toc with CoA's string functions first and the window last. RestrictedExecution.lua gives
    strings a frozen copy of the string library: functions added after it are not found as methods
    (value:startswith(...)) from interface files, only from addons."""
    lines = text.rstrip("\r\n").splitlines()
    first = next((i for i, line in enumerate(lines) if line.strip() and not line.startswith("#")), len(lines))
    lines.insert(first, relocate(STRING_LIBRARY_NAME)[len("Interface\\FrameXML\\"):])
    return "\r\n".join(lines + ["CoATalents.xml"]) + "\r\n"


LIBRARY = {
    "bit": "band bor bxor bnot lshift rshift arshift mod",
    "string": "byte char dump find format gmatch gsub len lower match rep reverse sub upper split join trim gfind",
    "table": "concat foreach foreachi getn insert maxn remove sort wipe setn",
    "math": "abs acos asin atan atan2 ceil cos cosh deg exp floor fmod frexp huge ldexp log log10 max min mod modf pi pow "
            "rad random randomseed sin sinh sqrt tan tanh",
}
LUA_TOKEN = re.compile(r"""--\[(=*)\[.*?\]\1\]|--[^\n]*|\[(=*)\[.*?\]\2\]|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'"""
                       r"""|[A-Za-z_]\w*|\d[\w.]*|\.\.\.|\.\.|[~=<>]=|\S""", re.S)


def lua_statement(text, name):
    """The source of the top-level "function name(...) ... end" or "name = value" of a Lua file, or None."""
    tokens = [(m.group(0), m.start(), m.end()) for m in LUA_TOKEN.finditer(text) if not m.group(0).startswith("--")]
    depth = 0
    start = None
    for i, (tok, at, end) in enumerate(tokens):
        after = tokens[i + 1][0] if i + 1 < len(tokens) else ""
        before = tokens[i - 1][0] if i else ""
        if depth == 0 and start is None:
            if tok == "function" and after == name and before != "local" and tokens[i + 2][0] == "(":
                start = ("function", at)
            elif tok == name and after == "=" and before not in ("local", ".", ":", ","):
                start = ("value", at)
        elif start and start[0] == "value" and depth == 0 and tok not in ("=",) and before != "=":
            new_line = "\n" in text[tokens[i - 1][2]:at]
            if tok == ";" or new_line and re.match(r"[A-Za-z_]", tok) and tok not in ("and", "or") and before not in (
                    "and", "or", "not", "+", "-", "*", "/", "%", "..", ","):
                return text[start[1]:tokens[i - 1][2]]
        if tok in ("function", "if", "do", "repeat", "{", "("):
            depth += 1
        elif tok in ("end", "until", "}", ")"):
            depth -= 1
            if start and start[0] == "function" and depth == 0 and tok == "end":
                return text[start[1]:end]
    return text[start[1]:].rstrip() if start and start[0] == "value" else None


def lua_methods(text, name):
    """The source of every top-level "function name:method" / "function name.method" of a Lua file."""
    out = []
    for m in re.finditer(r"^function\s+%s[:.](\w+)" % re.escape(name), text, re.M):
        body = lua_statement(re.sub(r"^function\s+%s[:.]" % re.escape(name), "function ", text[m.start():], count=1), m.group(1))
        if body:
            out.append(m.group(0) + body[len("function " + m.group(1)):])
    return out


def xml_element(text, name):
    """The source of the element with this name attribute in a UI XML file, or None."""
    m = re.search(r'<(\w+)\s[^>]*?\bname="%s"[^>]*>' % re.escape(name), text)
    if not m:
        return None
    if m.group(0).endswith("/>"):
        return m.group(0)
    level = 0
    for t in re.finditer(r"<(/?)%s\b[^>]*?(/?)>" % m.group(1), text[m.start():]):
        level += -1 if t.group(1) else 0 if t.group(2) else 1
        if level == 0:
            return text[m.start():m.start() + t.end()]
    return None


def extract(coa, names, fta_defined):
    """(Lua source, XML source, names not found): the EXTRACT names FTA lacks, from CoA's own files."""
    lua, xml, lost = [], [], []
    for name in names:
        if name in fta_defined:
            continue
        found = None
        for upper in sorted(coa):
            text = None
            if upper.endswith((".LUA", ".XML")):
                text = uideps.read(coa[upper])
                if name not in text:
                    continue
            if upper.endswith(".LUA"):
                found = lua_statement(text, name)
                if found:
                    found = "\n".join([found] + lua_methods(text, name))
                bucket, mark = lua, "-- %s"
            elif upper.endswith(".XML"):
                found = xml_element(text, name)
                bucket, mark = xml, "<!-- %s -->"
            if found:
                bucket.append(mark % coa[upper][0] + "\n" + found)
                break
        if not found:
            lost.append(name)
    return "\n".join(lua) + "\n", "\n".join(xml) + "\n", lost


def layer_names(layer):
    """Globals the layer defines, directly or through its Define/Namespace/S helpers."""
    names = set()
    for name, body in layer:
        text = body.decode("latin-1")
        if name.lower().endswith(".xml"):
            names |= uideps.xml_names(text)[0]
            continue
        names |= uideps.lua_names(text)[0]
        names.update(re.findall(r'\b(?:Define|Namespace|S)\("([A-Za-z_][\w.]*)"', text))
        names.update(re.findall(r'"(C_[A-Za-z]\w*)"', text))  # namespaces made in a loop
    return names


def compat_files():
    """The layer's files, in the order of CoACompat.files."""
    if COMPAT_DIR is None:
        raise SystemExit("CoACompat layer not found: put it in client/CoACompat "
                         "or in CoACompat/ next to uipatch.py")
    order = []
    with open(os.path.join(COMPAT_DIR, "CoACompat.files"), encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith("#"):
                order.append(line)
    return [(name, open(os.path.join(COMPAT_DIR, name), "rb").read()) for name in order]


def spell_remap():
    if REMAP is None:
        raise SystemExit("spell-id-remap.tsv not found: it is in docs/ of the repository; "
                         "a flat copy of the tools needs it next to uipatch.py")
    with open(REMAP, encoding="utf-8") as fh:
        rows = (line.split("\t") for line in fh if line[:1].isdigit())
        return {int(r[0]): int(r[1]) for r in rows}


SPELL_NUMBER = re.compile(r"(?<![\w.])\d{6}(?![\w.])")


def map_spells(text, remap):
    """CoA's six-digit numbers (spell ids; talent entries have fewer digits) as the merge numbered them."""
    return SPELL_NUMBER.sub(lambda m: str(remap.get(int(m.group(0)), int(m.group(0)))), text)


def edit_resource(text, remap):
    text = map_spells(text, remap)
    for old, new in RESOURCE_EDITS:
        text = old.sub(new, text)
    return text


# Spell.dbc columns: StackAmount, DieSides, BasePoints, ApplyAuraName, MiscValue, SpellClassMask, family.
STACKS, DIE, BASE, AURA, MISC, MASK, FAMILY, FAMILY_FLAGS = 49, 74, 80, 95, 110, 122, 208, 209
FLAT_MODIFIER, MAX_STACKS_OP = 107, 31  # SPELLMOD_MAX_AURA_STACKS, see the core's SpellDefines.h


def spell_stacks(body, wanted):
    """({aura: [stacks, spell, extra stacks, ...]}, wanted ids the table lacks) from Spell.dbc."""
    count, _, size, _ = struct.unpack_from("<4I", body, 4)
    row_of = {}
    modifiers = []
    for i in range(count):
        at = 20 + i * size
        spell = struct.unpack_from("<I", body, at)[0]
        if spell in wanted:
            row_of[spell] = at
        auras = struct.unpack_from("<3I", body, at + AURA * 4)
        if FLAT_MODIFIER in auras:
            for e in range(3):
                if auras[e] == FLAT_MODIFIER and struct.unpack_from("<i", body, at + (MISC + e) * 4)[0] == MAX_STACKS_OP:
                    value = (struct.unpack_from("<i", body, at + (BASE + e) * 4)[0]
                             + struct.unpack_from("<i", body, at + (DIE + e) * 4)[0])
                    if value:
                        modifiers.append((spell, struct.unpack_from("<I", body, at + FAMILY * 4)[0],
                                          struct.unpack_from("<3I", body, at + (MASK + 3 * e) * 4), value))
    stacks = {}
    for spell, at in sorted(row_of.items()):
        amount = struct.unpack_from("<I", body, at + STACKS * 4)[0]
        if not amount:
            continue
        family = struct.unpack_from("<I", body, at + FAMILY * 4)[0]
        flags = struct.unpack_from("<3I", body, at + FAMILY_FLAGS * 4)
        stacks[spell] = [amount]
        for modifier, its_family, mask, value in modifiers:
            if family and its_family == family and any(a & b for a, b in zip(mask, flags)):
                stacks[spell] += [modifier, value]
    return stacks, sorted(set(wanted) - set(row_of))


def stacks_lua(stacks):
    return ("CoACompat.SpellStacks = {\n"
            + "".join("    [%d] = { %s },\n" % (s, ", ".join(map(str, row))) for s, row in sorted(stacks.items())) + "}\n")


def with_bindings(text):
    """FTA's Bindings.xml with keys for the six buttons of the Necromancer's minion bar."""
    rows = []
    for i in range(1, 7):
        rows.append('  <Binding name="COA_MULTICAST%d" runOnUp="true"%s>\n'
                    '    if ( keystate == "down" ) then\n'
                    "      CoAMultiCastActionBarFrame:ActionButtonDown(%d);\n"
                    "    else\n"
                    "      CoAMultiCastActionBarFrame:ActionButtonUp(%d);\n"
                    "    end\n"
                    "  </Binding>\n" % (i, ' header="COA_MULTICAST"' if i == 1 else "", i, i))
    at = text.rindex("</Bindings>")
    return text[:at] + "".join(rows) + text[at:]


def talent_data_files(folder):
    with open(os.path.join(folder, "CoATalentData.files"), encoding="utf-8") as fh:
        names = [line.strip() for line in fh if line.strip() and not line.startswith("#")]
    return [(name, open(os.path.join(folder, name), "rb").read()) for name in names]


def load_order(coa, need):
    """CoA's files in the order CoA's client loads them: FrameXML.toc with XML includes, then the addons."""
    order = []
    seen = set()

    def visit(path):
        upper = path.upper()
        if upper in seen or upper not in coa:
            return
        seen.add(upper)
        order.append(upper)
        if upper.endswith(".XML"):
            folder = path.rsplit("\\", 1)[0]
            for rel in uideps.XML_INCLUDE.findall(uideps.read(coa[upper])):
                visit(norm(folder + "\\" + rel))

    toc = uideps.read(coa[FRAMEXML_TOC.upper()]) if FRAMEXML_TOC.upper() in coa else ""
    for line in toc.splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            visit(norm("Interface\\FrameXML\\" + line))
    for addon in ADDONS:
        toc_name = "Interface\\AddOns\\%s\\%s.toc" % (addon, addon)
        if toc_name.upper() in coa:
            for line in uideps.read(coa[toc_name.upper()]).splitlines():
                line = line.strip()
                if line and not line.startswith("#"):
                    visit(norm("Interface\\AddOns\\%s\\%s" % (addon, line)))
    rest = sorted(u for u in need if u not in seen)
    for addon in ADDONS:  # files of the addons no TOC reached, still in addon order
        prefix = ("INTERFACE\\ADDONS\\%s\\" % addon).upper()
        for upper in [u for u in rest if u.startswith(prefix)]:
            visit(coa[upper][0])
    for upper in sorted(u for u in need if u not in seen):
        visit(coa[upper][0])
    return [u for u in order if u in need]


def handler_body(match):
    handler, attrs, func = match.group(1), match.group(2) + match.group(4), match.group(3)
    args = HANDLER_ARGS.get(handler, "self")
    return "<%s%s>%s(%s)</%s>" % (handler, attrs.rstrip(), func, args, handler)


FUNCTION_HANDLER = re.compile(r'<(On\w+|PreClick|PostClick)(\s[^>]*?)?\s*function="([^"]+)"([^>]*?)\s*/>')


def edit_xml(text, path, need_upper):
    """CoA's XML for the 3.3.5 parser; includes point at the relocated files."""
    text = FUNCTION_HANDLER.sub(lambda m: handler_body(_Groups(m)), text)
    text = re.sub(r'\s(?:secureMixin|mixin)="[^"]*"', "", text)
    for old, new in XML_EDITS:
        text = text.replace(old, new)
    folder = path.rsplit("\\", 1)[0]

    def include(match):
        rel = match.group(2)
        target = norm(rel if rel.lower().startswith("interface\\") else folder + "\\" + rel)
        if target.upper() not in need_upper:
            return ""
        if rel.lower().startswith("interface\\"):
            return '<%s file="%s"/>' % (match.group(1), relocate(target))
        return match.group(0)

    return re.sub(r'<(Script|Include)\s+file="([^"]+)"\s*/>', include, text, flags=re.I)


class _Groups:
    """A match whose missing optional groups read as ''."""

    def __init__(self, match):
        self.match = match

    def group(self, index):
        return self.match.group(index) or ""


def main():
    if len(sys.argv) < 5:
        print(__doc__)
        return 2
    coa_dir, fta_dir, data_dir, out = sys.argv[1:5]
    report = sys.argv[5] if len(sys.argv) > 5 else os.path.dirname(os.path.abspath(out))
    os.makedirs(report, exist_ok=True)

    print("reading both clients' interfaces")
    coa, fta = uideps.load_interfaces(coa_dir, fta_dir)
    fta_defined = uideps.defined_names(fta)
    known = fta_defined | uideps.exe_api(fta_dir) | PROVIDED
    layer = compat_files()
    data = talent_data_files(data_dir)
    for _, body in data:
        known |= uideps.lua_names(body.decode("latin-1"))[0]
    known |= layer_names(layer)
    known |= {"C_CharacterAdvancement", "C_ClassInfo"}

    info, definer = uideps.file_info(coa)
    need, missing, external = uideps.walk(info, definer, known, uideps.DEFAULT_ROOTS + EXTRA_ROOTS + [RESOURCES],
                                         FOLLOW + EXTRA_ROOTS + [RESOURCES], EXCLUDE)
    need_upper = set(need)
    order = load_order(coa, need)
    included_by = set()
    for upper in order:
        if upper.endswith(".XML"):
            folder = coa[upper][0].rsplit("\\", 1)[0]
            for rel in uideps.XML_INCLUDE.findall(uideps.read(coa[upper])):
                target = norm(rel if rel.lower().startswith("interface\\") else folder + "\\" + rel).upper()
                if target in need_upper and target != upper:
                    included_by.add(target)

    files = []  # (archive name, bytes, why)
    loader = ['<Ui xmlns="http://www.blizzard.com/wow/ui/">']
    for name, body in data:
        files.append((TARGET + "Data\\" + name, body, "talent data"))
        loader.append('  <Script file="CoA\\Data\\%s"/>' % name)

    # CoA's own strings the window uses, before the layer's stand-ins.
    strings_used = set()
    for upper in order:
        strings_used |= uideps.lua_names(uideps.read(coa[upper]))[1] if upper.endswith(".LUA") else set(
            re.findall(r"\b[A-Z][A-Z0-9_]{2,}\b", uideps.read(coa[upper])))
    for _, body in layer:
        strings_used |= set(re.findall(r'S\("([A-Z0-9_]+)"', body.decode("latin-1")))
    coa_archives = open_archives(os.path.join(coa_dir, "Data"))
    lines = []
    copied = set()
    for tag, text in coa_strings(coa_archives):
        if tag in strings_used and tag not in fta_defined and tag not in copied:
            copied.add(tag)
            lines.append("%s = %s" % (tag, lua_quote(text)))
    files.append((TARGET + "Compat\\CoAStrings.lua", ("\n".join(lines) + "\n").encode("latin-1"),
                  "%d of CoA's strings" % len(lines)))
    loader.append('  <Script file="CoA\\Compat\\CoAStrings.lua"/>')
    for name, body in layer:
        files.append((TARGET + "Compat\\" + name, body, "compatibility layer"))
        loader.append('  <%s file="CoA\\Compat\\%s"/>' % ("Include" if name.lower().endswith(".xml") else "Script", name))

    # Art: names in the window's files, and the atlases they use.
    where = {}
    for relative, reader in coa_archives:
        for name in reader.names():
            where[name.upper()] = (reader, name)
    fta_names = set()
    for relative, reader in open_archives(os.path.join(fta_dir, "Data")):
        if os.path.basename(relative).lower() in uideps.OUR_PATCHES:
            continue
        fta_names.update(n.upper() for n in reader.names())

    literals = {}      # literal -> first file using it
    texture_refs = {}  # texture -> why it is needed
    layouts = {}       # nine-slice layout -> its text
    for upper in order:
        if upper == ATLAS_INFO:
            continue
        text = uideps.read(coa[upper])
        source = coa[upper][0]
        if upper == NINE_SLICE_LAYOUTS:
            layouts = nine_slice_layouts(text)
            continue
        for lit in STRING_LITERAL.findall(text):
            literals.setdefault(lit, source)
        for ref in TEXTURE_REF.findall(text):
            texture_refs.setdefault(norm(ref.replace("\\\\", "\\")), source)
    # Of the shared nine-slice layouts, only those the other files name bring in their atlases.
    for name, text in sorted(layouts.items()):
        if name in literals:
            for lit in STRING_LITERAL.findall(text):
                literals.setdefault(lit, "NineSliceLayouts.%s" % name)
    # "%s"/"%d" patterns, with enough fixed text that they cannot match any atlas.
    patterns = [(re.compile("^" + re.sub(r"%[sd]", ".+", re.escape(lit)) + "$", re.I), lit)
                for lit in literals if ("%s" in lit or "%d" in lit)
                and len(re.sub(r"%[sd]|[-_.]", "", lit)) >= PATTERN_MIN_FIXED]
    prefixes = [(lit.lower(), lit) for lit in literals if len(lit) >= 8 and lit[-1] in "-_"]
    lowered = {lit.lower(): lit for lit in literals}
    for lit in list(literals):  # "class-" .. class:lower()
        if len(lit) >= 5 and lit[-1] in "-_":
            for token in CLASS_TOKENS:
                lowered.setdefault((lit + token).lower(), lit)

    # "name-Left", "_name-Center-Pressed", ... of a three-slice button that names only "name".
    piece = re.compile(r"^[_!]?(.{8,}?)-(?:left|right|center|middle|top|bottom)(?:-(?:disabled|pressed|down|highlight|hover))?$")

    def atlas_used(key):
        low = key.lower()
        m = piece.match(low)
        if m and m.group(1) in lowered and "-" in m.group(1):
            return lowered[m.group(1)]
        if low in lowered and exact_match_ok(lowered[low]):
            return lowered[low]
        for prefix, lit in prefixes:
            if low.startswith(prefix):
                return lit
        for pattern, lit in patterns:
            if pattern.match(key):
                return lit
        return None

    atlas_rows = []
    if ATLAS_INFO in need_upper:
        kept = []
        for line in uideps.read(coa[ATLAS_INFO]).splitlines():
            m = ATLAS_LINE.match(line)
            if m:
                lit = atlas_used(m.group(1))
                if lit is None:  # Its row stays (a missing one stops the file that asks); its art does not come.
                    kept.append(line)
                    continue
                why = "atlas %s via '%s' in %s" % (m.group(1), lit, literals[lit])
                atlas_rows.append((m.group(1), m.group(2), lit, literals[lit]))
                texture_refs.setdefault(norm(m.group(2).replace("\\\\", "\\")), why)
            kept.append(line)
        atlas_text = "\n".join(kept) + "\n"
    else:
        atlas_text = None

    remap = spell_remap()
    extra_lua, extra_xml, lost = extract(coa, EXTRACT, fta_defined)
    extra_lua = map_spells(extra_lua, remap)
    for ref in TEXTURE_REF.findall(extra_lua + extra_xml) + re.findall(r"\|T(Interface[^:|\"]+):", extra_lua):
        texture_refs.setdefault(norm(ref.replace("\\\\", "\\")), "Extracted")
    art = []
    art_names = set()
    for ref in sorted(texture_refs):
        upper = ref.upper()
        candidates = [upper] if re.search(r"\.(BLP|TGA|TTF|M2)$", upper) else [upper + ".BLP", upper + ".TGA"]
        if any(c in fta_names for c in candidates):
            continue
        for c in candidates:
            if c in where:
                reader, name = where[c]
                # "X" and "X.blp" both point here: add the file once.
                if name.upper() not in art_names:
                    art_names.add(name.upper())
                    art.append((name, reader.read(name), "art: " + texture_refs[ref]))
                break

    # CoA's files redefine some of FTA's globals (UIFrameFade, CLASS_SORT_ORDER, ...).
    # Keep FTA's after they load; tables keep CoA's extra entries.
    fta_lua = set()
    for upper_name, entry in fta.items():
        if upper_name.endswith(".LUA"):
            fta_lua |= uideps.lua_names(uideps.read(entry))[0]
    coa_lua = set()
    for upper in order:
        if upper.endswith(".LUA"):
            coa_lua |= uideps.lua_names(uideps.read(coa[upper]))[0]
    shared = sorted((coa_lua & fta_lua) - layer_names(layer))
    attributes = {name for upper in order if upper.endswith(".XML")
                  for name in re.findall(r'<Attribute\s+name="([^"]+)"', uideps.read(coa[upper]))}
    files.append((TARGET + "Compat\\Snapshot.lua", snapshot_lua(shared, attributes).encode("latin-1"),
                  "keeps %d of FTA's globals" % len(shared)))
    files.append((TARGET + "Compat\\Restore.lua", RESTORE_LUA.encode("latin-1"), "restores them"))
    loader.append('  <Script file="CoA\\Compat\\Snapshot.lua"/>')
    extra_xml = edit_xml('<Ui xmlns="http://www.blizzard.com/wow/ui/">\n' + extra_xml + "</Ui>\n",
                         "Interface\\FrameXML\\Extracted.xml", need_upper)
    # Values made with CoA's own tables wait until SharedXML has loaded.
    parts = re.split(r"^(?=-- Interface\\)", extra_lua, flags=re.M)
    late = [p for p in parts if re.search(r"\bEnum\.", p) and not re.match(r"--[^\n]*\nfunction ", p)]
    extra_lua = "".join(p for p in parts if p not in late)
    files.append((TARGET + "Compat\\Extracted.lua", extra_lua.encode("latin-1"), "single names from CoA's stock files"))
    files.append((TARGET + "Compat\\ExtractedLate.lua", "".join(late).encode("latin-1"), "the ones that need CoA's Enum"))
    last_shared = max([i for i, u in enumerate(order) if u.startswith("INTERFACE\\SHAREDXML\\") and u not in included_by],
                      default=-1)
    files.append((TARGET + "Compat\\Extracted.xml", extra_xml.encode("latin-1"), "single names from CoA's stock files"))
    loader.append('  <Script file="CoA\\Compat\\Extracted.lua"/>')
    loader.append('  <Include file="CoA\\Compat\\Extracted.xml"/>')
    if lost:
        print("not found in CoA's client: " + ", ".join(lost))

    resource_spells = set()
    for index, upper in enumerate(order):
        path = coa[upper][0]
        body = coa[upper][1].read(path) or b""
        if body.startswith(b"\xef\xbb\xbf"):  # Lua 5.1 does not take a byte order mark
            body = body[3:]
        if upper == ATLAS_INFO and atlas_text is not None:
            body = atlas_text.encode("latin-1")
        if upper != ATLAS_INFO:
            text = body.decode("latin-1")
            for old, new in OWN_NAMES:
                text = old.sub(new, text)
            if upper.startswith(RESOURCES):
                text = edit_resource(text, remap)
                resource_spells.update(int(n) for n in SPELL_NUMBER.findall(text))
            body = text.encode("latin-1")
        if upper.endswith(".XML"):
            body = edit_xml(body.decode("latin-1"), path, need_upper).encode("latin-1")
        files.append((relocate(path), body, need[upper]))
        if upper not in included_by:
            rel = relocate(path)[len("Interface\\FrameXML\\"):]
            loader.append('  <%s file="%s"/>' % ("Include" if upper.endswith(".XML") else "Script", rel))
        if index == last_shared:
            loader.append('  <Script file="CoA\\Compat\\ExtractedLate.lua"/>')
    client_archives = open_archives(os.path.join(fta_dir, "Data"))
    stacks, unknown_spells = spell_stacks(last_copy(client_archives, SPELL_DBC), resource_spells)
    files.append((TARGET + "Compat\\SpellStacks.lua", stacks_lua(stacks).encode("latin-1"),
                  "highest stacks of %d resource auras" % len(stacks)))
    loader.append('  <Script file="CoA\\Compat\\SpellStacks.lua"/>')
    if unknown_spells:
        print("resource spells not in FTA's Spell.dbc: " + ", ".join(map(str, unknown_spells)))
    loader.append('  <Script file="CoA\\Compat\\Restore.lua"/>')
    loader.append("</Ui>")
    files.append((LOADER, ("\r\n".join(loader) + "\r\n").encode("latin-1"), "loads the window"))

    fta_archives = [a for a in open_archives(os.path.join(fta_dir, "Data"))
                    if os.path.basename(a[0]).lower() not in uideps.OUR_PATCHES]
    toc = last_copy(fta_archives, FRAMEXML_TOC)
    if toc is None:
        print("FTA's client has no FrameXML.toc")
        return 1
    toc_text = toc_with_window(toc.decode("latin-1"))
    files.append((FRAMEXML_TOC, toc_text.encode("latin-1"), "FTA's FrameXML.toc + CoATalents.xml"))
    bindings = last_copy(fta_archives, BINDINGS)
    if bindings:
        files.append((BINDINGS, with_bindings(bindings.decode("latin-1")).encode("latin-1"),
                      "FTA's Bindings.xml + the minion bar's keys"))
    files.extend(art)

    writer = MpqWriter(out)
    total = 0
    with open(os.path.join(report, "included.tsv"), "w", encoding="utf-8") as fh:
        fh.write("file\tbytes\twhy\n")
        for name, body, why in files:
            writer.add(name, body)
            total += len(body)
            fh.write("%s\t%d\t%s\n" % (name, len(body), why))
    writer.close()
    provided = layer_names(layer) | copied | set(EXTRACT) - set(lost)
    for upper in order:  # function FrameUtil.PassOnEnterToParent(...)
        provided.update(re.findall(r"\bfunction\s+([A-Za-z_]\w*\.[A-Za-z_]\w*)\s*\(", uideps.read(coa[upper])))
    missing = {k: v for k, v in missing.items() if k not in provided and k.split(".")[0] not in provided}
    # Library functions CoA's client adds (bit.contains) that neither CoA's files nor the layer define.
    stock = set("%s.%s" % (lib, f) for lib, names in LIBRARY.items() for f in names.split())
    texts = [(coa[u][0], uideps.strip_lua(uideps.read(coa[u]))) for u in order if u.endswith(".LUA")]
    ours = "\n".join(body.decode("latin-1") for _, body in layer)
    made = set(re.findall(r"function\s+((?:bit|string|table|math)\.\w+)", "\n".join(t for _, t in texts) + ours))
    made |= set(re.findall(r"^\s*((?:bit|string|table|math)\.\w+)\s*=[^=]", "\n".join(t for _, t in texts) + ours, re.M))
    for source, text in texts:
        for name in set(re.findall(r"(?<![\w.:])((?:bit|string|table|math)\.[A-Za-z_]\w*)", text)) - stock - made:
            missing.setdefault(name, set()).add(source)
    with open(os.path.join(report, "missing.tsv"), "w", encoding="utf-8") as fh:
        fh.write("name\tused in\n")
        for name in sorted(missing):
            fh.write("%s\t%s\n" % (name, ", ".join(sorted(missing[name]))))
    with open(os.path.join(report, "external.tsv"), "w", encoding="utf-8") as fh:
        fh.write("name\tCoA file left out\tused in\n")
        for (name, src), users in sorted(external.items()):
            if name not in provided:
                fh.write("%s\t%s\t%s\n" % (name, coa[src][0], ", ".join(sorted(users))))
    with open(os.path.join(report, "atlases.tsv"), "w", encoding="utf-8") as fh:
        fh.write("atlas\ttexture\tliteral\tused in\n")
        for row in atlas_rows:
            fh.write("\t".join(row) + "\n")
    art_bytes = sum(len(b) for _, b, _ in art)
    print("patch: %d files, %d bytes (%d interface files, %d art files of %d bytes, %d atlases, %d strings); "
          "names nothing defines: %d" % (len(files), total, len(order), len(art), art_bytes, len(atlas_rows),
                                         len(lines), len(missing)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
