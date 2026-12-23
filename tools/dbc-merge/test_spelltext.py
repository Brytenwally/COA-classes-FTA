"""Tests spelltext.py on made-up spells: python tools/dbc-merge/test_spelltext.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from spelltext import Spells, problems, rewrite  # noqa: E402

ROWS = {
    1: ("One", "", [9, 0, -1], [2.0, 0.0, -0.5]),
    700: ("Moved", "Lasts $d, ${$m1+$ppl1+$SP}. $?s50[x][y] $lpoint:points; $/10;s1", [4, 0, 0], [1.0, 0, 0]),
}
SPELLS = Spells(ROWS.get, {50: 700})

CASES = {
    "plain": "plain",
    "$s1 for $d": "$s1 for $d",
    "${($50m1+$50ppl1+$BH*0.4)*0.5}.": "${($700m1+0+$BH*0.4)*0.5}.",       # moved ID, value already in m1
    "${(100+$ppl3)/100}": "${(100+($m3-(0)))/100}",                         # alone: value less its base
    "${$ppl2}": "${0}",                                                     # no gain with level
    "${$m1+$PPL1}": "${$m1+0}",
    "${$w2}% and $w1": "${$m2}% and $s1",
    "${-$W1}": "${-$M1}",
    "${SP*.5+$RaP}": "${$SP*.5+$RAP}",
    "${$cond($gt($spfi, $sps), $m1, 2)}": "${$cond($gt($spfi, $sps), $m1, 2)}",
    "${$<scale>+$POWER1*0.03}": "${$<scale>+($INT*15)*0.03}",
    "$?s50|s2[a][b]": "$?(s700|s2)[a][b]",
    "$?s50[a]?a2[b][c]": "$?s700[a]?a2[b][c]",
    "$/10;50s1 and 50 yards": "$/10;700s1 and 50 yards",
    "a @ext:b:ext@\n\n@re:3949:0@": "a b",
    "Teaches.@s:50:0@": "Teaches.\n\n|cffffffffMoved|r\n"
                        "Lasts $700d, ${$700m1+0+$SP}. $?s700[x][y] $lpoint:points; $/10;700s1",
    "None.@s:999:-48@": "None.",
    "None.@s:999@@s:998:@@s:997:0:-3:s@": "None.",
    "$?s2[With @s:50:0@][Without]": "$?s2[With][Without]",
    "mail@home": "mail@home",
}
for text, expected in CASES.items():
    result = rewrite(text, 1, SPELLS)
    assert result == expected, f"{text!r}\n  gave     {result!r}\n  expected {expected!r}"
    assert not problems(result), (text, problems(result))
assert problems("${$m1+$ppl1} @s:1:0@") == ["@s:", "ppl1"]
print("OK")
