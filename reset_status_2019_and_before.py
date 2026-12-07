#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sqlite3
from pathlib import Path

db_path = Path("/Users/felipe/photo-organizer/reset_photoorganizer.db")

with sqlite3.connect(str(db_path)) as conn:
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    # Cambia a 'todo' todas las fotos de 2019 y anteriores con status distinto
    updated = conn.execute("""
        UPDATE photos
        SET status='todo', error_msg=NULL
        WHERE (strftime('%Y', date_taken) <= '2019') AND status!='todo'
    """).rowcount
    conn.commit()
print(f"Fotos de 2019 y anteriores puestas en estado 'todo': {updated}")
