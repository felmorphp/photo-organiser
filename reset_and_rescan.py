"""
reset_and_rescan.py
------------------
Script to reset the photo-organizer workflow:
- Creates a new SQLite database with the same schema as photo_organizer.db
- Scans the source directory, extracts metadata, and populates the new DB
"""

import os
from pathlib import Path
from photo_organizer import database
from photo_organizer.scanner import scan_directory

# CONFIGURATION
SOURCE_DIR = Path("/Volumes/second/032026/bck/mega")  # Ruta de origen correcta
DEST_ROOT = Path("/Volumes/first/fotos")  # Ruta de destino correcta
DB_PATH = Path(__file__).parent / "reset_photoorganizer.db"


def main():
    # Usar base de datos existente
    print(f"Usando base de datos existente en {DB_PATH}")
    database.DB_PATH = DB_PATH  # Override DB path for this run

    # 2. Scan source and populate DB
    print(f"Scanning source: {SOURCE_DIR}")
    count = scan_directory(str(SOURCE_DIR), str(DEST_ROOT))
    print(f"Scan complete. {count} photos added to the database.")

if __name__ == "__main__":
    main()
