"""Shows where a new FTA source and our changes to the core meet, before anything is merged.

    python overlap.py <core repository> [<their commit>] [<our commit>] [--out report.md]

Defaults: fta-original against main. Nothing in the repository is changed: git tries the merge in memory
(`git merge-tree`, git 2.38 or later). The report lists

- conflicts: both sides changed the same lines; each needs a decision by hand;
- files that merge by themselves although both sides changed them: read those that touch the same function;
- files we changed that FTA deleted or moved;
- numbers used twice: a new enum value of ours that FTA's update gives to something else. This merges and
  compiles without a word, and then two spell effects, auras or races are the same one;
- lines we added that FTA's update has too (a fix of ours that is no longer needed).
"""

import collections
import re
import subprocess
import sys

ENUM_VALUE = re.compile(r"^\s*([A-Z][A-Z0-9_]{3,})\s*=\s*(0x[0-9A-Fa-f]+|\d+)\s*,?\s*(?://.*)?$")


def git(repo, *args, ok=(0,)):
    r = subprocess.run(["git", "-C", repo, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if r.returncode not in ok:
        raise SystemExit(r.stderr.decode("utf-8", "replace") or f"git {args[0]} failed")
    return r.stdout.decode("utf-8", "replace")


def changes(repo, base, tip):
    """{path: status letter}; renames as the old path with 'R <new path>'."""
    out, result = git(repo, "diff", "--name-status", "-M", "-z", base, tip).split("\0"), {}
    i = 0
    while i < len(out) - 1:
        st = out[i]
        if st[0] in "RC":
            if st[0] == "R":
                result[out[i + 1]] = "R " + out[i + 2]
            i += 3
        else:
            result[out[i + 1]] = st[0]
            i += 2
    return result


def show(repo, commit, path):
    r = subprocess.run(["git", "-C", repo, "show", f"{commit}:{path}"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else ""


def enums(text):
    """{(enum name, NAME): value}"""
    found, current = {}, ""
    for line in text.split("\n"):
        m = re.match(r"\s*enum\s+(?:class\s+|struct\s+)?(\w+)", line)
        if m:
            current = m.group(1)
        m = ENUM_VALUE.match(line)
        if m:
            found[current, m.group(1)] = int(m.group(2), 0)
        if re.match(r"\s*};", line):
            current = ""
    return found


def functions(repo, base, tip, path):
    """Functions a side changed, by the names git prints after @@."""
    return {m.group(1).strip() for m in re.finditer(r"^@@ .*? @@ ?(.*)$", git(repo, "diff", "-U0", base, tip, "--", path), re.M)
            if "(" in m.group(1)}


def added_lines(repo, base, tip, path):
    return [x[1:].strip() for x in git(repo, "diff", "-U0", base, tip, "--", path).split("\n")
            if x.startswith("+") and not x.startswith("+++") and len(x.strip()) > 25]


def main():
    args, out_path = sys.argv[1:], None
    if "--out" in args:
        i = args.index("--out")
        out_path = args[i + 1]
        del args[i:i + 2]
    if not 1 <= len(args) <= 3:
        print(__doc__)
        return 2
    repo = args[0]
    theirs = args[1] if len(args) > 1 else "fta-original"
    ours = args[2] if len(args) > 2 else "main"
    base = git(repo, "merge-base", theirs, ours).strip()
    a, b = changes(repo, base, ours), changes(repo, base, theirs)
    lines = ["# FTA update against our core changes", "",
             f"Their code: `{git(repo, 'log', '-1', '--format=%h %s', theirs).strip()}`, "
             f"ours: `{git(repo, 'log', '-1', '--format=%h', ours).strip()}`, both from `{base[:8]}`.", ""]

    # The merged tree, then "mode blob stage<TAB>path" for each conflicted file, then git's messages.
    # A failure other than a conflict (git too old, bad commit) ends the program in git() above.
    raw = git(repo, "merge-tree", "--write-tree", "-z", ours, theirs, ok=(0, 1)).split("\0")
    tree, conflicted = raw[0].strip(), []
    for entry in raw[1:]:
        if "\t" not in entry:
            break
        path = entry.split("\t", 1)[1]
        if path not in conflicted:
            conflicted.append(path)
    hunks = {p: show(repo, tree, p).count("\n<<<<<<< ") + show(repo, tree, p).startswith("<<<<<<< ") for p in conflicted}
    both = sorted(p for p in a if p in b)
    lost = sorted(p for p in a if b.get(p, "")[:1] in ("D", "R"))
    auto = [p for p in both if p not in conflicted and p not in lost and a[p] != "D"]

    lines += ["| | |", "|---|---|", f"| Files FTA changed | {len(b)} |", f"| Files we changed | {len(a)} |",
              f"| Changed by both | {len(both)} |", f"| Files with conflicts | {len(conflicted)} |",
              f"| Places to decide by hand | {sum(max(1, n) for n in hunks.values())} |", ""]
    if conflicted:
        lines += ["## Conflicts, the most first", ""]
        lines += [f"- `{p}`: " + (f"{hunks[p]} places" if hunks[p] else "one side deleted or replaced the whole file")
                  for p in sorted(conflicted, key=lambda p: -hunks[p])] + [""]
    if lost:
        lines += ["## Files we changed that FTA deleted or moved", ""]
        lines += [f"- `{p}`: " + ("deleted" if b[p] == "D" else "now `" + b[p][2:] + "`") for p in lost] + [""]

    clash = []
    for p in sorted(p for p in both if p.endswith((".h", ".cpp")) and p not in lost):
        e0, e1, e2 = (enums(show(repo, c, p)) for c in (base, ours, theirs))
        new_theirs = collections.defaultdict(list)
        for k, v in e2.items():
            if e0.get(k) != v:
                new_theirs[k[0], v].append(k[1])
        for (enum, name), v in e1.items():
            if e0.get((enum, name)) == v:
                continue
            for other in new_theirs.get((enum, v), ()):
                if other != name:
                    clash.append(f"- `{p}`, `{enum}` {v}: ours `{name}`, FTA's `{other}`")
            if (enum, name) in e2 and e2[enum, name] != v:
                clash.append(f"- `{p}`, `{enum}`: `{name}` is {v} for us and {e2[enum, name]} for FTA")
    if clash:
        lines += ["## Numbers used twice (these merge silently)", ""] + clash + [""]

    same = []
    for p in both:
        if p in lost or a[p] == "D":
            continue
        mine = set(added_lines(repo, base, ours, p))
        n = len(mine & set(added_lines(repo, base, theirs, p)))
        if n >= 3:
            same.append(f"- `{p}`: {n} of our {len(mine)} added lines")
    if same:
        lines += ["## Our lines that FTA now has too", ""] + same + [""]

    if auto:
        lines += ["## Merged without help, changed by both", "", "Functions both sides changed are named: read those.", ""]
        for p in auto:
            f = sorted(functions(repo, base, ours, p) & functions(repo, base, theirs, p))
            lines.append(f"- `{p}`" + (": " + "; ".join(f"`{x}`" for x in f[:8]) + (" ..." if len(f) > 8 else "") if f else ""))
        lines.append("")
    text = "\n".join(lines)
    if out_path:
        with open(out_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print("\n".join(lines[:14]))
        print("written to", out_path)
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
