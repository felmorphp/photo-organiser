#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sqlite3
from pathlib import Path

# Carpeta destino para los scripts
SCRIPTS_DIR = Path("/Users/felipe/photo-organizer/fix_2019_sh")
SCRIPTS_DIR.mkdir(exist_ok=True)

## Configuracion de la base de datos
DB_PATH = Path("/Users/felipe/photo-organizer/reset_photoorganizer.db")

# Semanas de diciembre 2019
weeks = [
    ("12", "W1"),
    ("12", "W2"),
    ("12", "W3"),
    ("12", "W4"),
]

with sqlite3.connect(str(DB_PATH)) as conn:
    conn.row_factory = sqlite3.Row
    for month, week in weeks:
        script_path = SCRIPTS_DIR / f"fix_12_2019_{week.lower()}.sh"
        with script_path.open("w") as sh:
            sh.write("#!/bin/bash\n")
            sh.write(f"# Copia binaria dd para diciembre 2019 semana {week}\n\n")
            rows = conn.execute(
                """
                SELECT original_path, dest_path FROM photos
                WHERE status='todo'
                  AND strftime('%Y', date_taken)='2019'
                  AND strftime('%m', date_taken)='12'
                  AND (
                    (strftime('%d', date_taken) BETWEEN '01' AND '07' AND ?='W1') OR
                    (strftime('%d', date_taken) BETWEEN '08' AND '14' AND ?='W2') OR
                    (strftime('%d', date_taken) BETWEEN '15' AND '21' AND ?='W3') OR
                    (strftime('%d', date_taken) BETWEEN '22' AND '31' AND ?='W4')
                  )
                ORDER BY date_taken, dest_path
                """,
                (week, week, week, week)
            ).fetchall()
            for row in rows:
                orig = row["original_path"]
                dest = row["dest_path"]
                if orig and dest:
                    sh.write(f'rm -f {dest!r} && dd if={orig!r} of={dest!r} bs=4M conv=fsync && sync && file {dest!r}\n')
        script_path.chmod(0o755)
print("Scripts de diciembre 2019 generados en fix_2019_sh/")
