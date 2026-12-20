"""Builds the world database import for the CoA classes (12-32) on From The Ashes.

    python worldimport.py <CoA dump> <merge out folder> <FTA dbc folder> <code_ids_mapped.txt>
                          <script_names.txt> <FTA worldserver.conf> <out folder> [<AscensionStarterData.h>]

<CoA dump> is CoA's clean database snapshot (Database/Clean/databases.sql.gz of the CoA repack).
<merge out folder> is dbcmerge.py's output (merged dbc/ and remap/). <FTA dbc folder> holds FTA's own,
unmerged DBCs. <code_ids_mapped.txt> is as for artpatch.py. <script_names.txt> lists the script names the
module registers (see the README). The FTA world database is read through the WorldDatabaseInfo of
<FTA worldserver.conf>; nothing is written to it. <AscensionStarterData.h> is the module's starter data
(src/shared); when given, the starter items it lists come in too, with the item looks itempatch.py moved
(remap/ItemDisplayInfo.tsv; run itempatch.py first).

FTA has precedence, as in the DBC merge:

* class rows (character creation, class stats, the class trainer lists) only for classes 12-32;
* spell rows (ranks, procs, bonuses, scripts, links and so on) only for class spells (as artpatch.py finds
  them) that came from CoA: FTA's own spells, those of its Spell.dbc and of its spell_dbc table, keep
  FTA's rows;
* creatures only when FTA has no creature with that entry: the creatures the class spells summon, turn
  into or ride, and those the module code names;
* items only when FTA has no item with that entry: the classes' starter gear;
* a key FTA already has in a table is never replaced.

Every CoA spell, skill line, creature display and shapeshift form ID is rewritten with the merge's remap
tables. A start position is taken from FTA's own rows for that race.

FTA's own races that CoA does not have (NEW_RACES) get every CoA class too: a playercreateinfo row per
race and class (FTA's start position for the race), the action bar the class has for every CoA race
(racial buttons left out), and copies of the playercreateinfo_skills and playercreateinfo_spell_custom
rows FTA gives such a race for all its classes (languages, racials, riding; weapon and armor
proficiencies stay with the module's class baseline), with the CoA class mask.

Writes into <out folder>:

* coa_world_import.sql: per table, a DELETE of exactly the keys it adds, then the INSERTs. Run it again
  after a new build of this file: it replaces its own rows only.
* report.txt: what was left out or changed, and why.
* fta_baseline.json: the keys FTA had before the first import. Later runs use it, so that the rows of an
  earlier import do not count as FTA's own. Delete it only together with a restore of the world database.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict

import sqldump
from artpatch import Table, class_spells, SUMMON_EFFECTS, CREATURE_AURAS

COA_CLASSES = range(12, 33)
COA_MASK = 0xFFFFF800  # class bits 12-32
FTA_MASK = 0x000007FF
NEW_RACES = (9, 14, 17, 22, 23, 24, 25, 26)  # FTA's playable races that CoA does not have (as dbcmerge.py)
NEW_RACE_MASK = sum(1 << (r - 1) for r in NEW_RACES)
ALL_STOCK_BUT_DK = 0x5DF
TRAINER_IDS = range(900012, 900033)
LOW_ENTRY = 1000  # module numbers below this are rarely creature entries

COA_TABLES = """playercreateinfo playercreateinfo_action playercreateinfo_spell_custom player_class_stats
trainer trainer_spell trainer_locale spell_ranks spell_proc spell_bonus_data spell_script_names
spell_linked_spell spell_custom_attr spell_group spell_group_stack_rules spell_area spell_cooldown_overrides
spell_pet_auras spell_target_position spell_threat spell_required spell_cone spell_scripts conditions
creature_template creature_template_model creature_template_addon creature_template_movement
creature_template_resistance creature_template_spell creature_equip_template npc_spellclick_spells
smart_scripts pet_levelstats player_shapeshift_model spell_proc_event spell_enchant_proc_data
item_template""".split()

# Spell-keyed tables: key column; other spell columns to rewrite.
SPELL_TABLES = {
    "spell_ranks": ("first_spell_id", ["spell_id"]),
    "spell_proc": ("SpellId", []),
    "spell_bonus_data": ("entry", []),
    "spell_script_names": ("spell_id", []),
    "spell_linked_spell": ("spell_trigger", ["spell_effect"]),
    "spell_custom_attr": ("spell_id", []),
    "spell_group": ("spell_id", []),
    "spell_area": ("spell", ["aura_spell"]),
    "spell_cooldown_overrides": ("Id", []),
    "spell_pet_auras": ("spell", ["aura"]),
    "spell_target_position": ("ID", []),
    "spell_threat": ("entry", []),
    "spell_required": ("spell_id", ["req_spell"]),
    "spell_cone": ("ID", []),
    "spell_scripts": ("id", []),
}
# Key columns FTA's baseline is read for (FTA table -> SQL selecting one key per row).
BASELINE = {
    "spell_dbc": "SELECT ID FROM spell_dbc",
    "item_template": "SELECT entry FROM item_template",
    "creature_template": "SELECT entry FROM creature_template",
    "item_template_columns": "SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() "
                             "AND TABLE_NAME = 'item_template' ORDER BY ORDINAL_POSITION",
    "creature_scripts": "SELECT DISTINCT ScriptName FROM creature_template WHERE ScriptName <> ''",
    "spell_scripts_names": "SELECT DISTINCT ScriptName FROM spell_script_names",
    "trainer": "SELECT Id FROM trainer",
    "spell_group": "SELECT DISTINCT id FROM spell_group",
    "spell_group_stack_rules": "SELECT CONCAT(group_id, ':', stack_rule) FROM spell_group_stack_rules",
    "player_class_stats": "SELECT DISTINCT Class FROM player_class_stats",
    "playercreateinfo_classes": "SELECT DISTINCT class FROM playercreateinfo",
    "playercreateinfo_action": "SELECT DISTINCT class FROM playercreateinfo_action",
    "playercreateinfo_spell_custom": "SELECT DISTINCT classmask FROM playercreateinfo_spell_custom",
    "player_shapeshift_model": "SELECT DISTINCT ShapeshiftID FROM player_shapeshift_model",
    "conditions": "SELECT DISTINCT CONCAT(SourceTypeOrReferenceId, ':', SourceEntry) FROM conditions",
    "smart_scripts": "SELECT DISTINCT entryorguid FROM smart_scripts WHERE source_type = 0",
    "pet_levelstats": "SELECT DISTINCT creature_entry FROM pet_levelstats",
    "creature_equip_template": "SELECT DISTINCT CreatureID FROM creature_equip_template",
    "npc_spellclick_spells": "SELECT DISTINCT npc_entry FROM npc_spellclick_spells",
}
for _t, (_k, _) in SPELL_TABLES.items():
    BASELINE["key:" + _t] = f"SELECT DISTINCT {_k} FROM {_t}"
BASELINE["key:spell_ranks"] = "SELECT DISTINCT spell_id FROM spell_ranks"
BASELINE["key:spell_linked_spell"] = "SELECT DISTINCT spell_trigger FROM spell_linked_spell"
POSITIONS = "SELECT race, class, map, zone, position_x, position_y, position_z, orientation FROM playercreateinfo"


class Fta:
    """Read-only queries on FTA's world database. The password goes into a temp option file only."""

    def __init__(self, conf_path):
        conf = open(conf_path, encoding="utf-8", errors="replace").read()
        m = re.search(r'^\s*WorldDatabaseInfo\s*=\s*"([^"]*)"', conf, re.M)
        if not m:
            raise SystemExit("no WorldDatabaseInfo in " + conf_path)
        self.host, self.port, self.user, self.pw, self.db = (m.group(1).split(";") + [""] * 5)[:5]
        exe = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(conf_path))), "mysql", "bin", "mysql.exe")
        self.exe = exe if os.path.exists(exe) else "mysql"

    def rows(self, sql):
        fd, opt = tempfile.mkstemp(suffix=".cnf")
        with os.fdopen(fd, "w") as f:
            f.write(f"[client]\nhost={self.host}\nport={self.port}\nuser={self.user}\npassword={self.pw}\n")
        try:
            r = subprocess.run([self.exe, f"--defaults-extra-file={opt}", "--batch", "--skip-column-names",
                                "--default-character-set=utf8mb4", self.db, "-e", sql],
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
        finally:
            os.remove(opt)
        if r.returncode:
            raise SystemExit("query failed: %s\n%s" % (sql, r.stderr))
        return [line.split("\t") for line in r.stdout.splitlines()]


def read_remap(path):
    if not os.path.exists(path):
        return {}
    text = open(path, encoding="utf-8", newline="\n").read()
    # names can hold line breaks, so read only lines that start with two numbers
    return {int(a): int(b) for a, b in re.findall(r"^(\d+)\t(\d+)\t", text, re.M)}


def sql_value(v):
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return str(int(v))
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return repr(v)
    if v.startswith("0x") and re.fullmatch(r"0x[0-9A-Fa-f]+", v):
        return v
    v = v.replace("\\", "\\\\").replace("'", "\\'").replace("\0", "\\0").replace("\n", "\\n").replace("\r", "\\r")
    return "'" + v + "'"


class Out:
    def __init__(self):
        self.parts = []
        self.counts = Counter()

    def table(self, name, cols, rows, delete_where):
        if not rows:
            return
        self.counts[name] += len(rows)
        self.parts.append(f"-- {name}: {len(rows)} rows\nDELETE FROM `{name}` WHERE {delete_where};\n")
        head = f"INSERT INTO `{name}` (" + ", ".join(f"`{c}`" for c in cols) + ") VALUES\n"
        for i in range(0, len(rows), 500):
            chunk = rows[i:i + 500]
            self.parts.append(head + ",\n".join("(" + ", ".join(sql_value(v) for v in r) + ")" for r in chunk) + ";\n")
        self.parts.append("\n")


def in_list(col, values):
    values = sorted(set(values))
    return f"`{col}` IN (" + ", ".join(str(v) for v in values) + ")"


def main():
    if len(sys.argv) not in (8, 9):
        print(__doc__)
        return 2
    dump, merge_out, fta_dbc_dir, code_ids_file, scripts_file, conf, out_dir = sys.argv[1:8]
    starter_items = set()
    proficiency_spells, proficiency_skills = set(), set()
    if len(sys.argv) == 9:
        text = open(sys.argv[8], encoding="utf-8").read()
        defs = text[text.index("ProficiencyDefinitions ="):]
        defs = defs[:defs.index("}};")]
        for spell, skill in re.findall(r"\{(\d+), (\d+), (?:true|false)\}", defs):
            proficiency_spells.add(int(spell))
            proficiency_skills.add(int(skill))
        text = text[text.index("LiveStarterItems ="):]
        starter_items = {int(m) for m in re.findall(r"\{\d+, (\d+), 255, \d+, \d+\}", text)}
    os.makedirs(out_dir, exist_ok=True)
    report = defaultdict(list)

    def note(section, text):
        report[section].append(text)

    # FTA baseline: the keys FTA had before any import.
    base_path = os.path.join(out_dir, "fta_baseline.json")
    fta = Fta(conf)
    if os.path.exists(base_path):
        base = json.load(open(base_path, encoding="utf-8"))
        print("using", base_path)
    else:
        base = {k: [r[0] for r in fta.rows(sql)] for k, sql in BASELINE.items()}
        base["positions"] = fta.rows(POSITIONS)
        json.dump(base, open(base_path, "w", encoding="utf-8"))
        print("wrote", base_path)
    for k, sql in BASELINE.items():  # keys added to this file after a baseline was written
        if k not in base:
            base[k] = [r[0] for r in fta.rows(sql)]
            if k != "item_template_columns":
                print("warning: %s read from the live database; rows of an earlier import count as FTA's" % k)
    as_int = lambda k: {int(x) for x in base[k]}
    fta_spell_dbc = as_int("spell_dbc")
    fta_items = as_int("item_template")
    fta_creatures = as_int("creature_template")
    allowed_scripts = set(base["creature_scripts"]) | set(base["spell_scripts_names"])
    allowed_scripts |= {l.strip() for l in open(scripts_file, encoding="utf-8") if l.strip()}

    # DBC side.
    merged_dbc = os.path.join(merge_out, "dbc")
    names = """Spell SpellShapeshiftForm OverrideSpellData SpellDifficulty SkillLineAbility SkillRaceClassInfo
    TalentTab Talent CreatureDisplayInfo""".split()
    dbc = {n: Table(merged_dbc, n) for n in names}
    fta_spell = set(Table(fta_dbc_dir, "Spell").ids())
    fta_forms = set(Table(fta_dbc_dir, "SpellShapeshiftForm").ids())
    code_ids = {int(x) for x in open(code_ids_file).read().split() if x.isdigit()}
    cls, form_ids = class_spells(dbc, code_ids)
    merged_spell = set(dbc["Spell"].ids())
    merged_display = set(dbc["CreatureDisplayInfo"].ids())
    remap_dir = os.path.join(merge_out, "remap")
    spell_remap = read_remap(os.path.join(remap_dir, "Spell.tsv"))
    display_remap = read_remap(os.path.join(remap_dir, "CreatureDisplayInfo.tsv"))
    form_remap = read_remap(os.path.join(remap_dir, "SpellShapeshiftForm.tsv"))
    skill_remap = read_remap(os.path.join(remap_dir, "SkillLine.tsv"))
    look_path = os.path.join(remap_dir, "ItemDisplayInfo.tsv")  # written by itempatch.py
    look_remap = read_remap(look_path) if os.path.exists(look_path) else {}
    # New class spells: the class set minus FTA's own (Spell.dbc rows FTA kept, and its spell_dbc table).
    new_spell_targets = {spell_remap.get(c, c) for c in spell_remap} | (merged_spell - fta_spell)
    class_new = {s for s in cls if s in new_spell_targets and s not in fta_spell_dbc}
    print("class spells %d, of them new from CoA %d" % (len(cls), len(class_new)))
    unresolved = Counter()

    def S(x, where, quiet=False):
        """A CoA spell ID as it is after the merge."""
        if not x:
            return x
        sign = -1 if x < 0 else 1
        a = abs(x)
        if a in spell_remap:
            return sign * spell_remap[a]
        if not quiet and a not in merged_spell and a not in fta_spell_dbc:
            unresolved[where] += 1
            note("spells that exist nowhere on FTA (kept as they are)", f"{where}: {a}")
        return x

    def D(x, where):
        if not x:
            return x
        if x in display_remap:
            return display_remap[x]
        if x not in merged_display:
            note("creature displays missing from the merged CreatureDisplayInfo", f"{where}: {x}")
        return x

    print("reading the CoA dump")
    data = sqldump.load(dump, "acore_world", COA_TABLES, {"item_template": starter_items})

    def rows_of(t):
        cols, rows = data[t]
        return cols, [dict(zip(cols, r)) for r in rows]

    out = Out()

    # Character creation.
    fta_races = defaultdict(dict)
    for race, klass, *pos in base["positions"]:
        fta_races[int(race)][int(klass)] = pos
    had = as_int("playercreateinfo_classes") & set(COA_CLASSES)
    if had:
        note("classes FTA already has rows for (left alone)", str(sorted(had)))
    cols, rows = rows_of("playercreateinfo")
    keep = []
    for r in rows:
        race, klass = r["race"], r["class"]
        if klass not in COA_CLASSES or klass in had:
            continue
        if race not in fta_races:
            note("playercreateinfo: races FTA has no start position for", f"race {race} class {klass}")
            continue
        own = fta_races[race]
        pos = own.get(1) or own[min(own)]
        r.update(zip(["map", "zone", "position_x", "position_y", "position_z", "orientation"],
                     [int(pos[0]), int(pos[1])] + [float(p) for p in pos[2:]]))
        keep.append([r[c] for c in cols])
    races_with_rows = {r[0] for r in keep}
    # FTA's own races: every CoA class, at the race's own start position.
    template = {}
    for r in keep:
        template.setdefault(r[cols.index("class")], r)
    for race in NEW_RACES:
        if race not in fta_races:
            note("FTA races that get no CoA class (FTA has no start position for them)", str(race))
            continue
        if race in races_with_rows:
            continue  # CoA has rows for it (a race both games have)
        own = fta_races[race]
        pos = own.get(1) or own[min(own)]
        for klass, trow in sorted(template.items()):
            r = dict(zip(cols, trow))
            r["race"] = race
            r.update(zip(["map", "zone", "position_x", "position_y", "position_z", "orientation"],
                         [int(pos[0]), int(pos[1])] + [float(p) for p in pos[2:]]))
            keep.append([r[c] for c in cols])
    out.table("playercreateinfo", cols, keep, "`class` BETWEEN 12 AND 32")
    coa_races = races_with_rows
    races_with_rows = {r[0] for r in keep}
    for race in sorted(fta_races):
        if race not in races_with_rows:
            note("FTA races that get no CoA class", str(race))

    cols, rows = rows_of("playercreateinfo_action")
    keep = []
    for r in rows:
        if r["class"] not in COA_CLASSES or r["class"] in had or r["race"] not in races_with_rows:
            continue
        if r["type"] == 0:
            r["action"] = S(r["action"], "playercreateinfo_action")
        elif r["type"] == 128 and r["action"] not in fta_items:
            note("action bar items FTA does not have (left out)", f"race {r['race']} class {r['class']}: {r['action']}")
            continue
        keep.append([r[c] for c in cols])
    # FTA's own races: the buttons a class has for every CoA race (so no racial ability).
    assert cols[:3] == ["race", "class", "button"], cols
    per_class = defaultdict(lambda: defaultdict(set))
    for row in keep:
        r = dict(zip(cols, row))
        per_class[r["class"]][r["race"]].add(tuple(row[cols.index("button"):]))
    added = 0
    for klass, by_race in sorted(per_class.items()):
        sets = [by_race[x] for x in coa_races if x in by_race]
        common = set.intersection(*sets) if sets else set()
        for race in NEW_RACES:
            if race in races_with_rows and race not in coa_races:
                for rest in sorted(common):
                    keep.append([race, klass] + list(rest))
                    added += 1
    note("playercreateinfo_action", f"{added} buttons for FTA's own races (class buttons common to all CoA races)")
    out.table("playercreateinfo_action", cols, keep, "`class` BETWEEN 12 AND 32")

    cols, rows = rows_of("playercreateinfo_spell_custom")
    keep = []
    for r in rows:
        m = r["classmask"]
        if not m & COA_MASK:
            continue
        if m & FTA_MASK:
            note("playercreateinfo_spell_custom rows shared with FTA classes (left out)", f"{m} {r['Spell']}")
            continue
        r["Spell"] = S(r["Spell"], "playercreateinfo_spell_custom")
        keep.append([r[c] for c in cols])
    # FTA's own races: FTA's race-wide starting spells (languages, racials) for the CoA classes too.
    keys = {(r[cols.index("racemask")], r[cols.index("classmask")], r[cols.index("Spell")]) for r in keep}
    fta_custom = fta.rows("SELECT racemask, classmask, Spell FROM playercreateinfo_spell_custom "
                          f"WHERE racemask <> 0 AND (racemask & {NEW_RACE_MASK}) <> 0 AND (classmask & {COA_MASK}) = 0 "
                          f"AND (classmask & {ALL_STOCK_BUT_DK}) = {ALL_STOCK_BUT_DK}")
    added = 0
    for racemask, _, spell in fta_custom:
        spell = int(spell)
        if spell in proficiency_spells:
            continue
        key = (int(racemask) & NEW_RACE_MASK, COA_MASK, spell)
        if key in keys:
            continue
        keys.add(key)
        r = dict.fromkeys(cols, None)
        r.update(racemask=key[0], classmask=COA_MASK, Spell=spell)
        if "Note" in r:
            r["Note"] = "mod-coa-classes: FTA race-wide spell for the CoA classes"
        keep.append([r[c] for c in cols])
        added += 1
    note("playercreateinfo_spell_custom", f"{added} race-wide spells of FTA's own races for the CoA classes")
    out.table("playercreateinfo_spell_custom", cols, keep,
              f"(`classmask` & {COA_MASK}) <> 0 AND (`classmask` & {FTA_MASK}) = 0")

    # FTA's own races: FTA's race-wide starting skills (languages, racials, riding) for the CoA classes.
    skill_cols = ["raceMask", "classMask", "skill", "rank", "comment"]
    fta_skills = fta.rows("SELECT raceMask, classMask, skill, `rank`, comment FROM playercreateinfo_skills "
                          f"WHERE raceMask <> 0 AND (raceMask & {NEW_RACE_MASK}) <> 0 AND (classMask & {COA_MASK}) = 0 "
                          f"AND (classMask & {ALL_STOCK_BUT_DK}) = {ALL_STOCK_BUT_DK}")
    keep, keys = [], set()
    for racemask, _, skill, rank, comment in fta_skills:
        skill = int(skill)
        key = (int(racemask) & NEW_RACE_MASK, skill)
        if skill in proficiency_skills or key in keys:
            continue
        keys.add(key)
        keep.append([key[0], COA_MASK, skill, int(rank), "mod-coa-classes: " + comment[:200]])
    out.table("playercreateinfo_skills", skill_cols, keep, f"`classMask` = {COA_MASK}")

    cols, rows = rows_of("player_class_stats")
    had_stats = as_int("player_class_stats") & set(COA_CLASSES)
    keep = [[r[c] for c in cols] for r in rows if r["Class"] in COA_CLASSES and r["Class"] not in had_stats]
    out.table("player_class_stats", cols, keep, "`Class` BETWEEN 12 AND 32")

    # Class trainer lists.
    fta_trainers = as_int("trainer")
    cols, rows = rows_of("trainer")
    trainers = []
    keep = []
    for r in rows:
        if r["Id"] in TRAINER_IDS and r["Type"] == 0 and r["Requirement"] in COA_CLASSES:
            if r["Id"] in fta_trainers:
                note("trainer IDs FTA already uses (left out)", str(r["Id"]))
                continue
            trainers.append(r["Id"])
            keep.append([r[c] for c in cols])
    if trainers:
        out.table("trainer", cols, keep, in_list("Id", trainers))
        cols, rows = rows_of("trainer_spell")
        keep = []
        for r in rows:
            if r["TrainerId"] not in trainers:
                continue
            r["SpellId"] = S(r["SpellId"], "trainer_spell")
            for c in ("ReqAbility1", "ReqAbility2", "ReqAbility3"):
                r[c] = S(r[c], "trainer_spell")
            r["ReqSkillLine"] = skill_remap.get(r["ReqSkillLine"], r["ReqSkillLine"])
            keep.append([r[c] for c in cols])
        out.table("trainer_spell", cols, keep, in_list("TrainerId", trainers))
        cols, rows = rows_of("trainer_locale")
        keep = [[r[c] for c in cols] for r in rows if r["Id"] in trainers]
        out.table("trainer_locale", cols, keep, in_list("Id", trainers))

    # Spell rows of the new class spells.
    fta_groups = as_int("spell_group")
    fta_stack = {tuple(map(int, x.split(":"))) for x in base["spell_group_stack_rules"]}
    coa_stack = {r["group_id"]: r for r in rows_of("spell_group_stack_rules")[1]}
    new_groups = set()
    family = {}
    spell_tbl = dbc["Spell"]
    for t, (key, others) in SPELL_TABLES.items():
        cols, rows = rows_of(t)
        fta_keys = as_int("key:" + t)
        keep, keys = [], []
        for r in rows:
            k = r[key]
            if t == "spell_group" and k < 0:
                continue
            mk = abs(S(k, t, quiet=True)) if k else 0
            if mk not in class_new:
                continue
            if t == "spell_ranks":
                # a chain is FTA's when FTA has any of its ranks
                if abs(S(r["spell_id"], t)) in fta_keys or mk in fta_keys:
                    continue
            elif mk in fta_keys:
                note(f"{t}: keys FTA already has (FTA's rows kept)", str(mk))
                continue
            if t == "spell_area":
                fam = spell_tbl.get(mk, 208)
                if not 18 <= fam <= 38:
                    note("spell_area rows for spells outside the class families (left out)", f"{mk} area {r['area']}")
                    continue
            if t == "spell_script_names" and r["ScriptName"] not in allowed_scripts:
                note("spell scripts neither the module nor FTA has (left out)", f"{mk} {r['ScriptName']}")
                continue
            if t == "spell_group":
                g = r["id"]
                if g not in fta_groups:
                    new_groups.add(g)
                elif g in coa_stack and (g, coa_stack[g]["stack_rule"]) not in fta_stack:
                    note("spell_group: FTA group with another stack rule (CoA spell joins FTA's group)", f"{mk} group {g}")
            if t == "spell_scripts" and r["command"] in (14, 15):
                r["datalong"] = S(r["datalong"], t)
            r[key] = S(k, t)
            for c in others:
                r[c] = S(r[c], t)
            keys.append(abs(r[key]) if t != "spell_ranks" else r["spell_id"])
            keep.append([r[c] for c in cols])
        if not keep:
            continue
        if t in ("spell_proc", "spell_script_names", "spell_linked_spell"):
            where = f"ABS(`{key}`) IN (" + ", ".join(str(v) for v in sorted(set(keys))) + ")"
        elif t == "spell_ranks":
            where = in_list("spell_id", keys)
        else:
            where = in_list(key, keys)
        out.table(t, cols, keep, where)
    if new_groups:
        cols, rows = rows_of("spell_group_stack_rules")
        keep = [[r[c] for c in cols] for r in rows if r["group_id"] in new_groups]
        out.table("spell_group_stack_rules", cols, keep, in_list("group_id", new_groups))

    # Conditions on the new class spells.
    fta_cond = set(base["conditions"])
    cols, rows = rows_of("conditions")
    keep, by_type = [], defaultdict(set)
    for r in rows:
        st = r["SourceTypeOrReferenceId"]
        if st not in (13, 17, 18, 24):
            continue
        e = S(r["SourceEntry"], "conditions", quiet=True)
        if abs(e) not in class_new or f"{st}:{e}" in fta_cond:
            continue
        r["SourceEntry"] = e
        if r["ConditionTypeOrReference"] in (1, 25):  # AURA, SPELL
            r["ConditionValue1"] = S(r["ConditionValue1"], "conditions")
        by_type[st].add(e)
        keep.append([r[c] for c in cols])
    if keep:
        where = " OR ".join(f"(`SourceTypeOrReferenceId` = {st} AND {in_list('SourceEntry', es)})"
                            for st, es in sorted(by_type.items()))
        out.table("conditions", cols, keep, where)

    # Shapeshift form models of new class forms.
    fta_ss = as_int("player_shapeshift_model")
    new_forms = {f for f in form_ids if f not in fta_forms}
    cols, rows = rows_of("player_shapeshift_model")
    keep, keys = [], set()
    for r in rows:
        f = form_remap.get(r["ShapeshiftID"], r["ShapeshiftID"])
        if r["ShapeshiftID"] in form_remap or r["ShapeshiftID"] not in fta_forms:
            if f in new_forms and f not in fta_ss:
                r["ShapeshiftID"] = f
                r["ModelID"] = D(r["ModelID"], "player_shapeshift_model")
                keys.add(f)
                keep.append([r[c] for c in cols])
    out.table("player_shapeshift_model", cols, keep, in_list("ShapeshiftID", keys))

    # Creatures.
    entries = set()
    for key in cls:
        for i in range(3):
            et, aura, misc = spell_tbl.get(key, 71 + i), spell_tbl.get(key, 95 + i), spell_tbl.get(key, 110 + i)
            if misc and (et in SUMMON_EFFECTS or aura in CREATURE_AURAS):
                entries.add(misc)
    coa_ct_cols, coa_ct = rows_of("creature_template")
    coa_ct = {r["entry"]: r for r in coa_ct}
    entries |= {e for e in code_ids if e >= LOW_ENTRY and e in coa_ct and e not in cls}
    clash = sorted(e for e in entries if e in fta_creatures)
    entries = {e for e in entries if e in coa_ct and e not in fta_creatures}
    if clash:
        note("creature entries FTA already has (FTA's creature kept)", " ".join(map(str, clash)))
    keep = []
    for e in sorted(entries):
        r = dict(coa_ct[e])
        for c in ("difficulty_entry_1", "difficulty_entry_2", "difficulty_entry_3", "KillCredit1", "KillCredit2"):
            if r[c] and r[c] not in entries and r[c] not in fta_creatures:
                r[c] = 0
        for c in ("lootid", "pickpocketloot", "skinloot"):
            r[c] = 0  # loot of CoA's world is not imported
        if r["ScriptName"] and r["ScriptName"] not in allowed_scripts:
            note("creature scripts neither the module nor FTA has (cleared)", f"{e} {r['name']}: {r['ScriptName']}")
            r["ScriptName"] = ""
        keep.append([r[c] for c in coa_ct_cols])
    out.table("creature_template", coa_ct_cols, keep, in_list("entry", entries))

    def by_entry(t, col, fix=None):
        cols, rows = rows_of(t)
        keep = []
        for r in rows:
            if r[col] in entries:
                if fix:
                    fix(r)
                keep.append([r[c] for c in cols])
        out.table(t, cols, keep, in_list(col, {k[cols.index(col)] for k in keep}))

    def fix_model(r):
        r["CreatureDisplayID"] = D(r["CreatureDisplayID"], f"creature {r['CreatureID']}")

    def fix_addon(r):
        r["mount"] = D(r["mount"], f"creature {r['entry']} mount")
        r["path_id"] = 0
        if r["auras"]:
            r["auras"] = " ".join(str(S(int(a), "creature_template_addon")) for a in r["auras"].split() if a.isdigit())

    def fix_spell(r):
        r["Spell"] = S(r["Spell"], "creature_template_spell")

    def fix_equip(r):
        for c in ("ItemID1", "ItemID2", "ItemID3"):
            if r[c] and r[c] not in fta_items:
                note("creature equipment items FTA does not have (cleared)", f"{r['CreatureID']}: {r[c]}")
                r[c] = 0

    def fix_click(r):
        r["spell_id"] = S(r["spell_id"], "npc_spellclick_spells")

    by_entry("creature_template_model", "CreatureID", fix_model)
    by_entry("creature_template_addon", "entry", fix_addon)
    by_entry("creature_template_movement", "CreatureId")
    by_entry("creature_template_resistance", "CreatureID")
    by_entry("creature_template_spell", "CreatureID", fix_spell)
    by_entry("creature_equip_template", "CreatureID", fix_equip)
    by_entry("npc_spellclick_spells", "npc_entry", fix_click)
    by_entry("pet_levelstats", "creature_entry")

    cols, rows = rows_of("smart_scripts")
    keep = []
    for r in rows:
        if r["source_type"] != 0 or r["entryorguid"] not in entries:
            continue
        if r["event_type"] in (8, 23, 24):  # SPELLHIT, HAS_AURA, TARGET_BUFFED
            r["event_param1"] = S(r["event_param1"], "smart_scripts")
        if r["action_type"] in (11, 28, 75, 85, 86):  # CAST, REMOVEAURAS, ADD_AURA, SELF_CAST, CROSS_CAST
            r["action_param1"] = S(r["action_param1"], "smart_scripts")
        if r["action_type"] == 1:
            note("smart_scripts that talk (creature_text is not imported)", f"{r['entryorguid']}")
        if r["action_type"] == 12 and r["action_param1"] not in entries and r["action_param1"] not in fta_creatures:
            note("smart_scripts summoning creatures neither side has", f"{r['entryorguid']} -> {r['action_param1']}")
        keep.append([r[c] for c in cols])
    out.table("smart_scripts", cols, keep,
              "`source_type` = 0 AND " + in_list("entryorguid", {k[0] for k in keep}) if keep else "0")

    # Items: the starter gear FTA does not have.
    cols, rows = rows_of("item_template")
    fta_cols = base["item_template_columns"]
    dropped = [c for c in cols if c not in fta_cols]
    if dropped:
        note("item_template columns FTA does not have (left out)", " ".join(dropped))
    keep_cols = [c for c in cols if c in fta_cols]
    found = {r["entry"] for r in rows}
    for e in sorted(starter_items - found):
        note("starter items missing from the CoA dump", str(e))
    keep = []
    for r in sorted(rows, key=lambda r: r["entry"]):
        if r["entry"] in fta_items:
            continue
        for i in range(1, 6):
            r["spellid_%d" % i] = S(r["spellid_%d" % i], "item_template")
        r["requiredspell"] = S(r["requiredspell"], "item_template")
        r["RequiredSkill"] = skill_remap.get(r["RequiredSkill"], r["RequiredSkill"])
        r["displayid"] = look_remap.get(r["displayid"], r["displayid"])
        if r["ScriptName"] and r["ScriptName"] not in allowed_scripts:
            note("item scripts neither the module nor FTA has (cleared)", f"{r['entry']} {r['name']}: {r['ScriptName']}")
            r["ScriptName"] = ""
        keep.append([r[c] for c in keep_cols])
    out.table("item_template", keep_cols, keep, in_list("entry", {k[0] for k in keep}) if keep else "0")

    for t in ("spell_proc_event", "spell_enchant_proc_data"):
        cols, rows = rows_of(t)
        n = sum(1 for r in rows if abs(S(r["entry"], t, quiet=True)) in class_new)
        if n:
            note("tables FTA's core does not read the same way (left out)", f"{t}: {n} rows")

    for where, n in unresolved.items():
        note("spells that exist nowhere on FTA: counts", f"{where}: {n}")

    sql_path = os.path.join(out_dir, "coa_world_import.sql")
    with open(sql_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("-- CoA classes (12-32) for From The Ashes, written by worldimport.py. Replaces only its own rows.\n")
        f.write("SET NAMES utf8mb4;\n")
        # CoA's pet families (CreatureFamily.dbc) go past 255; FTA's column is a signed tinyint. The FTA core
        # reads it as 16 bits from the commit that added this; an older worldserver still reads FTA's own
        # creatures right (all below 128). Outside the transaction: MySQL commits a schema change at once.
        f.write("ALTER TABLE `creature_template` MODIFY `family` smallint unsigned NOT NULL DEFAULT '0';\n")
        f.write("START TRANSACTION;\n\n")
        f.writelines(out.parts)
        f.write("COMMIT;\n")
    with open(os.path.join(out_dir, "report.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("Rows written per table:\n")
        for t, n in sorted(out.counts.items()):
            f.write(f"  {t}: {n}\n")
        for section, lines in report.items():
            f.write(f"\n{section} ({len(lines)}):\n")
            for line in sorted(set(lines))[:400]:
                f.write("  " + line + "\n")
            if len(set(lines)) > 400:
                f.write(f"  ... and {len(set(lines)) - 400} more\n")
    for t, n in sorted(out.counts.items()):
        print(f"{t}: {n}")
    print("wrote", sql_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
