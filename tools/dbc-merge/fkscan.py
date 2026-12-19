"""Read-only: guess which DBC columns reference which tables, from the data.

Usage: python fkscan.py DBC_DIR OUT_FILE
For every (source table, column, target table) it reports the share of non-zero values that
are IDs of the target, when that share is >= 95% over at least 3 distinct values. Small-ID
targets match many unrelated columns: the output is reviewed by hand, not used as is. This is
how the reference map in dbcmerge.py (STATIC_REFS) was checked.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(__file__))
from dbclib import Dbc  # noqa: E402

TARGETS = """Spell SpellIcon SpellVisual SpellVisualKit SpellVisualEffectName SpellMissile SpellMissileMotion
SpellChainEffects SpellDuration SpellRange SpellRadius SpellCastTimes SpellCategory SpellRuneCost SpellDifficulty
SpellFocusObject SpellItemEnchantment SummonProperties SkillLine TalentTab Talent SpellShapeshiftForm CreatureFamily
SpellDescriptionVariables PowerDisplay SpellVisualKitModelAttach SpellVisualKitAreaModel SpellItemEnchantmentCondition
CharacterAdvancement CharacterAdvancementClassTypes CharacterAdvancementTabTypes CharacterAdvancementCategories ChrSpecs
SpellRank SpellChargesCategory SpellTagTypes OverrideSpellData SpellEffectCameraShakes SpellVisualPrecastTransitions
ChrClasses SkillLineCategory TotemCategory GlyphProperties""".split()
SOURCES = TARGETS + """SkillLineAbility SkillRaceClassInfo CharacterAdvancementEssence ChrClassesRoles SpellAffect SpellAddon
SpellAlternativeCost SpellAlternativePowerType SpellActivationOverlays SpellCharges SpellCustomAttr SpellTags
ExtraActionButtons CharacterCreationClassDetails CharacterCreationPetDetails CharacterCreationShapeshiftDetails
CharacterCreationArchetypes CharacterCreationArchetypeDetails MentorSpecializations SkillRaceClassInfo_335
CharStartOutfit SpellSpellSuggestions SpellRoleSuggestions SpellStatSuggestions""".split()


def rows(d):
    if d.raw:
        n = d.rsize // 4
        return [list(struct.unpack_from("<" + "I" * n, r[0])) for r in d.records]
    return d.records


def main():
    folder, out = sys.argv[1:3]
    tables = {}
    for name in set(TARGETS + SOURCES):
        p = os.path.join(folder, name + ".dbc")
        if os.path.exists(p):
            tables[name] = rows(Dbc(p))
    ids = {t: {r[0] for r in tables[t]} for t in TARGETS if t in tables}

    with open(out, "w", encoding="utf-8") as f:
        for src in sorted(s for s in SOURCES if s in tables):
            recs = tables[src]
            if not recs:
                continue
            for c in range(1, len(recs[0])):
                vals = [r[c] for r in recs if r[c] and r[c] < 0x7FFFFFFF]
                distinct = set(vals)
                if len(distinct) < 3:
                    continue
                hits = []
                for t, s in ids.items():
                    share = sum(1 for v in vals if v in s) / len(vals)
                    if share >= 0.95:
                        hits.append(f"{t}({share:.0%})")
                if hits:
                    f.write(f"{src}[{c}] distinct={len(distinct)} max={max(distinct)}: {' '.join(hits)}\n")
    print("done")


if __name__ == "__main__":
    main()
