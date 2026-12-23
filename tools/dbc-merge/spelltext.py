"""Rewrite CoA's spell texts in a merged Spell.dbc so that a stock 3.3.5a client can show them.

Usage: python spelltext.py FTA_DBC_DIR MERGED_DIR OUT_SPELL_DBC

MERGED_DIR is an output folder of dbcmerge.py (dbc/ and remap/). Only the description and the aura
description (enUS) of rows that are not in FTA's Spell.dbc change; every other column and all of FTA's
rows stay as they are. The server doesn't read these texts, so the result is for the client patch.

What needs rewriting:
  - spell IDs in the texts ("$500748m1", "$?s500748[", "@s:500748:0@") that the merge moved;
  - names CoA's client adds to the formulas ("${...}"); one unknown name turns a formula into "$":
      ppl1-3   the points an effect gains with level. The stock m1-3 has them included (as the server's
               CalcValue), so "$m1+$ppl1" is "$m1", and "$ppl1" alone is "$m1" less its base value;
      w1-3     the amount of the aura shown: the spell's own value instead;
      POWER1   maximum mana: the mana from intellect (the client has no name for the whole);
  - "$?s1|s2[": Blizzard's texts put such conditions in brackets;
  - CoA's markup: "@ext:...:ext@" (text shown on a key press) keeps its text; "@s:<id>:<n>@" (another
    spell shown below this one) becomes that spell's name and text; enchantment markup goes.
"""
import re
import struct
import sys

NAME, DESCRIPTION, AURA = 136, 170, 187
BASE_POINTS, PER_LEVEL = 80, 77
MAX_LENGTH = 1000  # of a text with an embedded spell, in bytes; Blizzard's longest are about 700

STOCK_NAMES = set("""STR AGI STA INT SPI str agi sta int spi d D c C p P h H n N u U v V i I ap AP rap RAP mwb MWB owb
OWB rwb RWB mw MW ow OW rw RW ar AR mws MWS ows OWS rws RWS pl PL hnd HND sp SP sph spfi spn spfr sps spa SPH SPFI SPN
SPFR SPS SPA bh BH ph pfi pn pfr ps pa PH PFI PN PFR PS PA pbh pBH pbhd pBHD bc1 bc2 bc3 BC1 BC2 BC3""".split())
STOCK_NAMES |= {letter + str(n) for letter in "mMaAxXtTbBeEfFqQ" for n in (1, 2, 3)}
FUNCTIONS = set("abs ceil floor min max gt lt gte lte eq cond clamp".split())
# Letters that read a value of a spell and take its ID in front.
SPELL_LETTERS = "aAbBdDeEfFhHiImMnNoOqQrRsStTuUvVxX"
FORMULA = re.compile(r"\$\{([^{}]*)\}")
FORMULA_NAME = re.compile(r"\$(\d*)([A-Za-z]\w*)|(?<![\w$<.])([A-Za-z]\w*)(?!\w*>)")


class Spells:
    """What the rewriting needs of the spells: row(id) -> (name, description, [base points], [per level]) or None."""

    def __init__(self, row, remap):
        self.row, self.remap = row, remap

    def moved(self, match):
        return match.group(1) + str(self.remap.get(int(match.group(2)), int(match.group(2))))


def move_ids(text, spells):
    text = re.sub(r"(\$(?:[/*]-?[\d.]+;)?)(\d+)(?=[A-Za-z])", spells.moved, text)
    text = re.sub(r"(@s:)(\d+)(?=[:@])", spells.moved, text)

    def condition(match):
        return re.sub(r"(\b[sSaA])(\d+)", spells.moved, match.group(0))
    return re.sub(r"(?:\$|\])\?[^\[\]]*\[", condition, text)


def rewrite_formula(body, spell_id, spells):
    body = re.sub(r"\.0\.(\d)", r"0.\1", body)  # "*.0.35"
    body = body.replace("$$", "$")

    def base(prefix, n):
        row = spells.row(int(prefix) if prefix else spell_id)
        return (row[2][n - 1], row[3][n - 1]) if row else (0, 0.0)

    has_value = set(re.findall(r"\$?(\d*)[mMsSwW]([123])\b", body))

    def name(match):
        prefix, word = match.group(1) or "", match.group(2) or match.group(3)
        if match.group(3) and word.lower() in FUNCTIONS:
            return match.group(0)
        found = re.fullmatch(r"(?i)pp1?l?([123])l?", word)
        if found and word not in STOCK_NAMES:
            n = int(found.group(1))
            points, per_level = base(prefix, n)
            if (prefix, str(n)) in has_value or not per_level:
                return "0"
            return f"(${prefix}m{n}-({points + 1}))"
        found = re.fullmatch(r"([sSwW])([123])", word)
        if found:
            return f"${prefix}{'m' if found.group(1) in 'sw' else 'M'}{found.group(2)}"
        if word.upper() == "POWER1":
            return "($INT*15)"
        if word == "HP":
            return "($STA*10)"
        if word == "SPF":
            return "$SPFR"
        if word not in STOCK_NAMES and word.lower() not in FUNCTIONS:
            for other in (word.upper(), word.lower()):
                if other in STOCK_NAMES:
                    return f"${prefix}{other}"
            return match.group(0)
        return f"${prefix}{word}"
    return FORMULA_NAME.sub(name, body)


def rewrite_tokens(text, spell_id, spells):
    """Everything except the markup."""
    text = move_ids(text, spells)
    text = FORMULA.sub(lambda m: "${" + rewrite_formula(m.group(1), spell_id, spells) + "}", text)
    text = re.sub(r"\$(\d*)([wW])([123])", lambda m: f"${m.group(1)}{'s' if m.group(2) == 'w' else 'S'}{m.group(3)}", text)
    return re.sub(r"((?:\$|\])\?)([^\[\]()]*\|[^\[\]()]*)\[", r"\1(\2)[", text)


def for_other_spell(text, spell_id):
    """The text of a spell, for use in another spell's: its own values get its ID."""
    def formula(match):
        def name(inner):
            word = inner.group(1)
            own = re.fullmatch(r"[mMaAxXtTbBeEfFqQ][123]|[dDhHnNuUvViI]", word)
            return f"${spell_id}{word}" if own else inner.group(0)
        return "${" + re.sub(r"\$([A-Za-z]\w*)", name, match.group(1)) + "}"

    parts, last = [], 0
    for match in FORMULA.finditer(text):
        parts += [("text", text[last:match.start()]), ("formula", formula(match))]
        last = match.end()
    parts.append(("text", text[last:]))
    plain = re.compile(r"\$([/*]-?[\d.]+;)?([" + SPELL_LETTERS + r"])(?=[123]?(?![A-Za-z]))")
    return "".join(part if kind == "formula" else
                   plain.sub(lambda m: f"${m.group(1) or ''}{spell_id}{m.group(2)}", part) for kind, part in parts)


def rewrite(text, spell_id, spells, embed=True):
    if "$" not in text and "@" not in text:
        return text
    before = text
    text = rewrite_tokens(text, spell_id, spells)
    if "@" in text:
        text = re.sub(r"@ext:|:ext@", "", text)
        text = re.sub(r"@req:(?!\d+@)|:req@", "", text)
        text = re.sub(r"@(?:re|req|unlockby):[-\d:]*@|@re:\d+$", "", text)
        text = re.sub(r"@wflocation:([^@]*)@", r"\1", text)

        def embedded(match):
            other = int(match.group(1))
            row = spells.row(other)
            before = match.string[:match.start()]
            in_condition = before.count("[") > before.count("]")  # Blizzard's texts never nest conditions
            if not embed or not row or not row[1] or other == spell_id or in_condition:
                return ""
            body = rewrite(row[1], other, spells, embed=False)
            if "$<" in body or "@" in body:
                return ""
            shown = f"\n\n|cffffffff{row[0]}|r\n{for_other_spell(body, other)}"
            embedded.length += len(shown.encode("utf-8"))
            return shown if embedded.length <= MAX_LENGTH else ""
        embedded.length = len(text.encode("utf-8"))
        text = re.sub(r"\s*@s:(\d+)(?::[^@\s]*)?@", embedded, text)
        text = re.sub(r"(?:\r?\n){3,}", "\n\n", text).strip()
    return text if text != before else before


def problems(text):
    """The names in the text's formulas that a stock client doesn't know, and CoA markup left in it."""
    found = re.findall(r"@(?:s|ext|re|req|unlockby|wflocation):", text)
    for body in FORMULA.findall(text):
        for match in FORMULA_NAME.finditer(re.sub(r"\$<\w+>", "0", body)):
            word = match.group(2) or match.group(3)
            if match.group(3) and word.lower() not in FUNCTIONS or \
                    word not in STOCK_NAMES and word.lower() not in FUNCTIONS:
                found.append(word)
    return found


def signed(value):
    return value - (1 << 32) if value >> 31 else value


def as_float(value):
    return struct.unpack("<f", struct.pack("<I", value))[0]


def convert(fta_file, merged_file, remap_file, out_file):
    with open(fta_file, "rb") as handle:
        data = handle.read()
    count, _, size, _ = struct.unpack("<4I", data[4:20])
    fta = {struct.unpack_from("<I", data, 20 + i * size)[0] for i in range(count)}

    with open(merged_file, "rb") as handle:
        data = handle.read()
    count, fields, size, _ = struct.unpack("<4I", data[4:20])
    start = 20 + count * size
    position = {struct.unpack_from("<I", data, 20 + i * size)[0]: 20 + i * size for i in range(count)}

    def string(at, column):
        begin = start + struct.unpack_from("<I", data, at + 4 * column)[0]
        return data[begin:data.index(b"\0", begin)].decode("utf-8", "surrogateescape")

    def row(spell_id):
        at = position.get(spell_id)
        if at is None:
            return None
        points = [signed(v) for v in struct.unpack_from("<3I", data, at + 4 * BASE_POINTS)]
        per_level = [as_float(v) for v in struct.unpack_from("<3I", data, at + 4 * PER_LEVEL)]
        return string(at, NAME), string(at, DESCRIPTION), points, per_level

    with open(remap_file, encoding="utf-8", errors="replace") as handle:
        # Some names have line breaks in them, so not every line starts a row.
        parts = [line.split("\t") for line in handle]
        remap = {int(p[0]): int(p[1]) for p in parts if len(p) > 2 and p[0].isdigit() and p[1].isdigit()}
    spells = Spells(row, remap)

    records, strings, offsets = bytearray(data[:start]), bytearray(data[start:]), {}
    changed, left = 0, {}
    for spell_id, at in position.items():
        if spell_id in fta:
            continue
        for column in (DESCRIPTION, AURA):
            old = string(at, column)
            new = rewrite(old, spell_id, spells, embed=column == DESCRIPTION)
            for word in problems(new):
                left.setdefault(word, []).append(spell_id)
            if new == old:
                continue
            changed += 1
            if new and new not in offsets:
                offsets[new] = len(strings)
                strings += new.encode("utf-8", "surrogateescape") + b"\0"
            struct.pack_into("<I", records, at + 4 * column, offsets[new] if new else 0)
    records[4:20] = struct.pack("<4I", count, fields, size, len(strings))
    with open(out_file, "wb") as handle:
        handle.write(records)
        handle.write(strings)
    return changed, left


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    fta, merged, out = sys.argv[1:]
    changed, left = convert(fta + "/Spell.dbc", merged + "/dbc/Spell.dbc", merged + "/remap/Spell.tsv", out)
    print(f"{changed} texts rewritten")
    for word, ids in sorted(left.items(), key=lambda item: -len(item[1])):
        print(f"  not readable: {word} in {len(ids)} texts, e.g. {ids[:4]}")


if __name__ == "__main__":
    main()
