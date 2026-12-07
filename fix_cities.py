"""Strip city suffix from dest_path and cp_command for all photos."""
import re
import shlex
import sqlite3
from pathlib import Path

DB = "photo_organizer.db"
conn = sqlite3.connect(DB)
conn.row_factory = sqlite3.Row

rows = conn.execute(
    "SELECT id, original_path, dest_path FROM photos "
    "WHERE city IS NOT NULL AND dest_path IS NOT NULL"
).fetchall()
print(f"Photos with city suffix to fix: {len(rows)}")

fixed = 0
for r in rows:
    dp = r["dest_path"]
    p = Path(dp)
    m = re.match(r"^(\d+)_[^.]+(\.\w+)$", p.name)
    if m:
        new_name = m.group(1) + m.group(2)
        new_dp = str(p.parent / new_name)
        new_cmd = "cp -pn {} {}".format(
            shlex.quote(r["original_path"]), shlex.quote(new_dp)
        )
        conn.execute(
            "UPDATE photos SET dest_path=?, cp_command=?, city=NULL WHERE id=?",
            (new_dp, new_cmd, r["id"]),
        )
        fixed += 1

conn.execute("UPDATE photos SET city=NULL WHERE city IS NOT NULL")
conn.commit()
conn.close()
print(f"Fixed {fixed} dest_paths, cleared all city values")
