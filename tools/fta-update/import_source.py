"""Puts a downloaded FTA source folder on the `fta-original` branch of the core repository, as one commit.

    python import_source.py <core repository> <downloaded folder> "<label, e.g. FTA 1.2 source, 2027-02-10>" [--commit]

Without --commit it only lists what would happen. The downloaded folder and the checked out files of the
repository are never changed: files go straight into git. The branch is not pushed; look at the result
first, then `git push origin fta-original`.

Left out, and listed: .git folders (the author's modules are often clones), build output, our own
modules, files over 95 MB (GitHub's limit is 100) and new .conf files (they may hold passwords; the
.conf.dist files come in). Line ends are stored the way the branch has them, so that a file only shows
as changed when the author changed it.
"""

import os
import subprocess
import sys

BRANCH = "refs/heads/fta-original"
OUR_MODULES = {"mod-playerbots", "mod-playerbots-fta", "mod-playerbots-coafta", "mod-coa-classes"}
OUR_FILES = {"upload-all.bat", "upload-all.ps1"}    # ours, on the branch since the first upload: they stay
OUTPUT_DIRS = {"build", "out", "var", ".cache", ".vs", "node_modules", "__pycache__"}
OUTPUT_EXT = {".exe", ".dll", ".pdb", ".obj", ".ilk", ".iobj", ".ipdb", ".lib", ".exp", ".log", ".dmp", ".pyc"}
SECRET_EXT = {".conf", ".env", ".pfx", ".pem", ".key", ".cnf"}
MAX_SIZE = 95 * 1024 * 1024


def git(repo, *args, data=None):
    return subprocess.run(["git", "-C", repo, *args], input=data, stdout=subprocess.PIPE, check=True).stdout


def branch_files(repo, commit):
    """{path: (mode, blob, size)} of a commit."""
    files = {}
    for line in git(repo, "ls-tree", "-r", "-l", "-z", commit).split(b"\0"):
        if line:
            meta, path = line.split(b"\t", 1)
            mode, _, blob, size = meta.split()
            files[path.decode()] = (mode.decode(), blob.decode(), size.decode())
    return files


def blob_id(data, algo="sha1"):
    import hashlib
    return hashlib.new(algo, b"blob %d\0" % len(data) + data).hexdigest()


def stored(data, old_blob):
    """The bytes to store: as they are if the branch has just that, else with Unix line ends if it is text."""
    if old_blob and blob_id(data) == old_blob:
        return data
    if b"\0" in data[:8000]:
        return data
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        # Old single byte text or a binary file without zero bytes at its start: text has no control bytes.
        if any(b < 9 or 13 < b < 32 for b in data[:8000]):
            return data
    return data.replace(b"\r\n", b"\n")


def main():
    args = [a for a in sys.argv[1:] if a != "--commit"]
    if len(args) != 3:
        print(__doc__)
        return 2
    repo, folder, label = args
    for part in ("src/server/game", "modules", "CMakeLists.txt"):
        if not os.path.exists(os.path.join(folder, part)):
            raise SystemExit(f"{folder} is not the top of a core source: no {part}")
    head = git(repo, "rev-parse", "--verify", BRANCH).decode().strip()
    old = branch_files(repo, head)
    by_lower = {}
    for p in old:
        by_lower.setdefault(p.lower(), p)

    new, skipped = {}, {}

    def skip(why, path):
        skipped.setdefault(why, []).append(path)

    for here, dirs, names in os.walk(folder):
        rel_dir = os.path.relpath(here, folder).replace(os.sep, "/")
        rel_dir = "" if rel_dir == "." else rel_dir + "/"
        for d in sorted(dirs):
            rel = rel_dir + d
            tracked = any(p.startswith(rel + "/") for p in old) if d.lower() in OUTPUT_DIRS else True
            if d == ".git":
                skip(".git folder", rel)
            elif rel_dir == "modules/" and d.lower() in OUR_MODULES:
                skip("our own module", rel)
            elif not tracked:
                skip("build output", rel + "/")
            else:
                continue
            dirs.remove(d)
        dirs.sort()
        for name in sorted(names):
            path = os.path.join(here, name)
            rel = rel_dir + name
            if name == ".git":
                skip(".git folder", rel)
                continue
            # Windows does not care about upper and lower case, git does: keep the branch's spelling.
            rel = rel if rel in old else by_lower.get(rel.lower(), rel)
            ext = os.path.splitext(name)[1].lower()
            if rel not in old and ext in OUTPUT_EXT:
                skip("build output", rel)
            elif ext in SECRET_EXT and rel not in old or name.lower().startswith(".env"):
                skip("settings that may hold passwords", rel)
            elif os.path.getsize(path) > MAX_SIZE:
                skip("too big for GitHub", rel)
            else:
                with open(path, "rb") as f:
                    data = stored(f.read(), old[rel][1] if rel in old else None)
                blob = blob_id(data)
                if rel in old and old[rel][1] == blob:
                    new[rel] = (old[rel][0], blob, None)
                else:
                    new[rel] = (old[rel][0] if rel in old else "100644", blob, data)
    for p in OUR_FILES & set(old):
        new.setdefault(p, (old[p][0], old[p][1], None))

    added = sorted(set(new) - set(old))
    removed = sorted(set(old) - set(new))
    changed = sorted(p for p in new if p in old and new[p][1] != old[p][1])
    settings = [p for p in changed if os.path.splitext(p)[1].lower() in SECRET_EXT]
    print(f"{len(new)} files: {len(added)} new, {len(changed)} changed, {len(removed)} gone")
    for title, paths in [("new", added), ("gone", removed), *(("left out: " + k, v) for k, v in skipped.items()),
                         ("changed settings, look for passwords before pushing", settings)]:
        if paths:
            print(f"\n{title} ({len(paths)}):")
            groups = {}
            for p in paths:
                groups.setdefault("/".join(p.split("/")[:4 if p.startswith("src/") else 2]), []).append(p)
            for g, ps in list(groups.items())[:40]:
                print("  " + (ps[0] if len(ps) == 1 else f"{g} ({len(ps)} files)"))
            if len(groups) > 40:
                print(f"  ... and {len(groups) - 40} more")
    if len(removed) > len(old) // 5:
        print("\nWARNING: more than a fifth of the old files are gone. Is this the whole source?")
    if "--commit" not in sys.argv:
        print("\nNothing was written. Run again with --commit to put it on the branch.")
        return 0
    if not (added or changed or removed):
        print("\nNo changes: nothing to commit.")
        return 0

    who = git(repo, "var", "GIT_COMMITTER_IDENT")
    msg = label.encode()
    out = [b"commit " + BRANCH.encode() + b"\ncommitter " + who.strip() + b"\ndata %d\n" % len(msg) + msg +
           b"\nfrom " + head.encode() + b"\n"]

    def quoted(p):
        return b'"' + p.encode().replace(b"\\", b"\\\\").replace(b'"', b'\\"') + b'"'

    out += [b"D " + quoted(p) + b"\n" for p in removed]
    for p in added + changed:
        mode, _, data = new[p]
        out.append(b"M " + mode.encode() + b" inline " + quoted(p) + b"\ndata %d\n" % len(data) + data + b"\n")
    git(repo, "fast-import", "--quiet", data=b"".join(out))
    print("\nOn fta-original:", git(repo, "log", "-1", "--format=%h %s", BRANCH).decode().strip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
