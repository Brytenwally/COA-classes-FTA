"""Builds the client art patch for the CoA classes (12-32).

    python artpatch.py <merge out folder> <code_ids.txt> <FTA client Data> <CoA client Data> <out.mpq>
                       [--summons <summon_displays.tsv>] [--entries-out <file>]

It packs only what the classes use, never art for the rest of CoA:

* their spells: spells of the CoA class families (18-38), spells the classes learn (SkillLineAbility and
  SkillRaceClassInfo of classes 12-32, their talents) and CoA spells the module code names, then every
  spell those trigger, apply or put on a form's action bar;
* the icons and visuals of those spells: SpellVisual, its kits and their attached models, the effect
  models, and the sounds of all of these (SoundEntries);
* the models of the classes' shapeshift forms (SpellShapeshiftForm displays) and of their pets and
  summons (--summons: the merged CreatureDisplayInfo IDs of the creatures, with their entries), with the
  creatures' sounds.

Each model brings its .skin views, external .anim sequences, textures and particle models. A file the FTA
client already has is left alone (FTA's copy wins); the rest comes from the CoA archive with the highest
priority.

--entries-out writes the creature entries the class spells summon, turn into or ride (one per line), to
look up their displays in CoA's world database.

Next to the patch it writes <out>.files.tsv (each packed file and its CoA archive) and <out>.missing.txt
(files neither client has, and what asked for them).
"""

import os
import struct
import sys
from collections import Counter

from mpqlib import MpqReader, MpqWriter

CUSTOM_CLASS_BITS = 0xFFFFF800
SUMMON_EFFECTS = {28, 56}       # SUMMON, SUMMON_PET: MiscValue is a creature entry
CREATURE_AURAS = {56, 78}       # TRANSFORM, MOUNTED: MiscValue is a creature entry
SHAPESHIFT_AURA = 36            # MiscValue is a SpellShapeshiftForm


class Table:
    """Reads columns of a WDBC file on demand (Spell.dbc is too large to decode whole)."""

    def __init__(self, folder, name):
        self.data = open(os.path.join(folder, name + ".dbc"), "rb").read()
        _, self.count, self.fields, self.size, _ = struct.unpack_from("<4s4I", self.data)
        self.strings = 20 + self.count * self.size
        self.at = {}
        for i in range(self.count):
            self.at[struct.unpack_from("<I", self.data, 20 + i * self.size)[0]] = 20 + i * self.size

    def ids(self):
        return self.at.keys()

    def get(self, key, column):
        return struct.unpack_from("<I", self.data, self.at[key] + column * 4)[0]

    def text(self, key, column):
        start = self.strings + self.get(key, column)
        return self.data[start:self.data.index(b"\0", start)].decode("latin-1")

    def where(self, column, values):
        return [k for k in self.at if self.get(k, column) in values]


def normal(path):
    path = path.replace("/", "\\").strip()
    base, ext = os.path.splitext(path)
    if ext.lower() in (".mdx", ".mdl"):
        return base + ".m2"
    return path


FTA_NEW_RACE_MASK = 0x3E12100  # races 9, 14, 17, 22-26 (dbcmerge.NEW_RACES)


def class_spells(dbc, code_ids):
    spell = dbc["Spell"]
    seeds = {k for k in spell.ids() if 18 <= spell.get(k, 208) <= 38}
    seeds |= {k for k in code_ids if k >= 100000 and k in spell.at}  # as the merge: CoA spells only

    sla, srci = dbc["SkillLineAbility"], dbc["SkillRaceClassInfo"]
    # Rows dbcmerge.py adds so FTA's own races reach their skills (only those races) are not class lines.
    fta_races_only = lambda k: not srci.get(k, 2) & ~FTA_NEW_RACE_MASK
    skills = {srci.get(k, 1) for k in srci.ids() if srci.get(k, 3) & CUSTOM_CLASS_BITS and not fta_races_only(k)}
    for k in sla.ids():
        races = sla.get(k, 3)
        if races and not races & ~FTA_NEW_RACE_MASK:
            continue  # a copy dbcmerge.py made of FTA's row for its own races
        if sla.get(k, 4) & CUSTOM_CLASS_BITS or (sla.get(k, 4) == 0 and sla.get(k, 1) in skills):
            seeds.update(sla.get(k, c) for c in (2, 8))

    tabs = {k for k in dbc["TalentTab"].ids() if dbc["TalentTab"].get(k, 20) & CUSTOM_CLASS_BITS}
    talent = dbc["Talent"]
    for k in talent.where(1, tabs):
        seeds.update(talent.get(k, c) for c in range(4, 13))

    forms, overrides, difficulty = dbc["SpellShapeshiftForm"], dbc["OverrideSpellData"], dbc["SpellDifficulty"]
    found, queue, form_ids = set(), [s for s in seeds if s in spell.at], set()
    while queue:
        key = queue.pop()
        if key in found:
            continue
        found.add(key)
        linked = [spell.get(key, c) for c in (24, 25, 26, 27, 116, 117, 118)]
        for i in range(3):
            aura, misc = spell.get(key, 95 + i), spell.get(key, 110 + i)
            if aura == SHAPESHIFT_AURA and misc in forms.at:
                form_ids.add(misc)
                linked += [forms.get(misc, c) for c in range(27, 35)]
            if aura == 293 and misc in overrides.at:
                linked += [overrides.get(misc, c) for c in range(1, 11)]
        diff = spell.get(key, 233)
        if diff in difficulty.at:
            linked += [difficulty.get(diff, c) for c in range(1, 5)]
        queue += [s for s in linked if s and s in spell.at and s not in found]
    return found, form_ids


def class_needs(dbc, spells, form_ids, summon_displays):
    """(file path, asked for by) of everything the class spells, forms and summons show or play."""
    spell, icon = dbc["Spell"], dbc["SpellIcon"]
    visual, kit, effect = dbc["SpellVisual"], dbc["SpellVisualKit"], dbc["SpellVisualEffectName"]
    attach, sound = dbc["SpellVisualKitModelAttach"], dbc["SoundEntries"]
    forms, display, model = dbc["SpellShapeshiftForm"], dbc["CreatureDisplayInfo"], dbc["CreatureModelData"]
    creature_sound, npc_sound = dbc["CreatureSoundData"], dbc["NPCSounds"]
    extra = dbc["CreatureDisplayInfoExtra"]

    files = []
    sounds = {}
    effects = {}

    def add_sound(key, asker):
        if key and key in sound.at and key not in sounds:
            sounds[key] = asker

    attached = {}
    for k in attach.ids():
        attached.setdefault(attach.get(k, 1), []).append(attach.get(k, 2))

    entries = set()
    visuals = {}
    for key in sorted(spells):
        for c in (133, 134):
            if spell.get(key, c) in icon.at:
                files.append((normal(icon.text(spell.get(key, c), 1)) + ".blp", "Spell %d icon" % key))
        for c in (131, 132):
            if spell.get(key, c) in visual.at:
                visuals.setdefault(spell.get(key, c), key)
        for i in range(3):
            effect_type, aura, misc = spell.get(key, 71 + i), spell.get(key, 95 + i), spell.get(key, 110 + i)
            if misc and (effect_type in SUMMON_EFFECTS or aura in CREATURE_AURAS):
                entries.add(misc)

    kits = {}
    for key, asker in visuals.items():
        why = "Spell %d visual %d" % (asker, key)
        for c in (1, 2, 3, 4, 5, 6, 14, 15, 22, 23, 24, 25):
            if visual.get(key, c) in kit.at:
                kits.setdefault(visual.get(key, c), why)
        if visual.get(key, 8) in effect.at:
            effects.setdefault(visual.get(key, 8), why)
        add_sound(visual.get(key, 11), why)
        add_sound(visual.get(key, 12), why)
    for key, why in kits.items():
        for c in range(3, 15):
            if kit.get(key, c) in effect.at:
                effects.setdefault(kit.get(key, c), why)
        for name in attached.get(key, []):
            if name in effect.at:
                effects.setdefault(name, why)
        add_sound(kit.get(key, 15), why)
    for key, why in effects.items():
        path = effect.text(key, 2)
        if path:
            files.append((normal(path), why))

    displays = {}
    for key in form_ids:
        for c in range(23, 27):
            if forms.get(key, c) in display.at:
                displays.setdefault(forms.get(key, c), "SpellShapeshiftForm %d" % key)
    for key, why in summon_displays.items():
        if key in display.at:
            displays.setdefault(key, why)

    creature_sounds = {}
    npc_sounds = {}
    for key, why in sorted(displays.items()):
        why = "%s display %d" % (why, key)
        model_id = display.get(key, 1)
        if model_id in model.at:
            path = normal(model.text(model_id, 2))
            files.append((path, why))
            folder = os.path.dirname(path)
            for c in (6, 7, 8):
                texture = display.text(key, c)
                if texture:
                    files.append((os.path.join(folder, texture) + ".blp", why))
            creature_sounds.setdefault(model.get(model_id, 13), why)
        extra_id = display.get(key, 3)
        if extra_id in extra.at and extra.text(extra_id, 20):
            # humanoid NPC look: its face, skin and gear are baked into one texture
            files.append(("Textures\\BakedNpcTextures\\" + extra.text(extra_id, 20), why))
        creature_sounds.setdefault(display.get(key, 2), why)
        npc_sounds.setdefault(display.get(key, 12), why)
    seen = set()
    while creature_sounds:
        key, why = creature_sounds.popitem()
        if not key or key not in creature_sound.at or key in seen:
            continue
        seen.add(key)
        for c in (*range(1, 23), 24, *range(26, 31), *range(33, 37)):
            add_sound(creature_sound.get(key, c), why)
        npc_sounds.setdefault(creature_sound.get(key, 23), why)
        creature_sounds.setdefault(creature_sound.get(key, 37), why)
    for key, why in npc_sounds.items():
        if key in npc_sound.at:
            for c in range(1, 5):
                add_sound(npc_sound.get(key, c), why)

    for key, why in sounds.items():
        folder = sound.text(key, 23)
        for c in range(3, 13):
            name = sound.text(key, c)
            if name:
                files.append((normal(os.path.join(folder, name) if folder else name), "%s sound %d" % (why, key)))
    return files, entries, displays


def open_archives(data_dir):
    """The client's archives, lowest priority first."""
    found = []
    for root, _, names in os.walk(data_dir):
        for name in names:
            if not name.lower().endswith(".mpq"):
                continue
            path = os.path.join(root, name)
            relative = os.path.relpath(path, data_dir)
            lower = name.lower()
            depth = relative.count(os.sep)
            locale = depth == 1 and os.path.basename(root).lower() in ("enus", "engb")
            if not lower.startswith("patch"):
                rank = 0
            elif locale:
                rank = 1
            elif depth == 0:
                rank = 2
            else:
                rank = 3  # a realm folder such as area-52 goes over the rest
            # Compare without ".mpq": patch-enUS < patch-enUS-2 < patch-enUS-3 (with it, "." sorts after "-").
            key = (rank, lower[:-4])
            try:
                found.append((key, relative, MpqReader(path)))
            except Exception as error:  # noqa: BLE001 - report and go on
                print("cannot open %s: %s" % (relative, error))
    found.sort(key=lambda item: item[0])
    return [(relative, reader) for _, relative, reader in found]


def m2_files(path, data):
    """Files a WotLK M2 loads besides itself. Returns (list of paths, version or None)."""
    if data[:4] != b"MD20" or len(data) < 0x130:
        return [], None
    version = struct.unpack_from("<I", data, 4)[0]

    def array(offset):
        return struct.unpack_from("<II", data, offset)

    def text(count, offset):
        return data[offset:offset + count].split(b"\0")[0].decode("latin-1")

    base = os.path.splitext(path)[0]
    out = []
    views = struct.unpack_from("<I", data, 0x44)[0]
    out += ["%s%02d.skin" % (base, i) for i in range(views)]

    count, offset = array(0x1C)  # sequences, 64 bytes each
    for i in range(count):
        entry = offset + i * 64
        anim_id, variation = struct.unpack_from("<HH", data, entry)
        flags = struct.unpack_from("<I", data, entry + 12)[0]
        if not flags & 0x20 and not flags & 0x40:
            out.append("%s%04d-%02d.anim" % (base, anim_id, variation))

    count, offset = array(0x50)  # textures, 16 bytes each
    for i in range(count):
        kind, _, name_count, name_offset = struct.unpack_from("<IIII", data, offset + i * 16)
        if kind == 0 and name_count:
            out.append(text(name_count, name_offset))

    count, offset = array(0x128)  # particle emitters, 476 bytes each
    for i in range(count):
        entry = offset + i * 476
        for field in (24, 32):
            name_count, name_offset = struct.unpack_from("<II", data, entry + field)
            if name_count:
                out.append(text(name_count, name_offset))
    return [normal(p) for p in out if p.strip()], version


def main():
    args = sys.argv[1:]
    options = {}
    for flag in ("--summons", "--entries-out"):
        if flag in args:
            at = args.index(flag)
            options[flag] = args[at + 1]
            del args[at:at + 2]
    merge_out, code_ids_file, fta_data, coa_data, out_path = args
    merged_dbc = os.path.join(merge_out, "dbc")

    names = """Spell SpellIcon SpellVisual SpellVisualKit SpellVisualEffectName SpellVisualKitModelAttach SoundEntries
    SpellShapeshiftForm OverrideSpellData SpellDifficulty SkillLineAbility SkillRaceClassInfo TalentTab Talent
    CreatureDisplayInfo CreatureModelData CreatureSoundData NPCSounds CreatureDisplayInfoExtra""".split()
    dbc = {name: Table(merged_dbc, name) for name in names}
    code_ids = {int(x) for x in open(code_ids_file).read().split() if x.isdigit()}

    summon_displays = {}
    if "--summons" in options:
        for line in open(options["--summons"], encoding="utf-8"):
            parts = line.rstrip("\n").split("\t")
            if parts and parts[0].isdigit():
                summon_displays[int(parts[0])] = "creature " + " ".join(parts[1:])

    spells, form_ids = class_spells(dbc, code_ids)
    wanted, entries, displays = class_needs(dbc, spells, form_ids, summon_displays)
    print("class spells %d, shapeshift forms %d, creature displays %d, summoned entries %d, files named %d"
          % (len(spells), len(form_ids), len(displays), len(entries), len(wanted)))
    if "--entries-out" in options:
        with open(options["--entries-out"], "w") as out:
            out.write("".join("%d\n" % e for e in sorted(entries)))

    print("opening the FTA client archives")
    fta = [reader for _, reader in open_archives(fta_data)]
    print("opening the CoA client archives")
    coa = list(reversed(open_archives(coa_data)))  # highest priority first

    writer = MpqWriter(out_path, level=6)
    done = set()
    in_fta = 0
    missing = []
    sources = Counter()
    kinds = Counter()
    versions = Counter()
    failures = []
    listing = open(out_path + ".files.tsv", "w", encoding="utf-8")
    queue = list(reversed(wanted))
    while queue:
        path, asker = queue.pop()
        key = path.upper()
        if key in done:
            continue
        done.add(key)
        if any(reader.has(path) for reader in fta):
            in_fta += 1
            continue
        source = next(((name, reader) for name, reader in coa if reader.has(path)), None)
        if source is None:
            missing.append((path, asker))
            continue
        try:
            data = source[1].read(path)
        except Exception as error:  # noqa: BLE001
            failures.append((path, source[0], str(error)))
            continue
        writer.add(path, data)
        sources[source[0]] += 1
        kinds[os.path.splitext(path)[1].lower()] += 1
        listing.write("%s\t%s\t%s\n" % (path, source[0], asker))
        if path.lower().endswith(".m2"):
            try:
                deps, version = m2_files(path, data)
            except (struct.error, ValueError) as error:
                deps, version = [], "unreadable"
                failures.append((path, source[0], "M2 not parsed: %s" % error))
            versions[version] += 1
            queue.extend((dep, path) for dep in deps)
    listing.close()
    packed = len(writer.names)
    writer.close()

    with open(out_path + ".missing.txt", "w", encoding="utf-8") as report:
        for path, asker in sorted(missing):
            report.write("%s\t%s\n" % (path, asker))

    print("wrote %s: %d files, %.0f MB" % (out_path, packed, os.path.getsize(out_path) / 1e6))
    print("by type: %s" % dict(kinds.most_common()))
    print("already in the FTA client (left alone): %d" % in_fta)
    print("in neither client: %d (see %s.missing.txt)" % (len(missing), out_path))
    print("M2 versions: %s" % dict(versions))
    print("taken from: %s" % ", ".join("%s %d" % item for item in sources.most_common()))
    if failures:
        print("could not read %d files:" % len(failures))
        for item in failures[:20]:
            print("  %s (%s): %s" % item)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
