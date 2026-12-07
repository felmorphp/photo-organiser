import sqlite3
from pathlib import Path

db_path = Path(__file__).parent.parent / "photo_organizer.db"
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

# Contar fotos desde el año 2000 en adelante
cursor.execute("SELECT COUNT(*) FROM photos WHERE strftime('%Y', date_taken) >= '2000'")
count = cursor.fetchone()[0]
print(f"Fotos desde 2000 en adelante: {count}")

# Listar años, meses y semanas únicos
cursor.execute("SELECT DISTINCT strftime('%Y', date_taken) as year FROM photos WHERE year >= '2000' ORDER BY year")
years = cursor.fetchall()
print("Años:", [y[0] for y in years])

cursor.execute("SELECT DISTINCT strftime('%Y-%m', date_taken) as ym FROM photos WHERE ym >= '2000-01' ORDER BY ym")
months = cursor.fetchall()
print("Meses:", [m[0] for m in months[:10]], "...")

cursor.execute("SELECT DISTINCT strftime('%Y-W%W', date_taken) as yw FROM photos WHERE yw >= '2000-W00' ORDER BY yw")
weeks = cursor.fetchall()
print("Semanas:", [w[0] for w in weeks[:10]], "...")

conn.close()
