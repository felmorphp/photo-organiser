#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import shutil
from pathlib import Path
from datetime import datetime


# Configuracion para unidad first

from pathlib import Path
import shutil
import os

VIDEO_EXTENSIONS = {'.mp4', '.mov', '.avi', '.mkv', '.wmv', '.flv', '.mpeg', '.mpg', '.3gp'}
SOURCE_ROOT = Path('/Volumes/first/fotos')
DEST_DIR = Path('/Volumes/first/videos')

# Crear carpeta destino si no existe
DEST_DIR.mkdir(parents=True, exist_ok=True)

def get_unique_dest(dest_dir, filename):
    dest = dest_dir / filename
    if not dest.exists():
        return dest
    # Si existe, agregar sufijo incremental
    stem = dest.stem
    ext = dest.suffix
    i = 1
    while True:
        new_name = f"{stem}_dup{i}{ext}"
        new_dest = dest_dir / new_name
        if not new_dest.exists():
            return new_dest
        i += 1

def move_videos():
    count = 0
    for year in range(2026, 1999, -1):
        for month in range(1, 13):
            month_str = f"{month:02d}"
            videos_dir = SOURCE_ROOT / str(year) / month_str / 'videos'
            if not videos_dir.exists() or not videos_dir.is_dir():
                continue
            import uuid
            for filename in os.listdir(videos_dir):
                ext = Path(filename).suffix.lower()
                video_path = videos_dir / filename
                # Si es archivo oculto, darle nombre aleatorio
                if filename.startswith('.'):
                    random_name = f"hidden_{uuid.uuid4().hex}{ext}"
                    dest_path = get_unique_dest(DEST_DIR, random_name)
                elif ext in VIDEO_EXTENSIONS:
                    dest_path = get_unique_dest(DEST_DIR, filename)
                else:
                    continue
                try:
                    shutil.move(str(video_path), str(dest_path))
                    print(f"Movido: {video_path} -> {dest_path}")
                    count += 1
                except Exception as e:
                    print(f"Error moviendo {video_path}: {e}")
            # Eliminar carpeta 'videos' si queda vacia
            try:
                if videos_dir.exists() and not any(videos_dir.iterdir()):
                    videos_dir.rmdir()
                    print(f"Eliminada carpeta vacia: {videos_dir}")
                    # Intentar eliminar mes y ano si quedan vacias
                    month_dir = videos_dir.parent
                    year_dir = month_dir.parent
                    if month_dir.exists() and not any(month_dir.iterdir()):
                        month_dir.rmdir()
                        print(f"Eliminada carpeta vacia: {month_dir}")
                    if year_dir.exists() and not any(year_dir.iterdir()):
                        year_dir.rmdir()
                        print(f"Eliminada carpeta vacia: {year_dir}")
            except Exception as e:
                print(f"Error eliminando carpetas: {e}")
    print(f"Total de videos movidos: {count}")

if __name__ == "__main__":
    move_videos()
