"""Tests import_source.py and overlap.py on a small made-up core. Run: python test_fta_update.py"""

import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))


def put(root, path, data):
    path = os.path.join(root, path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode())


def main():
    with tempfile.TemporaryDirectory() as tmp:
        repo, new = os.path.join(tmp, "core"), os.path.join(tmp, "download")

        def git(*a):
            return subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode("utf-8", "replace")

        def run(tool, *a):
            r = subprocess.run([sys.executable, os.path.join(HERE, tool), *a], stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, env=dict(os.environ, GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t"))
            assert r.returncode == 0, r.stdout.decode()
            return r.stdout.decode()

        body = [f"line {i} of the file, long enough" for i in range(40)]
        enum = "enum AuraType\n{{\n    AURA_ONE = 1,\n{}}};\n"
        picture = b"BM\x01\x00\x00\r\n\x00\r\n" * 20
        base = {"CMakeLists.txt": "project(x)\n", "src/server/game/Unit.cpp": "\n".join(body) + "\n",
                "src/server/game/Old.cpp": "old file\n" * 9, "src/server/game/Auras.h": enum.format(""),
                "src/server/game/Same.cpp": "\n".join(body) + "\n", "modules/mod-a/a.cpp": "int a;\n",
                "modules/mod-a/run.sh": "#!/bin/sh\n", "modules/mod-a/pic.tga": picture, "upload-all.bat": "ours\n",
                "configs/world.conf": "a = 1\n"}
        os.makedirs(repo)
        git("init", "-q", "-b", "main")
        for p, d in base.items():
            put(repo, p, d)
        git("add", "-A", "-f")
        git("update-index", "--chmod=+x", "modules/mod-a/run.sh")
        git("commit", "-q", "-m", "base")
        git("branch", "fta-original")

        # Our side: Unit.cpp in two places, an aura number, a file FTA will delete.
        mine = list(body)
        mine[5], mine[30] = "OUR change at the top", "OUR change at the bottom"
        put(repo, "src/server/game/Unit.cpp", "\n".join(mine) + "\n")
        put(repo, "src/server/game/Auras.h", enum.format("    AURA_OURS = 2,\n"))
        put(repo, "src/server/game/Old.cpp", "old file\n" * 8 + "ours\n")
        put(repo, "src/server/game/Same.cpp", "\n".join(body[:39] + ["OUR last line of this file"]) + "\n")
        git("commit", "-q", "-a", "-m", "ours")
        checked_out = git("status", "--porcelain")

        # The download: Windows line ends, a clone's .git folder, build output, our module, a password file.
        theirs = list(body)
        theirs[5] = "THEIR change at the top"
        for p, d in base.items():
            if p not in ("src/server/game/Old.cpp", "upload-all.bat"):
                put(new, p, d if isinstance(d, bytes) else d.replace("\n", "\r\n"))
        put(new, "src/server/game/Unit.cpp", "\r\n".join(theirs) + "\r\n")
        put(new, "src/server/game/Auras.h", "enum AuraType\r\n{\r\n    AURA_ONE = 1,\r\n\r\n    AURA_THEIRS = 2,\r\n};\r\n")
        put(new, "src/server/game/Same.cpp", "\r\n".join(["THEIR first line of this file"] + body[1:]) + "\r\n")
        put(new, "modules/mod-b/.git/config", "x")
        put(new, "modules/mod-b/Büro \"b\".cpp".replace('"', "'"), "int b;\r\n")
        put(new, "modules/mod-coa-classes/x.cpp", "ours")
        put(new, "build/x.obj", "x")
        put(new, "configs/new.conf", "password")
        put(new, "Server.log", "x")

        listing = run("import_source.py", repo, new, "FTA 2")
        assert "Nothing was written" in listing and git("log", "--format=%s", "fta-original").split() == ["base"]
        assert "new.conf" in listing and "mod-coa-classes" in listing and ".git folder" in listing, listing
        run("import_source.py", repo, new, "FTA 2", "--commit")
        diff = set(git("-c", "core.quotepath=false", "diff", "--name-status", "main~1", "fta-original").split("\n")) - {""}
        assert diff == {"M\tsrc/server/game/Unit.cpp", "M\tsrc/server/game/Auras.h", "M\tsrc/server/game/Same.cpp",
                        "D\tsrc/server/game/Old.cpp", "A\tmodules/mod-b/Büro 'b'.cpp"}, diff
        assert "100755" in git("ls-tree", "fta-original", "modules/mod-a/run.sh")
        assert "\r" not in git("show", "fta-original:src/server/game/Unit.cpp")
        assert git("status", "--porcelain") == checked_out
        assert "No changes" in run("import_source.py", repo, new, "again", "--commit")

        report = run("overlap.py", repo)
        assert "`src/server/game/Unit.cpp`: 1 places" in report, report
        assert "ours `AURA_OURS`, FTA's `AURA_THEIRS`" in report, report
        assert "`src/server/game/Old.cpp`: deleted" in report, report
        assert "- `src/server/game/Same.cpp`" in report.split("Merged without help")[1], report
        assert git("status", "--porcelain") == checked_out
    print("ok")


if __name__ == "__main__":
    main()
