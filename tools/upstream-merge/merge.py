#!/usr/bin/env python3
"""Merges the class code of a newer azerothcore-wotlk-coa into src/, spell numbers translated.

    python3 tools/upstream-merge/merge.py <coa core checkout> <old commit> <new commit> [apply]

Run it from the root of this repository with a clean src/. Every file of upstream's src/server/coa that exists here (by
name, whatever its folder) is merged three ways: ours, upstream's old and upstream's new one, both with the numbers of
docs/spell-id-remap.tsv put in first. Without `apply` it only says how many files still equal upstream's old version and
which moved numbers ours still has: those are creature entries (Tinker, Necromancer, Cultist and Stormbringer summons,
23335, 50171) and one language id, or a number somebody forgot. They stay as they are in both upstream versions too.
Conflicts are left in the files with their base (diff3).

Not done here: files new upstream, the script loader, SQL and the core itself (see CLAUDE.md, "Merging upstream").
"""
import collections
import os
import re
import subprocess
import sys
import tempfile

NUMBER = re.compile(r"(?<![\w.])(\d{4,7})(?=[uU]?[lL]*(?![\w.]))")


def main():
    core, old, new = sys.argv[1:4]
    apply = "apply" in sys.argv[4:]
    moved = {}
    for line in open("docs/spell-id-remap.tsv", encoding="utf-8"):
        if line[:1].isdigit():
            coa, ours = line.split()[:2]
            moved[coa] = ours

    def git(*args):
        return subprocess.run(["git", "-C", core, *args], capture_output=True).stdout.decode("utf-8")

    def translate(text, keep):
        return NUMBER.sub(lambda m: m[1] if m[1] in keep else moved.get(m[1], m[1]), text)

    here = {name: os.path.join(folder, name) for folder, _, names in os.walk("src") for name in names}
    upstream = git("ls-tree", "-r", "--name-only", new, "src/server/coa").splitlines()
    was = set(git("ls-tree", "-r", "--name-only", old, "src/server/coa").splitlines())
    same = merged = conflicts = 0
    kept = collections.defaultdict(list)
    for path in sorted(was):
        name = os.path.basename(path)
        if name not in here:
            continue
        ours = open(here[name], encoding="utf-8").read()
        base = git("show", f"{old}:{path}")
        numbers = set(NUMBER.findall(ours))
        keep = {n for n in set(NUMBER.findall(base)) if n in moved and n in numbers and moved[n] not in numbers}
        for number in sorted(keep):
            kept[number].append(name)
        base_here = translate(base, keep)
        same += base_here == ours
        theirs = git("show", f"{new}:{path}") if path in upstream else ""
        if not apply or not theirs or theirs == base:
            continue
        with tempfile.TemporaryDirectory() as folder:
            files = [os.path.join(folder, "base"), os.path.join(folder, "upstream")]
            for file, text in zip(files, (base_here, translate(theirs, keep))):
                open(file, "w", encoding="utf-8").write(text)
            code = subprocess.run(["git", "merge-file", "-L", "ours", "-L", "base", "-L", "upstream", "--diff3",
                                   here[name], *files]).returncode
        merged += 1
        if code:
            conflicts += code
            print(f"conflict: {here[name]} ({code})")
    print(f"{same} files equal upstream's {old}; {merged} merged, {conflicts} conflicts")
    for number, names in sorted(kept.items()):
        print(f"kept {number}: {', '.join(names)}")
    for path in upstream:
        if path not in was:
            print(f"new upstream: {path}")


if __name__ == "__main__":
    main()
