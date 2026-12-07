import sqlite3
from pathlib import Path

db_path = Path("/Users/felipe/photo-organizer/reset_photoorganizer.db")

with sqlite3.connect(str(db_path)) as conn:
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    rows = conn.execute("""
        SELECT id, original_path, dest_path FROM photos
        WHERE status='todo' AND strftime('%Y', date_taken)='2019'
    """).fetchall()
    for row in rows:
        photo_id, orig, dest = row
        if not orig or not dest:
            continue
        # Comando dd robusto
        cmd = f'rm -f {dest!r} && dd if={orig!r} of={dest!r} bs=4M conv=fsync && sync && file {dest!r}'
        conn.execute("UPDATE photos SET cp_command=? WHERE id=?", (cmd, photo_id))
    conn.commit()
print("cp_command actualizado a dd para todas las fotos pendientes de 2019.")
