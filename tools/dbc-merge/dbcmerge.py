"""Merge the CoA class DBC data into FTA's DBCs.

Usage: python dbcmerge.py FTA_DBC_DIR COA_DBC_DIR CODE_IDS_FILE OUT_DIR [SEEDS_FILE] [--keep-stock-classes]

CODE_IDS_FILE lists the numbers that appear in the module code (whitespace separated); CoA spells
among them are always imported. OUT_DIR receives dbc/ (the merged tables), remap/ (the new IDs)
and summary.txt. Nothing is written into the FTA or CoA folders. SEEDS_FILE lists extra CoA rows to
import, one "Table id" per line (the creature displays of the classes' summons, from CoA's world DB).

The rule (from the project owner): FTA IDs have precedence. A CoA row whose ID is free in FTA keeps
its ID. A CoA row whose ID FTA already uses for something else gets a NEW ID, and every reference
to it in the merged data is rewritten; remap/*.tsv lists the new IDs so code can follow. New IDs
are handed out in the order of the CoA IDs, so a run of consecutive CoA IDs (a rank chain) stays a
run of consecutive IDs.

Kinds of tables:
  generic  - all CoA rows are candidates. Identical rows are shared. A free ID is kept. A clashing
             row is imported under a new ID only if an imported row references it (closure).
             Spell and SkillLine rows with the same name as FTA's row count as the same spell or skill
             (Swords is Swords in both games): FTA's row is used.
  class    - only CoA rows for classes 12-32 are imported (class masks are cut to those classes).
  gt       - per-class game tables: the CoA blocks for classes 12-32 are appended to FTA's.
  referenced - sounds and creature displays: a CoA row comes in only when an imported row (or a seed)
             references it, under the generic rules. CoA's other creatures and sounds stay out.
  coa_only - tables FTA does not have: copied whole, spell references rewritten in place.

FTA's own races (NEW_RACES: Goblin, Broken, Tuskarr, Worgen, Void Elf, Dark Iron Dwarf, High Elf, Eredar)
are not in CoA. They get the CoA classes too:
  - CharBaseInfo gets a (race, class) pair for each of them and each CoA class;
  - a skill FTA gives such a race for all its classes (its racial, its languages, its riding) gets a
    SkillRaceClassInfo row for that race and the CoA classes when no row covers them yet, and the
    skill's SkillLineAbility rows that FTA limits to its own classes get a copy for the CoA classes.
    These rows are FTA's rows with new IDs and the CoA class mask; verifymerge counts them as CoA rows.
Unless --keep-stock-classes is given, CharBaseInfo drops the stock classes (1 to 11): the client then
offers only the CoA classes for new characters. This is the one change to FTA's rows (verifymerge
allows it); gluepatch.py hides the stock class buttons, CoAClasses.DisableStockClasses refuses them on
the server.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(__file__))
from dbclib import HDR, Dbc, detect_string_columns  # noqa: E402

CUSTOM_CLASS_BITS = 0xFFFFF800  # classes 12-32 (class 10, Hero, is bit 0x200 and is left out)
NEW_SPELL_BASE = 691000         # first block free in both Spell.dbc files
# The client indexes these tables with one pointer and a count per skill (Wow.exe 3.3.5a, 0x812200), so the rows
# of a skill must follow each other in the file. With a skill's rows in several places it only sees the last
# run: characters of the CoA classes had no Common or Orcish that way. {table: column of the skill line}
GROUPED_BY_SKILL = {"SkillRaceClassInfo": 1, "SkillLineAbility": 1}
LANGUAGE_CATEGORY = 10         # SkillLine category of the languages
NEW_RACES = (9, 14, 17, 22, 23, 24, 25, 26)  # FTA's playable races that CoA does not have
STOCK_CLASSES = range(1, 12)
ALL_STOCK_BUT_DK = 0x5DF        # a row with all these class bits is meant for every class of the race


def _loc(*starts):
    """Columns of 16-locale string blocks (the 17th column of each block is a flags int)."""
    return set().union(*(range(s, s + 16) for s in starts))


# 3.3.5 string columns; tables not listed here are guessed from the data (detect_string_columns)
KNOWN_STRING_COLS = {
    "Spell": _loc(136, 153, 170, 187),
    "SkillLine": _loc(3, 20, 38),
    "SpellIcon": {1},
    "SpellVisualEffectName": {1, 2},
    "SpellMissileMotion": {1, 2},
    "SpellItemEnchantment": _loc(14),
    "CreatureFamily": _loc(10) | {27},
    "ChrClasses": _loc(4, 21, 38) | {55},
    "TalentTab": _loc(1) | {23},
    "SpellShapeshiftForm": _loc(2),
    "SpellFocusObject": _loc(1),
    "SpellRange": _loc(6, 23),
    "SpellDescriptionVariables": {1},
    "SoundEntries": {2, 23} | set(range(3, 13)),
    "SoundEntriesAdvanced": {23},
    "CreatureDisplayInfo": {6, 7, 8, 9},
    "CreatureModelData": {2},
    "CreatureDisplayInfoExtra": {20},
}
NO_STRINGS = """SpellVisual SpellVisualKit SpellVisualKitModelAttach SpellMissile SpellDuration SpellRadius SpellCastTimes
SpellCategory SpellRuneCost SpellDifficulty SummonProperties OverrideSpellData SkillLineAbility SkillRaceClassInfo
Talent CreatureSoundData NPCSounds""".split()
for _n in NO_STRINGS:
    KNOWN_STRING_COLS[_n] = set()
SPELL_STRING_COLS = KNOWN_STRING_COLS["Spell"]

# ---------------------------------------------------------------- references (column -> table)
STATIC_REFS = {
    "Spell": {1: "SpellCategory", 18: "SpellFocusObject", 24: "Spell", 25: "Spell", 26: "Spell", 27: "Spell",
              28: "SpellCastTimes", 40: "SpellDuration", 46: "SpellRange", 92: "SpellRadius", 93: "SpellRadius",
              94: "SpellRadius", 116: "Spell", 117: "Spell", 118: "Spell", 131: "SpellVisual", 132: "SpellVisual",
              133: "SpellIcon", 134: "SpellIcon", 226: "SpellRuneCost", 227: "SpellMissile",
              232: "SpellDescriptionVariables", 233: "SpellDifficulty"},
    "SpellDifficulty": {1: "Spell", 2: "Spell", 3: "Spell", 4: "Spell"},
    "SpellVisual": {**{c: "SpellVisualKit" for c in (1, 2, 3, 4, 5, 6, 14, 15, 22, 23, 24, 25)},
                    8: "SpellVisualEffectName", 11: "SoundEntries", 12: "SoundEntries", 21: "SpellMissileMotion"},
    "SpellVisualKit": {**{c: "SpellVisualEffectName" for c in range(3, 15)}, 15: "SoundEntries"},
    "SoundEntries": {29: "SoundEntriesAdvanced"},
    "SoundEntriesAdvanced": {1: "SoundEntries"},
    "NPCSounds": {c: "SoundEntries" for c in range(1, 5)},
    "CreatureSoundData": {**{c: "SoundEntries" for c in (*range(1, 23), 24, *range(26, 31), *range(33, 37))},
                          23: "NPCSounds", 37: "CreatureSoundData"},
    "CreatureDisplayInfo": {1: "CreatureModelData", 2: "CreatureSoundData", 3: "CreatureDisplayInfoExtra",
                            12: "NPCSounds"},
    "CreatureModelData": {13: "CreatureSoundData"},
    "SpellVisualKitModelAttach": {1: "SpellVisualKit", 2: "SpellVisualEffectName"},
    "SpellItemEnchantment": {34: "SpellItemEnchantmentCondition"},
    "SkillLine": {37: "SpellIcon"},
    "TalentTab": {18: "SpellIcon"},
    # col 1 (tab) is remapped when the talents are imported, with their tab
    "Talent": {**{c: "Spell" for c in range(4, 13)}, 13: "Talent", 14: "Talent", 15: "Talent"},
    "CreatureFamily": {5: "SkillLine", 6: "SkillLine"},
    "SpellShapeshiftForm": {**{c: "CreatureDisplayInfo" for c in range(23, 27)}, **{c: "Spell" for c in range(27, 35)}},
    "OverrideSpellData": {c: "Spell" for c in range(1, 11)},
    "SkillLineAbility": {1: "SkillLine", 2: "Spell", 8: "Spell"},
    "SkillRaceClassInfo": {1: "SkillLine"},
    # CoA-only tables (spell columns found by fkscan.py and checked by hand)
    "CharacterAdvancement": {c: "Spell" for c in (5, 6, 7, 8, 9, 16, 20, 24)},
    "ChrSpecs": {24: "Spell", 25: "Spell", 27: "Spell"},
    "ChrClassesRoles": {4: "Spell"},
    "CharacterCreationArchetypes": {3: "Spell", 4: "Spell", 5: "Spell", 6: "Spell"},
    "CharacterCreationArchetypeDetails": {11: "Spell"},
    "CharacterCreationClassDetails": {11: "Spell"},
    "CharacterCreationShapeshiftDetails": {10: "Spell"},
    "SpellRank": {1: "Spell", 2: "Spell"},
    "SpellAffect": {1: "Spell", 2: "Spell"},
    "SpellCharges": {0: "Spell"},
    "SpellCustomAttr": {1: "Spell"},
    "SpellAddon": {1: "Spell"},
    "SpellActivationOverlays": {1: "Spell", 7: "Spell"},
}
ENCHANT_EFFECTS = {53, 54, 92, 156}
SKILL_EFFECTS = {44, 118}
SKILL_AURAS = {30, 98}


def spell_dynamic_refs(row):
    """References that depend on the effect type."""
    for i in range(3):
        effect, aura = row[71 + i], row[95 + i]
        if effect in ENCHANT_EFFECTS:
            yield 110 + i, "SpellItemEnchantment"
        if effect == 28:
            yield 113 + i, "SummonProperties"
        if aura == 36:
            yield 110 + i, "SpellShapeshiftForm"
        if effect in SKILL_EFFECTS or aura in SKILL_AURAS:
            yield 110 + i, "SkillLine"
        if aura == 293:
            yield 110 + i, "OverrideSpellData"


def enchant_dynamic_refs(row):
    for i in range(3):
        if row[2 + i] in (1, 3, 7):  # combat / equip / use spell
            yield 11 + i, "Spell"


DYNAMIC_REFS = {"Spell": spell_dynamic_refs, "SpellItemEnchantment": enchant_dynamic_refs}


def refs_of(table, row):
    for c, t in STATIC_REFS.get(table, {}).items():
        if c < len(row):
            yield c, t
    if table in DYNAMIC_REFS:
        yield from DYNAMIC_REFS[table](row)


GENERIC = """Spell SpellIcon SpellVisual SpellVisualKit SpellVisualEffectName SpellVisualKitModelAttach SpellMissile
SpellMissileMotion SpellDuration SpellRange SpellRadius SpellCastTimes SpellCategory SpellRuneCost SpellDifficulty
SpellFocusObject SpellItemEnchantment SpellItemEnchantmentCondition SummonProperties SpellShapeshiftForm
SpellDescriptionVariables CreatureFamily SkillLine OverrideSpellData""".split()
REFERENCED = """SoundEntries SoundEntriesAdvanced NPCSounds CreatureSoundData CreatureDisplayInfo
CreatureModelData CreatureDisplayInfoExtra""".split()
CLASS = "ChrClasses CharBaseInfo CharStartOutfit SkillRaceClassInfo SkillLineAbility TalentTab Talent".split()
GT = """gtChanceToMeleeCrit gtChanceToMeleeCritBase gtChanceToSpellCrit gtChanceToSpellCritBase gtOCTClassCombatRatingScalar
gtOCTRegenHP gtOCTRegenMP gtRegenHPPerSpt gtRegenMPPerSpt""".split()
COA_ONLY = """CharacterAdvancement CharacterAdvancementCategories CharacterAdvancementClassTypes CharacterAdvancementEssence
CharacterAdvancementTabTypes ChrSpecs ChrClassesRoles CharacterCreationArchetypes CharacterCreationArchetypeDetails
CharacterCreationArchetypeCategories CharacterCreationArchetypeRoles CharacterCreationClassDetails
CharacterCreationPetDetails CharacterCreationShapeshiftDetails SpellRank SpellAffect SpellCharges SpellChargesCategory
SpellCustomAttr SpellAddon SpellAlternativePowerType SpellActivationOverlays""".split()
# Child rows that only make sense with their parent: imported with the parent.
CHILD_OF = {"SpellVisualKitModelAttach": (1, "SpellVisualKit"), "Talent": (1, "TalentTab")}


# ---------------------------------------------------------------- loading
def grouped(rows, column):
    """The rows with those of equal `column` next to each other, groups and rows in the order they came."""
    groups = {}
    for row in rows:
        groups.setdefault(row[column], []).append(row)
    return [row for group in groups.values() for row in group]


class Table:
    def __init__(self, name):
        self.name = name
        self.f = Dbc(os.path.join(FTA_DIR, name + ".dbc"))
        self.c = Dbc(os.path.join(COA_DIR, name + ".dbc"))
        assert (self.f.fields, self.f.rsize) == (self.c.fields, self.c.rsize), name
        self.raw = self.f.raw
        if self.raw:
            n = self.f.rsize // 4
            assert self.f.rsize % 4 == 0 or name == "CharBaseInfo", name
            if self.f.rsize % 4 == 0:
                def unpack(rec):
                    return list(struct.unpack_from("<" + "I" * n, rec[0]))
            else:
                def unpack(rec):
                    return [rec[0]]
            self.frows = [unpack(r) for r in self.f.records]
            self.crows = [unpack(r) for r in self.c.records]
            self.scols = set()
        else:
            if name in KNOWN_STRING_COLS:
                self.scols = KNOWN_STRING_COLS[name]
            else:
                self.scols = detect_string_columns(self.f, self.c)
                print(f"  {name}: string columns guessed from data: {sorted(self.scols)}")
            self.frows = [self.decode(self.f, r) for r in self.f.records]
            self.crows = [self.decode(self.c, r) for r in self.c.records]
        self.f.records = self.c.records = None  # decoded copies are kept instead
        self.fby = {r[0]: r for r in self.frows}
        self.cby = {r[0]: r for r in self.crows}
        self.used = set(self.fby) | set(self.cby)
        self.map = {}        # CoA id -> id in the merged table, for every CoA row that was resolved
        self.imported = {}   # merged id -> row (CoA rows to add)
        ints = [i for i in self.used if isinstance(i, int)]
        self.next_id = NEW_SPELL_BASE if name == "Spell" else max(ints, default=0) + 1

    def decode(self, d, rec):
        return [d.string(v) if c in self.scols else v for c, v in enumerate(rec)]

    def new_id(self):
        while self.next_id in self.used:
            self.next_id += 1
        self.used.add(self.next_id)
        return self.next_id

    def name_of(self, row):
        col = {"Spell": 136, "SkillLine": 3, "SpellIcon": 1}.get(self.name)
        if col is None or col >= len(row):
            return ""
        v = row[col]
        return v.decode("utf-8", "replace") if isinstance(v, bytes) else str(v)

    def status(self, cid):
        """'same' (use FTA row), 'free' (keep id) or 'clash'."""
        crow = self.cby[cid]
        frow = self.fby.get(cid)
        if frow is None:
            return "free"
        if frow == crow:
            return "same"
        if self.name == "Spell" and crow[136] and crow[136] == frow[136]:
            return "same"
        if self.name == "SkillLine" and crow[3] and crow[3] == frow[3]:
            return "same"
        return "clash"

    def write(self, rows):
        path = os.path.join(DBC_OUT, self.name + ".dbc")
        rows = sorted(rows, key=lambda r: r[0])
        if self.name in GROUPED_BY_SKILL:
            rows = grouped(rows, GROUPED_BY_SKILL[self.name])
        if self.raw:
            with open(path, "wb") as fh:
                fh.write(HDR.pack(b"WDBC", len(rows), self.f.hdr_fields, self.f.rsize, 1))
                for r in rows:
                    fh.write(r[0] if isinstance(r[0], bytes) else struct.pack("<" + "I" * len(r), *r))
                fh.write(b"\0")
            return
        block = bytearray(b"\0")
        offsets = {b"": 0}
        packed = []
        for r in rows:
            rec = []
            for c, v in enumerate(r):
                if c in self.scols:
                    s = v or b""
                    if s not in offsets:
                        offsets[s] = len(block)
                        block += s + b"\0"
                    rec.append(offsets[s])
                else:
                    rec.append(v)
            packed.append(struct.pack("<" + "I" * len(rec), *rec))
        with open(path, "wb") as fh:
            fh.write(HDR.pack(b"WDBC", len(rows), self.f.hdr_fields, self.f.rsize, len(block)))
            fh.writelines(packed)
            fh.write(block)


def add_new_race_rows(tables):
    """CharBaseInfo pairs and skill rows that open the CoA classes to NEW_RACES. Returns summary lines."""
    notes = []
    cbi = tables["CharBaseInfo"]
    classes = [c for c in range(12, 33) if c in tables["ChrClasses"].cby]
    have = {r[0] for r in cbi.frows} | set(cbi.imported)
    added = 0
    for race in NEW_RACES:
        for klass in classes:
            raw = bytes([race, klass])
            if raw not in have:
                cbi.imported[raw] = [raw]
                added += 1
    notes.append(f"CharBaseInfo: +{added} pairs for FTA's races {list(NEW_RACES)}")

    new_mask = sum(1 << (r - 1) for r in NEW_RACES)
    srci = tables["SkillRaceClassInfo"]
    every = srci.frows + list(srci.imported.values())

    def coa_covered(skill, bit):
        return any(r[1] == skill and r[2] & bit and r[3] & CUSTOM_CLASS_BITS for r in every)

    gaps = {}   # skill -> race bits without a row for the CoA classes
    for frow in srci.frows:
        races = frow[2] & new_mask
        if not races or frow[3] & CUSTOM_CLASS_BITS or frow[3] & ALL_STOCK_BUT_DK != ALL_STOCK_BUT_DK:
            continue
        bits = 0
        for race in NEW_RACES:
            bit = 1 << (race - 1)
            if races & bit and not coa_covered(frow[1], bit) and not gaps.get(frow[1], 0) & bit:
                bits |= bit
        if bits:
            row = list(frow)
            row[0] = srci.new_id()
            row[2] = bits
            row[3] = CUSTOM_CLASS_BITS
            srci.imported[row[0]] = row
            gaps[frow[1]] = gaps.get(frow[1], 0) | bits
    notes.append(f"SkillRaceClassInfo: +{sum(1 for _ in gaps)} skills opened to the CoA classes of FTA's races")

    # The client lists a language only when SkillLineAbility has a row for the character's race AND
    # class, and FTA's rows stop at the stock classes. CoA's own client leaves both masks open, so every
    # language gets one row for the CoA classes with any race. (Which languages a character knows is
    # decided by the skills the server grants, not by this row.)
    sla = tables["SkillLineAbility"]
    languages = {r[0] for r in tables["SkillLine"].frows if r[1] == LANGUAGE_CATEGORY}
    rows = sla.frows + list(sla.imported.values())
    opened = {(r[1], r[2]) for r in rows if r[1] in languages and not r[3]
              and (not r[4] or r[4] & CUSTOM_CLASS_BITS == CUSTOM_CLASS_BITS)}
    spoken = 0
    for frow in sla.frows:
        if frow[1] not in languages or (frow[1], frow[2]) in opened:
            continue
        opened.add((frow[1], frow[2]))
        row = list(frow)
        row[0] = sla.new_id()
        row[3] = 0
        row[4] = CUSTOM_CLASS_BITS
        sla.imported[row[0]] = row
        spoken += 1
    notes.append(f"SkillLineAbility: +{spoken} language rows for the CoA classes of every race")

    copies = 0
    for frow in sla.frows:
        if frow[1] in languages:
            continue
        bits = gaps.get(frow[1], 0)
        if not bits or not frow[4] or frow[4] & CUSTOM_CLASS_BITS:
            continue
        races = bits if not frow[3] else frow[3] & bits
        if not races or frow[4] & ALL_STOCK_BUT_DK != ALL_STOCK_BUT_DK:
            continue
        row = list(frow)
        row[0] = sla.new_id()
        row[3] = races
        row[4] = CUSTOM_CLASS_BITS
        sla.imported[row[0]] = row
        copies += 1
    notes.append(f"SkillLineAbility: +{copies} rows of those skills for the CoA classes")
    return notes


def main():
    global FTA_DIR, COA_DIR, DBC_OUT
    keep_stock = "--keep-stock-classes" in sys.argv[1:]
    args = [a for a in sys.argv[1:] if a != "--keep-stock-classes"]
    if len(args) not in (4, 5):
        sys.exit(__doc__)
    FTA_DIR, COA_DIR, code_ids_file, out = args[:4]
    seeds_file = args[4] if len(args) > 4 else None
    DBC_OUT = os.path.join(out, "dbc")
    remap_out = os.path.join(out, "remap")
    os.makedirs(DBC_OUT, exist_ok=True)
    os.makedirs(remap_out, exist_ok=True)

    tables = {n: Table(n) for n in GENERIC + REFERENCED + CLASS + GT}
    print("loaded", len(tables), "tables")

    # ------------------------------------------------------------ closure
    work = []  # (table, merged id) of imported rows whose references still need resolving
    coa_only_rows = {}

    def resolve(tname, cid):
        """Return the merged id for CoA row cid of tname, importing it if needed."""
        t = tables.get(tname)
        if t is None or cid not in t.cby:
            return cid
        if cid in t.map:
            return t.map[cid]
        if t.status(cid) == "same":
            t.map[cid] = cid
            return cid
        mid = cid if t.status(cid) == "free" else t.new_id()
        t.map[cid] = mid
        t.imported[mid] = list(t.cby[cid])
        t.imported[mid][0] = mid
        work.append((tname, mid))
        return mid

    def import_row(tname, row, new_id=None):
        """Import a CoA row of a class table: its references are resolved by drain()."""
        row = list(row)
        if new_id is not None:
            row[0] = new_id
        tables[tname].imported[row[0]] = row
        work.append((tname, row[0]))

    def drain():
        while work:
            tname, mid = work.pop()
            row = tables[tname].imported[mid] if tname in tables else coa_only_rows[tname][mid]
            for c, target in list(refs_of(tname, row)):
                v = row[c]
                if v and target in tables and v in tables[target].cby:
                    row[c] = resolve(target, v)

    # 1) every generic CoA row whose ID is free in FTA comes in as is
    for n in GENERIC:
        t = tables[n]
        if n in CHILD_OF:
            continue  # children come with their parent (step 5)
        for cid in list(t.cby):
            if cid not in t.fby:
                resolve(n, cid)
    drain()

    # 2) class tables
    t = tables["ChrClasses"]
    for cid, row in t.cby.items():
        if 12 <= cid <= 32:
            assert cid not in t.fby
            import_row("ChrClasses", row)

    t = tables["CharBaseInfo"]
    fset = {r[0] for r in t.frows}
    for r in t.crows:
        raw = r[0]  # packed (race, class)
        if 12 <= raw[1] <= 32 and raw not in fset:
            t.imported[raw] = [raw]

    t = tables["CharStartOutfit"]
    for cid, row in t.cby.items():
        if 12 <= (row[1] >> 8) & 0xFF <= 32:  # packed race, class, gender, outfit
            import_row("CharStartOutfit", row, None if cid not in t.fby else t.new_id())

    for n, mask_col in (("SkillRaceClassInfo", 3), ("SkillLineAbility", 4)):
        t = tables[n]
        for cid, row in t.cby.items():
            mask = row[mask_col]
            custom = mask & CUSTOM_CLASS_BITS
            coa_skill = row[1] in tables["SkillLine"].cby and row[1] not in tables["SkillLine"].fby
            if not custom and not (mask == 0 and coa_skill):
                continue
            row = list(row)
            if custom:
                row[mask_col] = custom
            import_row(n, row, None if cid not in t.fby else t.new_id())

    t = tables["TalentTab"]
    tab_map = {}
    for cid, row in t.cby.items():
        if row[20] & CUSTOM_CLASS_BITS:
            row = list(row)
            row[20] &= CUSTOM_CLASS_BITS
            nid = cid if cid not in t.fby else t.new_id()
            tab_map[cid] = t.map[cid] = nid
            import_row("TalentTab", row, nid)
    t = tables["Talent"]
    for cid, row in t.cby.items():
        if row[1] in tab_map:
            row = list(row)
            row[1] = tab_map[row[1]]
            nid = cid if cid not in t.fby else t.new_id()
            t.map[cid] = nid
            import_row("Talent", row, nid)
    drain()

    # 3) CoA-only tables: copied whole, so their spell references come in too
    for n in COA_ONLY:
        p = os.path.join(COA_DIR, n + ".dbc")
        if not os.path.exists(p):
            print("missing", n)
            continue
        d = Dbc(p)
        dwords = d.rsize // 4
        rows = {}
        for i, rec in enumerate(d.records):
            data = rec[0] if d.raw else struct.pack("<" + "I" * d.fields, *rec)
            rows[i] = list(struct.unpack_from("<" + "I" * dwords, data))
        coa_only_rows[n] = rows
        work.extend((n, i) for i in rows)
        drain()

    # 4) seeds: CoA class spells (families 18-38) and CoA spell IDs the module code uses
    spell = tables["Spell"]
    code_ids = {int(x) for x in open(code_ids_file).read().split() if x.strip().isdigit()}
    for cid, row in spell.cby.items():
        if 18 <= row[208] <= 38 or (cid >= 100000 and cid in code_ids):
            resolve("Spell", cid)
    drain()

    #    seeds: extra CoA rows named on the command line (creature displays of the classes' summons)
    if seeds_file:
        for line in open(seeds_file):
            parts = line.split()
            if len(parts) == 2 and parts[1].isdigit():
                resolve(parts[0], int(parts[1]))
        drain()

    # 5) children of imported parents
    for n, (pcol, parent) in CHILD_OF.items():
        if n == "Talent":
            continue  # handled with the talent tabs
        t, pt = tables[n], tables[parent]
        imported_parents = {cid for cid in pt.cby if cid in pt.map and pt.map[cid] in pt.imported}
        for cid, row in t.cby.items():
            if row[pcol] in imported_parents and cid not in t.map and t.status(cid) != "same":
                resolve(n, cid)
        drain()

    # 6) new IDs in CoA order: the closure handed out new IDs in the order it reached the rows.
    #    Reassign them so that the moved rows keep the order of their CoA IDs.
    trans = {}
    for n, t in tables.items():
        moved = sorted((cid, mid) for cid, mid in t.map.items() if mid != cid and mid in t.imported)
        if not moved:
            continue
        pool = sorted(mid for _, mid in moved)
        tt = {}
        for (cid, mid), new in zip(moved, pool):
            tt[mid] = new
            t.map[cid] = new
        trans[n] = tt
        t.imported = {tt.get(k, k): r for k, r in t.imported.items()}
        for k, r in t.imported.items():
            r[0] = k

    def retarget(tname, row):
        for c, target in list(refs_of(tname, row)):
            if target in trans and row[c] in trans[target]:
                row[c] = trans[target][row[c]]
        if tname == "Talent" and "TalentTab" in trans and row[1] in trans["TalentTab"]:
            row[1] = trans["TalentTab"][row[1]]

    for n, t in tables.items():
        for r in t.imported.values():
            retarget(n, r)
    for n, rows in coa_only_rows.items():
        for r in rows.values():
            retarget(n, r)

    # 7) FTA's own races get the CoA classes (rows made from FTA's rows; no references to resolve)
    new_race_notes = add_new_race_rows(tables)

    # 8) the stock classes leave the character creation screen
    cbi = tables["CharBaseInfo"]
    dropped_stock = 0
    if not keep_stock:
        before = len(cbi.frows)
        cbi.frows = [r for r in cbi.frows if r[0][1] not in STOCK_CLASSES]
        dropped_stock = before - len(cbi.frows)

    # ------------------------------------------------------------ output
    summary = list(new_race_notes)
    summary.append(f"CharBaseInfo: {dropped_stock} stock class pairs dropped" if not keep_stock
                   else "CharBaseInfo: stock class pairs kept (--keep-stock-classes)")
    for n, t in tables.items():
        if n in GT:
            # gt tables are indexed by (class - 1) * block + n: append the CoA blocks of classes 12-32
            block = len(t.frows) // 11
            assert len(t.frows) == 11 * block and len(t.crows) == 32 * block, n
            rows = t.frows + t.crows[11 * block:32 * block]
            with open(os.path.join(DBC_OUT, n + ".dbc"), "wb") as fh:
                fh.write(HDR.pack(b"WDBC", len(rows), t.f.hdr_fields, t.f.rsize, 1))
                for r in rows:
                    fh.write(struct.pack("<" + "I" * len(r), *r))
                fh.write(b"\0")
            summary.append(f"{n}: {len(t.frows)} FTA rows + {len(rows) - len(t.frows)} CoA rows")
            continue
        t.write(t.frows + list(t.imported.values()))
        if n == "CharBaseInfo":
            summary.append(f"{n}: +{len(t.imported)} rows")
            continue
        moved = {cid: mid for cid, mid in t.map.items() if mid != cid}
        summary.append(f"{n}: FTA {len(t.frows)} + CoA {len(t.imported)} = {len(t.frows) + len(t.imported)} rows; "
                       f"{len(moved)} CoA rows moved to new IDs")
        if moved:
            with open(os.path.join(remap_out, n + ".tsv"), "w", encoding="utf-8") as fh:
                fh.write("coa_id\tnew_id\tcoa_name\tfta_row_name\n")
                for cid, mid in sorted(moved.items()):
                    fh.write(f"{cid}\t{mid}\t{t.name_of(t.cby[cid])}\t{t.name_of(t.fby.get(cid, []))}\n")

    for n, rows in coa_only_rows.items():
        d = Dbc(os.path.join(COA_DIR, n + ".dbc"))
        with open(os.path.join(COA_DIR, n + ".dbc"), "rb") as fh:
            data = bytearray(fh.read())
        for i, row in rows.items():
            struct.pack_into("<" + "I" * len(row), data, HDR.size + i * d.rsize, *row)
        with open(os.path.join(DBC_OUT, n + ".dbc"), "wb") as fh:
            fh.write(data)
        summary.append(f"{n}: copied from CoA, {len(rows)} rows, spell references rewritten")

    # PowerDisplay: packed 15-byte rows (id, power type, string, r, g, b). Rows FTA also has must be
    # identical (they are); the others are appended with their string moved into the new block.
    pf, pc = Dbc(os.path.join(FTA_DIR, "PowerDisplay.dbc")), Dbc(os.path.join(COA_DIR, "PowerDisplay.dbc"))

    def pdec(d, r):
        pid, ptype, soff = struct.unpack_from("<III", r[0])
        return pid, ptype, d.string(soff) or b"", r[0][12:]

    f_rows = {pdec(pf, r)[0]: pdec(pf, r) for r in pf.records}
    block, offsets, out_rows, added = bytearray(b"\0"), {b"": 0}, [], 0
    for d in (pf, pc):
        for r in d.records:
            pid, ptype, s, tail = pdec(d, r)
            if d is pc:
                if pid in f_rows:
                    assert f_rows[pid] == (pid, ptype, s, tail), f"PowerDisplay {pid} differs"
                    continue
                added += 1
            if s not in offsets:
                offsets[s] = len(block)
                block += s + b"\0"
            out_rows.append(struct.pack("<III", pid, ptype, offsets[s]) + tail)
    with open(os.path.join(DBC_OUT, "PowerDisplay.dbc"), "wb") as fh:
        fh.write(HDR.pack(b"WDBC", len(out_rows), pf.hdr_fields, pf.rsize, len(block)))
        fh.writelines(out_rows)
        fh.write(block)
    summary.append(f"PowerDisplay: FTA {pf.rows} rows + {added} CoA rows (the others are identical)")

    spell_remap = {cid: mid for cid, mid in spell.map.items() if mid != cid}
    with open(os.path.join(remap_out, "spell_ids_in_code.tsv"), "w", encoding="utf-8") as fh:
        fh.write("coa_id\tnew_id\tcoa_name\tfta_row_name\n")
        for cid in sorted(set(spell_remap) & code_ids):
            fh.write(f"{cid}\t{spell_remap[cid]}\t{spell.name_of(spell.cby[cid])}\t{spell.name_of(spell.fby[cid])}\n")

    same_name_changed = sorted(cid for cid in spell.map if spell.map[cid] == cid and cid in spell.fby
                               and spell.fby[cid] != spell.cby[cid])
    with open(os.path.join(remap_out, "spell_same_name_kept_fta.tsv"), "w", encoding="utf-8") as fh:
        fh.write("id\tname\n")
        for cid in same_name_changed:
            fh.write(f"{cid}\t{spell.name_of(spell.fby[cid])}\n")

    with open(os.path.join(out, "summary.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(summary) + "\n")
        fh.write(f"\nSpell: {len(spell_remap)} CoA spells moved to new IDs ({NEW_SPELL_BASE}+), "
                 f"{len(set(spell_remap) & code_ids)} of them appear as numbers in the module code\n")
        fh.write(f"Spell: {len(same_name_changed)} referenced CoA spells share ID and name with a different FTA "
                 "row; FTA's row is used\n")
    print(open(os.path.join(out, "summary.txt"), encoding="utf-8").read())


if __name__ == "__main__":
    main()
