"""Applies worldimport.py's SQL to FTA's world database, after a backup of every table it changes.

    python worldapply.py <FTA worldserver.conf> <coa_world_import.sql>

The connection comes from WorldDatabaseInfo in <FTA worldserver.conf>; the password goes only into a temp
option file that is deleted afterwards. The backup (backup_world_<time>.sql, next to the SQL file) holds
the whole of each table the import touches; restore it with the mysql client if needed. The import runs
as one transaction: if a statement fails, nothing of it stays. Restart the worldserver afterwards.
"""

import os
import re
import subprocess
import sys
import tempfile
import time


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    conf_path, sql_path = sys.argv[1:]
    conf = open(conf_path, encoding="utf-8", errors="replace").read()
    m = re.search(r'^\s*WorldDatabaseInfo\s*=\s*"([^"]*)"', conf, re.M)
    if not m:
        raise SystemExit("no WorldDatabaseInfo in " + conf_path)
    host, port, user, pw, db = (m.group(1).split(";") + [""] * 5)[:5]
    bin_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(conf_path))), "mysql", "bin")

    def tool(name):
        exe = os.path.join(bin_dir, name + ".exe")
        return exe if os.path.exists(exe) else name

    sql = open(sql_path, encoding="utf-8").read()
    tables = sorted(set(re.findall(r"^DELETE FROM `([a-z_]+)`", sql, re.M)))
    if not tables:
        raise SystemExit("no tables in " + sql_path)

    fd, opt = tempfile.mkstemp(suffix=".cnf")
    with os.fdopen(fd, "w") as f:
        f.write(f"[client]\nhost={host}\nport={port}\nuser={user}\npassword={pw}\n")
    try:
        backup = os.path.join(os.path.dirname(os.path.abspath(sql_path)),
                              time.strftime("backup_world_%Y%m%d_%H%M%S.sql"))
        print("backing up", len(tables), "tables to", backup)
        with open(backup, "wb") as out:
            r = subprocess.run([tool("mysqldump"), f"--defaults-extra-file={opt}", "--single-transaction",
                                "--default-character-set=utf8mb4", "--skip-triggers", db] + tables,
                               stdout=out, stderr=subprocess.PIPE)
        if r.returncode or os.path.getsize(backup) == 0:
            raise SystemExit("backup failed, nothing applied:\n" + r.stderr.decode("utf-8", "replace"))
        print("applying", sql_path)
        with open(sql_path, "rb") as src:
            r = subprocess.run([tool("mysql"), f"--defaults-extra-file={opt}", "--default-character-set=utf8mb4", db],
                               stdin=src, stderr=subprocess.PIPE)
        if r.returncode:
            raise SystemExit("import failed, rolled back:\n" + r.stderr.decode("utf-8", "replace"))
        print("done. Restart the worldserver.")
    finally:
        os.remove(opt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
