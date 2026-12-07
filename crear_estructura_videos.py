import os
from pathlib import Path

 # Directorio raiz de destino para videos
DEST_ROOT = Path("/Volumes/first/fotos")

with open("video_folders.txt") as f:
    for line in f:
        year, month = line.strip().split("|")
        video_dir = DEST_ROOT / year / month / "videos"
        video_dir.mkdir(parents=True, exist_ok=True)
        print(f"Creada carpeta: {video_dir}")
