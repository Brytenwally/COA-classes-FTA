"""Works out what CoA's talent window needs that FTA's client lacks.

    python uideps.py <CoA client folder> <FTA client folder> <out folder> [--all] [root path prefix ...]

Reads every Interface\\ file (Lua, XML, TOC) of both clients' archives (our own patch-J/K/L/N/O skipped on
the FTA side) and the Lua API names compiled into each client's executable. Starting from the root files
(by default CoA's talent window: Descension_CoATalents, Descension_TalentUI and the CharacterAdvancement
FrameXML), it follows every global name, template, mixin and inherited frame those files use to the CoA
file that defines it, until nothing new turns up. A name FTA's interface or executable already defines
stops the walk.

Writes into <out folder>:

* closure.tsv: each CoA file the window needs, its size and why (the first name that pulled it in);
* missing_api.tsv: names called but defined in no Lua or XML: in CoA's executables or DLLs only (a built-in
  to write in Lua), in neither (strings the CoA client gets elsewhere, typos, dead branches), with the
  files that use them;
* external.tsv: with the default boundary, names the window uses whose CoA file lies outside it (other
  CoA systems: other Descension addons, LFG, the character frame, ...): what to stub or guard; with
  --all the walk follows them too;
* conflicts.tsv: CoA files in the closure that would replace a file FTA's client already has;
* files\\: copies of the closure's files, laid out as in the client, for reading.

Reads only; the clients are not changed.
"""

import os
import re
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "dbc-merge"))
from artpatch import open_archives  # noqa: E402

OUR_PATCHES = {"patch-j.mpq", "patch-k.mpq", "patch-l.mpq", "patch-n.mpq", "patch-o.mpq"}
# The walk follows CoA's generic framework and the talent window's own files; anything else is reported.
FOLLOW = [
    "INTERFACE\\SHAREDXML\\",
    "INTERFACE\\FRAMEXML\\UTIL\\",
    "INTERFACE\\FRAMEXML\\CHARACTERADVANCEMENT\\",
    "INTERFACE\\FRAMEXML\\DATA\\",
    "INTERFACE\\ADDONS\\DESCENSION_COLLECTIONS\\",
]
DEFAULT_ROOTS = [
    "INTERFACE\\ADDONS\\DESCENSION_COATALENTS\\",
    "INTERFACE\\ADDONS\\DESCENSION_TALENTUI\\",
    "INTERFACE\\FRAMEXML\\CHARACTERADVANCEMENT\\",
    "INTERFACE\\FRAMEXML\\DATA\\CHARACTERADVANCEMENT.LUA",
    "INTERFACE\\FRAMEXML\\UTIL\\CHARACTERADVANCEMENTUTIL.LUA",
    "INTERFACE\\FRAMEXML\\UTIL\\CHARACTERADVANCEMENTCOSTUTIL.LUA",
    "INTERFACE\\FRAMEXML\\UTIL\\SPECIALIZATIONUTIL.LUA",
    "INTERFACE\\FRAMEXML\\UTIL\\TALENTUTIL.LUA",
    "INTERFACE\\FRAMEXML\\UTIL\\TALENTLOADOUTUTIL.LUA",
    "INTERFACE\\FRAMEXML\\SPECIALIZATIONMENU.",
]

LUA_KEYWORDS = set("and break do else elseif end false for function if in local nil not or repeat return then "
                   "true until while self".split())
LUA_BUILTINS = set("_G assert collectgarbage error getfenv getmetatable ipairs next pairs pcall print rawequal rawget "
                   "rawset select setfenv setmetatable tonumber tostring type unpack xpcall string table math coroutine "
                   "os debug loadstring gcinfo date time strsub strlen strfind strmatch strupper strlower strrep "
                   "strjoin strsplit strtrim format gsub gmatch tinsert tremove sort wipe floor ceil abs min max mod "
                   "random sqrt bit".split())

# Not after a digit: 0x1F and 1e4 are numbers, not the names x1F and e4.
IDENT = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z_][A-Za-z0-9_]*")


def strip_lua(text):
    """The code with comments and string contents blanked (strings keep their quotes)."""
    out = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if text.startswith("--", i):
            m = re.match(r"--\[(=*)\[", text[i:])
            if m:
                end = text.find("]" + m.group(1) + "]", i)
                i = n if end < 0 else end + len(m.group(1)) + 2
            else:
                end = text.find("\n", i)
                i = n if end < 0 else end
            continue
        m = re.match(r"\[(=*)\[", text[i:])
        if m:
            end = text.find("]" + m.group(1) + "]", i)
            i = n if end < 0 else end + len(m.group(1)) + 2
            out.append('""')
            continue
        if c in "\"'":
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == "\\" else 1
            out.append('""')
            i = j + 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


def brace_depth(code):
    """Table-constructor depth at each position of stripped code."""
    depth, level = [], 0
    for c in code:
        if c == "{":
            level += 1
        depth.append(level)
        if c == "}":
            level = max(0, level - 1)
    return depth


def lua_names(text):
    """(defined globals, used globals) of a Lua file; locals, fields and table keys are left out."""
    code = strip_lua(text)
    depth = brace_depth(code)
    local = set()
    for m in re.finditer(r"\blocal\s+function\s+([A-Za-z_]\w*)", code):
        local.add(m.group(1))
    for m in re.finditer(r"\blocal\s+([A-Za-z_][\w\s,]*)", code):
        local.update(x.strip() for x in m.group(1).split(",") if x.strip())
    for m in re.finditer(r"\bfunction\b[^(]*\(([^)]*)\)", code):
        local.update(x.strip() for x in m.group(1).split(",") if x.strip() and x.strip() != "...")
    for m in re.finditer(r"\bfor\s+([\w\s,]+?)\s+(?:in|=)", code):
        local.update(x.strip() for x in m.group(1).split(","))
    defined, used = set(), set()
    for m in re.finditer(r"(?:^|[\s;])function\s+([A-Za-z_]\w*)\s*[(.:]", code, re.M):
        defined.add(m.group(1))
    for m in IDENT.finditer(code):
        name = m.group(0)
        if name in LUA_KEYWORDS:
            continue
        before = code[:m.start()].rstrip()[-1:] if m.start() else ""
        if before in (".", ":"):
            continue
        rest = code[m.end():m.end() + 80].lstrip(" \t")
        assigned = rest.startswith("=") and not rest.startswith("==")
        if assigned and depth[m.start()] > 0:
            continue  # a table key
        if name in local:
            continue
        if assigned:
            if before not in (",",):
                defined.add(name)
            continue
        used.add(name)
    # "local X = X" reads the global X; "hooksecurefunc("X", ...)" fails when X does not exist.
    for m in re.finditer(r"\blocal\s+([A-Za-z_][\w \t,]*?)\s*=(?!=)([^\n;]*)", code):
        names = {x.strip() for x in m.group(1).split(",")}
        for ref in re.finditer(r"(?<![\w.:])[A-Za-z_]\w*", m.group(2)):
            if ref.group(0) in names and ref.group(0) not in LUA_KEYWORDS:
                used.add(ref.group(0))
    used.update(re.findall(r"""^[^\n-]*\bhooksecurefunc\(\s*["'](\w+)["']""", text, re.M))
    return defined, used - LUA_BUILTINS


XML_DEF = re.compile(r'<\w+[^>]*?\bname="([^"$][^"]*)"', re.S)
XML_REFS = [re.compile(r'\binherits="([^"]+)"'), re.compile(r'\bmixin="([^"]+)"'),
            re.compile(r'\bsecureMixin="([^"]+)"'), re.compile(r'<\w*Font\s+style="([^"]+)"'), re.compile(r'\bparentKey="[^"]*"[^>]*?\btemplate="([^"]+)"')]
XML_INCLUDE = re.compile(r'<(?:Script|Include)\s+file="([^"]+)"', re.I)
XML_SCRIPT = re.compile(r"<(On\w+)[^>]*?(?:/>|>(.*?)</\1>)", re.S)
XML_SCRIPT_ATTR = re.compile(r'<On\w+[^>]*?\bfunction="([^"]+)"')


def xml_names(text):
    defined = set(XML_DEF.findall(text))
    used = set()
    for rx in XML_REFS:
        for value in rx.findall(text):
            used.update(v.strip() for v in value.split(",") if v.strip())
    used.update(XML_SCRIPT_ATTR.findall(text))
    for _, body in XML_SCRIPT.findall(text):
        if body:
            used |= lua_names(body)[1]
    return defined, used, XML_INCLUDE.findall(text)


def exe_api(folder):
    """Lua API names compiled into a client's executables and DLLs (CoA's own API is in Extensions.dll)."""
    names = set()
    for name in os.listdir(folder):
        if name.lower().endswith((".exe", ".dll")):
            data = open(os.path.join(folder, name), "rb").read()
            names |= {m.decode() for m in re.findall(rb"[A-Za-z_][A-Za-z0-9_]{2,60}(?=\0)", data)}
    return names


def interface_files(data_dir, skip=()):
    files = {}
    for rel, reader in open_archives(data_dir):
        if os.path.basename(rel).lower() in skip:
            continue
        for name in reader.names():
            upper = name.upper()
            if upper.startswith("INTERFACE\\") and upper.endswith((".LUA", ".XML", ".TOC")):
                files[upper] = (name, reader, rel)  # later archives win
    return files


def read(entry):
    data = entry[1].read(entry[0])
    return (data or b"").decode("latin-1")


def load_interfaces(coa_dir, fta_dir):
    """(coa files, fta files) of both clients' archives; our own patches are skipped on the FTA side."""
    coa = interface_files(os.path.join(coa_dir, "Data"))
    fta = interface_files(os.path.join(fta_dir, "Data"), OUR_PATCHES)
    return coa, fta


def defined_names(files):
    """Every global name the Lua and XML files define."""
    names = set()
    for upper, entry in files.items():
        text = read(entry)
        if upper.endswith(".LUA"):
            names |= lua_names(text)[0]
        elif upper.endswith(".XML"):
            names |= xml_names(text)[0]
    return names


def file_info(coa):
    """upper path -> (defined, used, includes, size) for CoA's Lua and XML files, and name -> definers."""
    info = {}
    definer = defaultdict(list)
    for upper, entry in coa.items():
        if upper.endswith(".TOC"):
            continue
        text = read(entry)
        if upper.endswith(".LUA"):
            d, u = lua_names(text)
            inc = []
        else:
            d, u, inc = xml_names(text)
        info[upper] = (d, u, inc, len(text))
        for name in d:
            definer[name].append(upper)
    return info, definer


def walk(info, definer, known, roots, follow=None, exclude=()):
    """Follows the roots' names to CoA's files that define them.

    known: names already defined (FTA's interface and executable, our own layer): they stop the walk.
    follow: path prefixes the walk may enter (None: any); exclude: path prefixes it never enters.
    Returns (need: upper path -> reason, missing: name -> users, external: (name, file) -> users).
    """
    def owner(name):
        """CoA's file defining a name: prefer FrameXML/SharedXML, then the shortest path."""
        found = [p for p in definer.get(name, []) if not any(p.startswith(x) for x in exclude)]
        if not found:
            return None
        return sorted(found, key=lambda p: (0 if "\\FRAMEXML\\" in p or "\\SHAREDXML\\" in p else 1, len(p)))[0]

    need = {}
    queue = []
    for upper in info:
        if any(upper.startswith(r) for r in roots) and not any(upper.startswith(x) for x in exclude):
            need[upper] = "root"
            queue.append(upper)
    missing = defaultdict(set)
    external = defaultdict(set)
    while queue:
        upper = queue.pop()
        d, u, inc, _ = info[upper]
        folder = upper.rsplit("\\", 1)[0]
        for rel in inc:
            target = (folder + "\\" + rel.replace("/", "\\")).upper()
            if target in info and target not in need and not any(target.startswith(x) for x in exclude):
                need[target] = "included by " + upper.rsplit("\\", 1)[1]
                queue.append(target)
        for name in u:
            if name in known or name in d:
                continue
            src = owner(name)
            if src is None:
                missing[name].add(upper.rsplit("\\", 1)[1])
                continue
            if src not in need:
                if follow is not None and not any(src.startswith(f) for f in follow):
                    external[(name, src)].add(upper.rsplit("\\", 1)[1])
                    continue
                need[src] = name
                queue.append(src)
    return need, missing, external


def main():
    if len(sys.argv) < 4:
        print(__doc__)
        return 2
    coa_dir, fta_dir, out = sys.argv[1:4]
    follow_all = "--all" in sys.argv[4:]
    roots = [r.upper() for r in sys.argv[4:] if r != "--all"] or DEFAULT_ROOTS
    follow = None if follow_all else FOLLOW + roots
    os.makedirs(os.path.join(out, "files"), exist_ok=True)

    print("reading both clients' interfaces")
    coa, fta = load_interfaces(coa_dir, fta_dir)
    print("CoA: %d files, FTA: %d files" % (len(coa), len(fta)))

    # FTA's own names stop the walk.
    fta_api = exe_api(fta_dir)
    coa_api = exe_api(coa_dir) - fta_api
    info, definer = file_info(coa)
    need, missing, external = walk(info, definer, defined_names(fta) | fta_api, roots, follow)

    with open(os.path.join(out, "closure.tsv"), "w", encoding="utf-8") as fh:
        fh.write("file\tbytes\treason\n")
        total = 0
        for upper in sorted(need):
            fh.write("%s\t%d\t%s\n" % (coa[upper][0], info[upper][3], need[upper]))
            total += info[upper][3]
            entry = coa[upper]
            path = os.path.join(out, "files", *entry[0].split("\\"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            open(path, "wb").write(entry[1].read(entry[0]) or b"")
    with open(os.path.join(out, "missing_api.tsv"), "w", encoding="utf-8") as fh:
        fh.write("name\twhere\tused in\n")
        for name in sorted(missing):
            where = "coa-native" if name in coa_api else "neither"
            fh.write("%s\t%s\t%s\n" % (name, where, ", ".join(sorted(missing[name]))))
    with open(os.path.join(out, "external.tsv"), "w", encoding="utf-8") as fh:
        fh.write("name\tdefined in\tused in\n")
        for (name, src), users in sorted(external.items(), key=lambda x: (x[0][1], x[0][0])):
            fh.write("%s\t%s\t%s\n" % (name, coa[src][0], ", ".join(sorted(users))))
    conflicts = sorted(u for u in need if u in fta)
    with open(os.path.join(out, "conflicts.tsv"), "w", encoding="utf-8") as fh:
        for upper in conflicts:
            fh.write("%s\t%s\n" % (coa[upper][0], fta[upper][2]))
    native = sum(1 for n in missing if n in coa_api)
    print("closure: %d files, %d bytes; names CoA's exe provides: %d; names in neither exe: %d; "
          "files FTA also has: %d; outside names: %d" % (len(need), total, native, len(missing) - native, len(conflicts),
                                                 len(external)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
