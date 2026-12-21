"""Write CoA's talent trees as Lua tables for the FTA client's talent window.

    python talentdata.py <merged dbc folder> <output folder>

Reads the merged server DBCs (the same files the worldserver loads, spell IDs already remapped):
CharacterAdvancement, CharacterAdvancementClassTypes, CharacterAdvancementTabTypes,
CharacterAdvancementEssence, ChrSpecs and ChrClasses. Writes, for the CoA classes 12 to 32:

    CoATalentData.lua            COA_TALENT_DATA.Specs, .Essence, .ClassTypes, .TabTypes, .Classes
    CoATalentData_<Class>.lua    COA_TALENT_DATA.Entries[<entry id>] = { ... }, one file per class
    CoATalentData.files          the file names, in load order

An entry has the keys CoA's C_CharacterAdvancement.GetAllEntries() gives (ID, Class, Tab, Type, Name,
Icon, Spells, AECost, TECost, RequiredLevel, RequiredIDs, RequiredAEInvestment, RequiredTEInvestment,
Flags, Group, PositionX/Y, SizeX/Y, ConnectedNodes, NodeType, Color, Anchor, ...), so CoA's own
FrameXML\\Data\\CharacterAdvancement.lua can read them. A spec has the keys of CoA's
C_ClassInfo.GetSpecInfo(). The game files are read on the user's PC; nothing from them is committed.

CharacterAdvancement.dbc is packed: 179 fields in 692 bytes, some of them single bytes, so the fields
after byte 396 are not 4-byte aligned. The offsets below were found by matching CoA's
Data/Content/CharacterAdvancementData.json (an older copy of the same table) against the DBC.
"""
import os
import struct
import sys

# CharacterAdvancement.dbc: byte offsets.
CA = {
    "ID": 0, "Type": 4, "RequiredIDs": (8, 3), "Spells": (20, 5), "AECost": 56, "TECost": 60,
    "Quality": 64, "QualityCost": 68, "Level": 104, "LevelSpec": 112, "Group": 116, "Column": 120, "Row": 124,
    "ClassType": 128, "TabType": 132, "RequiredAEInvestment": 152, "RequiredTEInvestment": 156,
    "Name": 188, "Icon": 256, "Description": 260,
    "PositionX": 398, "PositionY": 402, "SizeX": 406, "SizeY": 410, "ConnectedNodes": (415, 6),
    "Flags": 479, "ParentNode": 596, "Distance": 600, "Anchor": 604, "Color": 608, "NodeType": 612,
}
CA_RECORD_SIZE = 692
SHARED_CLASS_TAB = 87

# ChrSpecs.dbc: dword columns.
SPEC = {
    "ID": 0, "Class": 1, "Spec": 2, "SpecFilename": 3, "Armor": (4, ("Cloth", "Leather", "Mail", "Plate")),
    "PrimaryStats": (8, 3), "Roles": (11, ("MeleeDPS", "RangedDPS", "CasterDPS", "Tank", "Healer", "Support")),
    "DifficultyRating": 17, "PrimaryResources": (18, 1), "SecondaryResources": (19, 5),
    "ExampleSpells": (24, 3), "PassiveSpell": 27, "PassiveID": 28, "Name": 29, "Description": 46,
    "SortOrder": 63, "Role": 64,
}

# CharacterAdvancementEssence.dbc: dword columns (as the server's loader reads them).
ESSENCE_LEVEL, ESSENCE_KEY, ESSENCE_FLAGS, ESSENCE_AE, ESSENCE_TE = 1, 2, 3, 7, 8


class Dbc:
    def __init__(self, path):
        data = open(path, "rb").read()
        magic, self.rows, self.fields, self.rsize, ssize = struct.unpack_from("<4s4I", data)
        if magic != b"WDBC":
            raise ValueError(f"{path}: not a WDBC file")
        self.data = data
        start = 20 + self.rows * self.rsize
        self.strings = data[start:start + ssize]

    def record(self, row):
        return self.data[20 + row * self.rsize:20 + (row + 1) * self.rsize]

    def string(self, offset):
        # As the server reads them: offset 0 is a string too (ChrSpecs.dbc's block starts with one).
        if offset >= len(self.strings):
            return ""
        return self.strings[offset:self.strings.find(b"\0", offset)].decode("utf-8", "replace")


def u32(rec, offset):
    return struct.unpack_from("<I", rec, offset)[0]


def f32(rec, offset):
    return struct.unpack_from("<f", rec, offset)[0]


def lua_string(text):
    out = ['"']
    for ch in text:
        if ch in '"\\':
            out.append("\\" + ch)
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            continue
        elif ord(ch) < 32:
            out.append(f"\\{ord(ch)}")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def lua_value(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return lua_string(value)
    if isinstance(value, float):
        return str(int(value)) if value == int(value) else repr(round(value, 4))
    if isinstance(value, int):
        return str(value)
    if isinstance(value, (list, tuple)):
        return "{" + ", ".join(lua_value(v) for v in value) + "}"
    if isinstance(value, dict):
        return "{" + ", ".join(f"{k} = {lua_value(v)}" for k, v in value.items()) + "}"
    raise TypeError(type(value))


def load(folder):
    def dbc(name):
        return Dbc(os.path.join(folder, name + ".dbc"))

    classes = dbc("ChrClasses")
    class_tokens = {}
    for row in range(classes.rows):
        rec = classes.record(row)
        class_tokens[u32(rec, 0)] = classes.string(u32(rec, 55 * 4))

    class_types_dbc = dbc("CharacterAdvancementClassTypes")
    class_types = {}
    for row in range(class_types_dbc.rows):
        rec = class_types_dbc.record(row)
        type_id, class_id, custom = u32(rec, 0), u32(rec, 8), u32(rec, 16)
        if custom and 12 <= class_id <= 32:
            class_types[type_id] = {"ID": type_id, "Name": class_types_dbc.string(u32(rec, 4)),
                                    "ClassID": class_id, "Token": class_tokens.get(class_id, ""),
                                    "DisplayName": class_types_dbc.string(u32(rec, 24))}

    tab_types_dbc = dbc("CharacterAdvancementTabTypes")
    tab_types = {}
    for row in range(tab_types_dbc.rows):
        rec = tab_types_dbc.record(row)
        tab_types[u32(rec, 0)] = tab_types_dbc.string(u32(rec, 4))

    custom_tokens = {class_tokens[c] for c in range(12, 33) if class_tokens.get(c)}
    specs_dbc = dbc("ChrSpecs")
    specs = {}
    spec_by_class_tab = {}
    for row in range(specs_dbc.rows):
        rec = specs_dbc.record(row)
        col = lambda c: u32(rec, c * 4)
        text = lambda c: specs_dbc.string(col(c))
        token = text(SPEC["Class"])
        if token not in custom_tokens:
            continue
        spec = {"ID": col(0), "Class": token, "Spec": text(SPEC["Spec"]), "SpecFilename": text(SPEC["SpecFilename"]),
                "Name": text(SPEC["Name"]), "Description": text(SPEC["Description"]),
                "DifficultyRating": text(SPEC["DifficultyRating"]), "SortOrder": col(SPEC["SortOrder"]),
                "Role": col(SPEC["Role"]), "PassiveSpell": col(SPEC["PassiveSpell"]),
                "PassiveID": col(SPEC["PassiveID"])}
        first, names = SPEC["Armor"]
        for index, name in enumerate(names):
            spec[name] = bool(col(first + index))
        first, names = SPEC["Roles"]
        for index, name in enumerate(names):
            spec[name] = bool(col(first + index))
        for key in ("PrimaryStats", "PrimaryResources", "SecondaryResources"):
            first, count = SPEC[key]
            spec[key] = [v for v in (text(first + i) for i in range(count)) if v and v.upper() != "NONE"]
        first, count = SPEC["ExampleSpells"]
        spec["ExampleSpells"] = [v for v in (col(first + i) for i in range(count)) if v]
        specs[spec["ID"]] = spec
        spec_by_class_tab[(token, spec["Spec"].upper())] = spec["ID"]

    essence_dbc = dbc("CharacterAdvancementEssence")
    essence = {}
    for row in range(essence_dbc.rows):
        rec = essence_dbc.record(row)
        col = lambda c: u32(rec, c * 4)
        class_id, level = col(ESSENCE_KEY), col(ESSENCE_LEVEL)
        if not 12 <= class_id <= 32 or not 1 <= level <= 255:
            continue
        if any(col(ESSENCE_FLAGS + i) for i in range(4)):
            continue
        essence.setdefault(class_id, {})[level] = (col(ESSENCE_AE), col(ESSENCE_TE))

    ca = dbc("CharacterAdvancement")
    if ca.rsize != CA_RECORD_SIZE:
        raise ValueError(f"CharacterAdvancement.dbc: record size {ca.rsize}, expected {CA_RECORD_SIZE}")
    records = [ca.record(row) for row in range(ca.rows)]
    ids = {u32(rec, 0) for rec in records}
    entries = {}
    for rec in records:
        class_type = class_types.get(u32(rec, CA["ClassType"]))
        if not class_type:
            continue
        tab_id = u32(rec, CA["TabType"])
        tab = tab_types.get(tab_id, "")
        spec_id = 0
        if tab_id != SHARED_CLASS_TAB:
            spec_id = spec_by_class_tab.get((class_type["Token"], tab.upper()))
            if spec_id is None:
                continue
        first, count = CA["Spells"]
        spells = [v for v in (u32(rec, first + 4 * i) for i in range(count)) if v]
        first, count = CA["RequiredIDs"]
        required = [v for v in (u32(rec, first + 4 * i) for i in range(count)) if v]
        first, count = CA["ConnectedNodes"]
        connected = [v for v in (u32(rec, first + 4 * i) for i in range(count)) if v in ids]
        entry = {
            "ID": u32(rec, CA["ID"]), "Class": class_type["Name"], "ClassID": class_type["ClassID"], "Tab": tab,
            "TabID": tab_id, "SpecID": spec_id, "Type": ca.string(u32(rec, CA["Type"])),
            "Name": ca.string(u32(rec, CA["Name"])), "Icon": ca.string(u32(rec, CA["Icon"])),
            "Spells": spells, "AECost": u32(rec, CA["AECost"]), "TECost": u32(rec, CA["TECost"]),
            # The server checks the first level field; the second is the level CoA's client shows for
            # spec nodes (10). The window shows the higher of the two.
            "RequiredLevel": max(u32(rec, CA["Level"]), u32(rec, CA["LevelSpec"])),
            "RequiredAEInvestment": u32(rec, CA["RequiredAEInvestment"]),
            "RequiredTEInvestment": u32(rec, CA["RequiredTEInvestment"]),
            "Flags": u32(rec, CA["Flags"]), "Group": u32(rec, CA["Group"]),
            "Quality": ca.string(u32(rec, CA["Quality"])), "QualityCost": u32(rec, CA["QualityCost"]),
            "PositionX": f32(rec, CA["PositionX"]), "PositionY": f32(rec, CA["PositionY"]),
            "SizeX": f32(rec, CA["SizeX"]), "SizeY": f32(rec, CA["SizeY"]),
            "NodeType": ca.string(u32(rec, CA["NodeType"])), "Color": ca.string(u32(rec, CA["Color"])),
            "Anchor": ca.string(u32(rec, CA["Anchor"])),
        }
        description = ca.string(u32(rec, CA["Description"]))
        if description:
            entry["Description"] = description
        if required:
            entry["RequiredIDs"] = required
        if connected:
            entry["ConnectedNodes"] = connected
        for key in ("Column", "Row", "ParentNode", "Distance"):
            if u32(rec, CA[key]):
                entry[key] = u32(rec, CA[key])
        entries[entry["ID"]] = entry
    return {"classes": class_tokens, "class_types": class_types, "tab_types": tab_types, "specs": specs,
            "essence": essence, "entries": entries}


HEADER = "-- Generated by mod-coa-classes tools/ui-port/talentdata.py from the merged DBCs. Do not edit.\n"


def write(data, out):
    os.makedirs(out, exist_ok=True)
    files = ["CoATalentData.lua"]
    lines = [HEADER, "COA_TALENT_DATA = COA_TALENT_DATA or {}", "local data = COA_TALENT_DATA",
             "data.Entries = data.Entries or {}", "", "data.ClassTypes = {"]
    for type_id, ct in sorted(data["class_types"].items()):
        lines.append(f"    [{type_id}] = {lua_value(ct)},")
    lines += ["}", "", "data.TabTypes = {"]
    for tab_id, token in sorted(data["tab_types"].items()):
        lines.append(f"    [{tab_id}] = {lua_value(token)},")
    lines += ["}", "", "data.Specs = {"]
    for spec_id, spec in sorted(data["specs"].items()):
        lines.append(f"    [{spec_id}] = {lua_value(spec)},")
    lines += ["}", "", "-- [class id][level] = {ability essence (AE), talent essence (TE)}", "data.Essence = {"]
    for class_id, levels in sorted(data["essence"].items()):
        lines.append(f"    [{class_id}] = {{")
        for level, (ae, te) in sorted(levels.items()):
            lines.append(f"        [{level}] = {{{ae}, {te}}},")
        lines.append("    },")
    lines += ["}", ""]
    with open(os.path.join(out, files[0]), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))

    by_class = {}
    for entry in data["entries"].values():
        by_class.setdefault(entry["Class"], []).append(entry)
    for class_name in sorted(by_class):
        name = f"CoATalentData_{class_name}.lua"
        files.append(name)
        lines = [HEADER, "local entries = COA_TALENT_DATA.Entries"]
        for entry in sorted(by_class[class_name], key=lambda e: e["ID"]):
            lines.append(f"entries[{entry['ID']}] = {lua_value(entry)}")
        with open(os.path.join(out, name), "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + "\n")
    with open(os.path.join(out, "CoATalentData.files"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(files) + "\n")
    return files, by_class


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    data = load(sys.argv[1])
    files, by_class = write(data, sys.argv[2])
    specs_by_class = {}
    for spec in data["specs"].values():
        specs_by_class.setdefault(spec["Class"], []).append(spec["Spec"])
    print(f"{len(data['entries'])} entries, {len(data['specs'])} specs, {len(data['essence'])} classes with "
          f"essence budgets, {len(files)} files")
    for class_name, entries in sorted(by_class.items()):
        tabs = sorted({e["Tab"] for e in entries})
        talents = sum(e["Type"] == "Talent" for e in entries)
        print(f"  {class_name:16} {len(entries):4} entries ({talents} talents), tabs {', '.join(tabs)}")


if __name__ == "__main__":
    main()
