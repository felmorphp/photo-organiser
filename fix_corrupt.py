"""Check all copied photos for corruption (zero-header from broken cp -p run)."""
import sqlite3
from pathlib import Path

DB = "photo_organizer.db"
c = sqlite3.connect(DB)
c.row_factory = sqlite3.Row

# Check ALL copied files, not just 2020
rows = c.execute(
    "SELECT id, dest_path, size_bytes, original_path FROM photos WHERE status='copied'"
).fetchall()
print(f"Total copied files to check: {len(rows)}")

corrupt_ids = []
ok = 0
missing = 0

for i, r in enumerate(rows):
    dp = r["dest_path"]
    if not dp or not Path(dp).exists():
        missing += 1
        continue
    with open(dp, "rb") as f:
        header = f.read(4)
    if header == b"\x00\x00\x00\x00":
        corrupt_ids.append(r["id"])
    else:
        ok += 1
    if (i + 1) % 1000 == 0:
        print(f"  checked {i+1}/{len(rows)}...", flush=True)

print(f"\nOK: {ok} | Corrupt: {len(corrupt_ids)} | Missing: {missing}")

if corrupt_ids:
    # Delete corrupt dest files and reset status to 'todo'
    for cid in corrupt_ids:
        row = c.execute("SELECT dest_path FROM photos WHERE id=?", (cid,)).fetchone()
        dp = row["dest_path"]
        if dp and Path(dp).exists():
            Path(dp).unlink()
        c.execute("UPDATE photos SET status='todo', error_msg=NULL WHERE id=?", (cid,))
    c.commit()
    print(f"Deleted {len(corrupt_ids)} corrupt files from stick, reset to 'todo' for re-copy")

c.close()
