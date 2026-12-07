import sqlite3
from pathlib import Path

db_path = Path(__file__).parent.parent / "photo_organizer.db"
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

# Resumen por año
years = [str(y) for y in range(2000, 2027)]
print(f"{'Año':<8}{'TODO':>8}{'COPIED':>10}{'ERROR':>8}")
for year in years:
    cursor.execute("SELECT COUNT(*) FROM photos WHERE status='todo' AND strftime('%Y', date_taken)=?", (year,))
    todo = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM photos WHERE status='copied' AND strftime('%Y', date_taken)=?", (year,))
    copied = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM photos WHERE status='error' AND strftime('%Y', date_taken)=?", (year,))
    error = cursor.fetchone()[0]
    print(f"{year:<8}{todo:>8}{copied:>10}{error:>8}")

# Última foto copiada
def last_copied():
    cursor.execute("SELECT dest_path FROM photos WHERE status='copied' ORDER BY date_taken DESC, filename DESC LIMIT 1")
    row = cursor.fetchone()
    if row:
        print(f"Última foto copiada: {row[0]}")
    else:
        print("No hay fotos copiadas aún.")

last_copied()
conn.close()
