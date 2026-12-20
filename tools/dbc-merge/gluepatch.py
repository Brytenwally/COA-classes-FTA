"""Build the client patch that lets FTA's character creation screen show the CoA classes.

Usage: python gluepatch.py FTA_CLIENT_DATA COA_CLIENT_DATA OUT.mpq [--keep-stock-classes]

FTA's CharacterCreate.lua stops with "Too many classes! Update MAX_CLASSES_PER_RACE" once the client
lists more than 10 classes, and it has buttons and icons for 10 classes only. This tool takes FTA's
own CharacterCreate.lua from the FTA client (the copy the client loads last) and edits it:
- MAX_CLASSES_PER_RACE becomes 32;
- class buttons 11 to 32 are made from FTA's own button template, in two rows of 11 above FTA's row;
- the CoA classes take their icon from CoA's round class icon sheet, at the place CoA's atlas gives;
- a class with no description text gets an empty one instead of a Lua error;
- the stock classes (Warrior to Druid) are hidden and the CoA rows move down into their place, unless
  --keep-stock-classes is given (run dbcmerge.py with the same choice: it decides which race and class
  pairs CharBaseInfo.dbc allows, and the module option CoAClasses.DisableStockClasses decides on the server).
Our own patches (patch-J, K, L, N) are skipped when reading the FTA client, so the tool can run again after
patch-L is installed.
Every edit must match exactly once, or nothing is written. The edited file and CoA's icon sheet are
written to OUT.mpq, which the client must load after the archive the file came from.
No client file is stored in this repository: the tool reads both clients at build time.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from artpatch import open_archives  # noqa: E402
from mpqlib import MpqReader, MpqWriter  # noqa: E402

CHARCREATE = "Interface\\GlueXML\\CharacterCreate.lua"
ATLAS = "Interface\\SharedXML\\AtlasInfo.lua"
OUR_PATCHES = {"patch-j.mpq", "patch-k.mpq", "patch-l.mpq", "patch-n.mpq"}
FTA_CLASSES = {"WARRIOR", "PALADIN", "HUNTER", "ROGUE", "PRIEST", "DEATHKNIGHT", "SHAMAN", "MAGE",
               "WARLOCK", "DRUID", "HERO"}


def last_copy(archives, name):
    """(archive, data) of the copy the client loads last, or (None, None)."""
    found = (None, None)
    for relative, reader in archives:
        if reader.has(name):
            found = (relative, reader.read(name))
    return found


def coa_icons(atlas_lua):
    """CoA class file name -> (texture, (left, right, top, bottom)) from CoA's atlas."""
    pattern = re.compile(r'\["class-round-(\w+)"\]\s*=\s*\{\s*"([^"]+)"\s*,\s*\d+\s*,\s*\d+\s*,'
                         r'\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)')
    out = {}
    for m in pattern.finditer(atlas_lua):
        token = m.group(1).upper()
        if token in FTA_CLASSES:
            continue
        out[token] = (m.group(2).replace("\\\\", "\\"), tuple(float(m.group(i)) for i in range(3, 7)))
    return out


def lua_block(icons, texture, hide_stock):
    rows = "\n".join('\t["%s"] = {%s},' % (token, ", ".join(repr(v) for v in coords))
                     for token, (_, coords) in sorted(icons.items()))
    return '''-- CoA classes: added by mod-coa-classes tools/dbc-merge/gluepatch.py
COA_CLASS_ICON_TEXTURE = "%s"
COA_CLASS_ICON_TCOORDS = {
%s
}
-- The stock classes are hidden; the CoA rows then start where FTA's row was.
COA_HIDE_STOCK_CLASSES = %s
COA_STOCK_CLASSES = { WARRIOR = 1, PALADIN = 1, HUNTER = 1, ROGUE = 1, PRIEST = 1, DEATHKNIGHT = 1, SHAMAN = 1,
\tMAGE = 1, WARLOCK = 1, DRUID = 1 }

function CoAClasses_HideStockClasses(...)
\tif not COA_HIDE_STOCK_CLASSES then
\t\treturn
\tend
\tfor i = 1, select("#", ...), 3 do
\t\tif COA_STOCK_CLASSES[strupper((select(i + 1, ...)))] then
\t\t\t_G["CharCreateClassButton"..((i + 2) / 3)]:Hide()
\t\tend
\tend
end

-- Class buttons 11 and up, made from FTA's template: two rows of 11 above FTA's row of 10 (on it when the
-- stock classes are hidden).
function CoAClasses_EnsureClassButtons()
\tlocal first = _G["CharCreateClassButton1"]
\tif not first then
\t\treturn
\tend
\tif not CoAClasses_FtaIconTexture then
\t\tCoAClasses_FtaIconTexture = _G["CharCreateClassButton1NormalTexture"]:GetTexture()
\tend
\tlocal parent = first:GetParent()
\tfor i = 11, MAX_CLASSES_PER_RACE do
\t\tif not _G["CharCreateClassButton"..i] then
\t\t\tlocal button = CreateFrame("CheckButton", "CharCreateClassButton"..i, parent, "CharCreateClassButtonTemplate")
\t\t\tbutton:SetID(i)
\t\t\tbutton:ClearAllPoints()
\t\t\tlocal column = (i - 11) %% 11
\t\t\tlocal row = math.floor((i - 11) / 11)
\t\t\tif column == 0 then
\t\t\t\tbutton:SetPoint("TOPLEFT", first, "TOPLEFT", -37, 88 * (row + (COA_HIDE_STOCK_CLASSES and 0 or 1)))
\t\t\telse
\t\t\t\tbutton:SetPoint("TOPLEFT", _G["CharCreateClassButton"..(i - 1)], "TOPRIGHT", 22, 0)
\t\t\tend
\t\t\tbutton:Hide()
\t\tend
\tend
end

-- FTA's icon sheet for FTA's classes, CoA's sheet for the CoA classes.
function CoAClasses_SetClassIcon(index, token)
\tlocal texture = CoAClasses_FtaIconTexture
\tif not CLASS_ICON_TCOORDS[token] and COA_CLASS_ICON_TCOORDS[token] then
\t\ttexture = COA_CLASS_ICON_TEXTURE
\tend
\tif texture then
\t\t_G["CharCreateClassButton"..index.."NormalTexture"]:SetTexture(texture)
\t\t_G["CharCreateClassButton"..index.."PushedTexture"]:SetTexture(texture)
\tend
end

''' % (texture.replace("\\", "\\\\"), rows, "true" if hide_stock else "false")


def edit(text, old, new):
    count = text.count(old)
    if count != 1:
        sys.exit("CharacterCreate.lua: expected 1 match, found %d: %r" % (count, old))
    return text.replace(old, new)


def main():
    args = [a for a in sys.argv[1:] if a != "--keep-stock-classes"]
    if len(args) != 3:
        sys.exit(__doc__)
    hide_stock = "--keep-stock-classes" not in sys.argv[1:]
    fta_data, coa_data, out = args
    fta = [(rel, reader) for rel, reader in open_archives(fta_data)
           if os.path.basename(rel).lower() not in OUR_PATCHES]
    coa = open_archives(coa_data)

    source, data = last_copy(fta, CHARCREATE)
    if data is None:
        sys.exit("the FTA client has no " + CHARCREATE)
    print("CharacterCreate.lua from", source, "(stock classes %s)" % ("hidden" if hide_stock else "kept"))
    atlas_from, atlas = last_copy(coa, ATLAS)
    if atlas is None:
        sys.exit("the CoA client has no " + ATLAS)
    icons = coa_icons(atlas.decode("utf-8", "replace"))
    textures = {texture for texture, _ in icons.values()}
    if len(textures) != 1:
        sys.exit("expected one icon sheet for the CoA classes, found %s" % sorted(textures))
    texture = textures.pop()
    print("%d CoA class icons from %s, sheet %s" % (len(icons), atlas_from, texture))
    sheet_name = texture + ".blp"
    sheet_from, sheet = last_copy(coa, sheet_name)
    if sheet is None:
        sys.exit("the CoA client has no " + sheet_name)
    print("icon sheet from", sheet_from)
    if last_copy(fta, sheet_name)[1] is not None:
        sys.exit("the FTA client already has " + sheet_name + "; it would be replaced")

    text = data.decode("latin-1")
    text = edit(text, "MAX_CLASSES_PER_RACE = 10;", "MAX_CLASSES_PER_RACE = 32;")
    text = edit(text, "CLASS_ICON_TCOORDS = {", lua_block(icons, texture, hide_stock) + "CLASS_ICON_TCOORDS = {")
    text = edit(text, "function CharacterCreate_OnShow()\n",
                "function CharacterCreate_OnShow()\n\tCoAClasses_EnsureClassButtons()\n")
    text = edit(text, 'CharacterCreate.numClasses = select("#", ...)/3;',
                'CoAClasses_EnsureClassButtons()\n\tCharacterCreate.numClasses = select("#", ...)/3;')
    text = edit(text, "coords = CLASS_ICON_TCOORDS[strupper((select(i+1, ...)))];",
                "coords = CLASS_ICON_TCOORDS[strupper((select(i+1, ...)))];\n"
                "\t\tCoAClasses_SetClassIcon(index, strupper((select(i+1, ...))));\n"
                "\t\tif not coords then coords = COA_CLASS_ICON_TCOORDS[strupper((select(i+1, ...)))] "
                "or {0, 1, 0, 1}; end")
    text = edit(text, "\tfor i=CharacterCreate.numClasses + 1, MAX_CLASSES_PER_RACE, 1 do\n",
                "\tCoAClasses_HideStockClasses(...)\n\tfor i=CharacterCreate.numClasses + 1, MAX_CLASSES_PER_RACE, 1 do\n")
    text = edit(text, 'GetFlavorText("CLASS_"..strupper(unlocalizedname), "MALE")',
                '(GetFlavorText("CLASS_"..strupper(unlocalizedname), "MALE") or "")')
    text = edit(text, 'GetFlavorText("CLASS_"..strupper(classFileName), GetSelectedSex())',
                '(GetFlavorText("CLASS_"..strupper(classFileName), GetSelectedSex()) or "")')
    lua = text.encode("latin-1")

    files = {CHARCREATE: lua, sheet_name: sheet}
    writer = MpqWriter(out)
    for name, body in files.items():
        writer.add(name, body)
    writer.close()
    check = MpqReader(out)
    for name, body in files.items():
        if check.read(name) != body:
            sys.exit("read-back mismatch: " + name)
    print("wrote %s: %d files, %d bytes; read back and checked" % (out, len(files), os.path.getsize(out)))


if __name__ == "__main__":
    main()
