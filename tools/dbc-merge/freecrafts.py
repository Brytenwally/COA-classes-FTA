"""Turn the classes' crafting spells into spells that do what the crafted item did, free of cost.

Usage: python freecrafts.py IN_SPELL_DBC OUT_SPELL_DBC

CoA's Rangers, Necromancers, Witch Doctors and Stormbringers craft their waterskins, weapon coatings, keys,
reliquaries, mojos, food and drinks. FTA has none of these items (it uses some of the IDs for transmog gear), so the
core refuses the recipes. Each recipe now does the item's use effect itself: no item, no reagents, no power cost, the
item's cooldown. Run it on the server's Spell.dbc and on the client's own copy: the client checks reagents, target
and cooldown before it sends a cast, and it holds the tooltips. Running it twice changes nothing more.

The Ranger's leather curing (804790-804796) only made reagents for these recipes; coa_world_rules.sql takes it off the
trainers.
"""
import re
import struct
import sys

MIN = 60000
# recipe: (use effect of the item it made, cooldown in ms)
CRAFTS = {
    803865: (800274, 0), 803866: (802809, 0), 803867: (802601, 0), 803868: (800272, 0), 803869: (800270, 0),
    802808: (800269, MIN), 802810: (692807, MIN), 802812: (692808, MIN), 802813: (692809, MIN),
    802814: (692810, MIN), 802815: (692811, MIN), 802816: (692812, MIN), 802817: (692813, MIN),
    802811: (803648, MIN), 803673: (803648, MIN), 803674: (803648, MIN), 803675: (803648, MIN),
    804682: (807955, 60 * MIN),
    807070: (430, 0), 807071: (431, 0), 807072: (432, 0), 807073: (1133, 0), 807074: (1135, 0), 807075: (1137, 0),
    807076: (22734, 0),
    807050: (433, 0), 807051: (434, 0), 807052: (435, 0), 807053: (1127, 0), 807054: (1129, 0), 807055: (1131, 0),
    807056: (29073, 0),
    572747: (572748, 2 * MIN), 572322: (572323, 2 * MIN), 572324: (572325, 2 * MIN), 572326: (572327, 2 * MIN),
    572415: (572414, 2 * MIN), 572413: (572414, 2 * MIN),
    804763: (804762, 0), 807850: (804762, 0), 808068: (808076, 0), 808069: (808077, 0), 808070: (808078, 0),
    808071: (808079, 0), 808072: (808080, 0), 808073: (808081, 0),
}
CRAFTS.update({spell: (803767, MIN) for spell in (803766, 803768, 803769, 803770, 803771)})
CRAFTS.update({spell: (803773, MIN) for spell in (803772, 803774, 803775, 803776, 803777, 803778)})
# The weapon or the lock is picked by the player, so these become the use effect itself instead of triggering it.
COPIES = {
    807926: (807954, 0), 808027: (808029, 0), 808063: (808065, 0), 808652: (808879, 0), 808878: (808880, 0),
    804759: (807956, 0), 807958: (808030, 0), 807959: (808067, 0), 808075: (808074, 0),
}
CAMPSITE, CAMPFIRE, WELL_RESTED = 804682, 31511, 997616
NAMES = {803673: 802811, 803674: 802811, 803675: 802811}

ATTRIBUTES, TARGETS, CAST_TIME, COOLDOWN, CATEGORY_COOLDOWN, DURATION, COST, RANGE, TOOLS = 4, 16, 28, 29, 30, 40, 42, 46, 50
REAGENTS, EQUIPPED, EFFECT, EFFECTS_END, VISUAL, NAME, TEXT, COST_PCT, FAMILY, FLAGS = 52, 68, 71, 131, 131, 136, 170, 204, 208, 209
DIE, BASE, TARGET_A, TARGET_B, RADIUS, MISC, TRIGGER = 74, 80, 86, 89, 92, 110, 116
TRADE_SPELL, SITTING_AND_COMBAT = 0x20, 0x18000000
CREATE_ITEM, TRIGGER_SPELL, SUMMON_OBJECT, CASTER = 24, 64, 50, 1

# $s1, ${$m1/2}, $/5;s1, $d, $o2, $h: values of the spell itself. $AP, $808967h and $ghis:her; are not.
_OWN_VALUE = re.compile(r"\$(/\d+;|\*\d+;)?([smMotaeqfbuxniv][123]|[dhnu](?![A-Za-z0-9:]))")


def retarget(text, spell):
    """A tooltip of `spell`, readable from another spell: its own values get its ID."""
    return _OWN_VALUE.sub(lambda m: "$%s%d%s" % (m.group(1) or "", spell, m.group(2)), text)


class Spells:
    def __init__(self, path):
        data = open(path, "rb").read()
        magic, self.count, self.fields, self.size, _ = struct.unpack_from("<4s4I", data)
        if magic != b"WDBC" or self.fields != 234:
            raise ValueError(f"{path}: not a 3.3.5 Spell.dbc")
        self.end = 20 + self.count * self.size
        self.data, self.strings = bytearray(data[:self.end]), bytearray(data[self.end:])
        self.row = {struct.unpack_from("<I", data, 20 + i * self.size)[0]: 20 + i * self.size for i in range(self.count)}

    def get(self, spell, field):
        return struct.unpack_from("<I", self.data, self.row[spell] + 4 * field)[0]

    def set(self, spell, field, value):
        struct.pack_into("<I", self.data, self.row[spell] + 4 * field, value & 0xFFFFFFFF)

    def text(self, spell, field):
        start = self.get(spell, field)
        return self.strings[start:self.strings.index(b"\0", start)].decode("utf-8", "surrogateescape")

    def set_text(self, spell, field, text):
        self.set(spell, field, len(self.strings))
        self.strings += text.encode("utf-8", "surrogateescape") + b"\0"

    def save(self, path):
        header = struct.pack("<4s4I", b"WDBC", self.count, self.fields, self.size, len(self.strings))
        with open(path, "wb") as f:
            f.write(header + self.data[20:] + self.strings)


def convert(spells):
    """Returns (IDs changed, IDs left alone: missing, or not a recipe any more)."""
    done, left = [], []
    for spell, (use, cooldown) in sorted({**CRAFTS, **COPIES}.items()):
        if spell not in spells.row or use not in spells.row or spells.get(spell, EFFECT) != CREATE_ITEM:
            left.append(spell)
            continue
        text = retarget(spells.text(use, TEXT), use).replace(" One time use.", "")
        for field in range(REAGENTS, REAGENTS + 16):
            spells.set(spell, field, 0)
        for field in (*range(COST, COST + 3), COST_PCT, TOOLS, TOOLS + 1, CATEGORY_COOLDOWN):
            spells.set(spell, field, 0)
        spells.set(spell, COOLDOWN, cooldown)
        attributes = spells.get(spell, ATTRIBUTES) & ~TRADE_SPELL
        spells.set(spell, ATTRIBUTES, attributes | spells.get(use, ATTRIBUTES) & SITTING_AND_COMBAT)
        for field in (CAST_TIME, VISUAL, VISUAL + 1):
            spells.set(spell, field, spells.get(use, field))
        if spells.get(use, FAMILY) == spells.get(spell, FAMILY):  # talents that name the item's effect
            for field in range(FLAGS, FLAGS + 3):
                spells.set(spell, field, spells.get(spell, field) | spells.get(use, field))
        if spell in COPIES:
            for field in (TARGETS, DURATION, RANGE, *range(EQUIPPED, EQUIPPED + 3), *range(EFFECT, EFFECTS_END)):
                spells.set(spell, field, spells.get(use, field))
        else:
            for field in range(EFFECT, EFFECTS_END):
                spells.set(spell, field, 0)
            spells.set(spell, EFFECT, TRIGGER_SPELL)
            spells.set(spell, TARGET_A, CASTER)
            spells.set(spell, TRIGGER, use)
        if spell == CAMPSITE:  # FTA has the campfire, not CoA's tent, whose click made you well rested
            for field in range(EFFECT, EFFECTS_END, 3):
                spells.set(spell, field, spells.get(use, field))
            spells.set(spell, DURATION, spells.get(use, DURATION))
            spells.set(spell, MISC, CAMPFIRE)
            if WELL_RESTED in spells.row:
                spells.set(spell, EFFECT + 1, TRIGGER_SPELL)
                spells.set(spell, TARGET_A + 1, CASTER)
                spells.set(spell, TRIGGER + 1, WELL_RESTED)
            text = f"Set up camp: places a |cffffffffCampfire|r nearby for $d and leaves you well rested for ${WELL_RESTED}d."
        spells.set_text(spell, TEXT, text)
        if spell in NAMES:
            spells.set(spell, NAME, spells.get(NAMES[spell], NAME))
        elif spells.text(spell, NAME).startswith("Create "):
            spells.set_text(spell, NAME, spells.text(spell, NAME)[len("Create "):])
        done.append(spell)
    return done, left


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    spells = Spells(sys.argv[1])
    done, left = convert(spells)
    spells.save(sys.argv[2])
    print(f"{len(done)} crafting spells changed; left alone: {left}")


if __name__ == "__main__":
    main()
