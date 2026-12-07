import os
from pathlib import Path
from pymediainfo import MediaInfo
from datetime import datetime
from photo_organizer import database

def get_video_duration(filepath):
    # Devuelve la duracion en segundos usando pymediainfo
    try:
        media_info = MediaInfo.parse(filepath)
        for track in media_info.tracks:
            if track.track_type == 'Video' and track.duration:
                return float(track.duration) / 1000.0  # ms a segundos
        return 0
    except Exception:
        return 0

VIDEO_EXTENSIONS = {'.mp4', '.mov', '.avi', '.mkv', '.wmv', '.flv', '.webm', '.mts', '.m2ts'}

SOURCE_DIR = Path('/Volumes/second/032026/bck')
DEST_ROOT = Path('/Volumes/first/fotos')
DB_PATH = Path(__file__).parent / 'reset_photoorganizer.db'
database.DB_PATH = DB_PATH

BATCH_SIZE = 10
LOG_PATH = Path(__file__).parent / 'scan_videos.log'

def insert_video(filename, original_path, dest_path, date_taken, duration, size_bytes, status='todo'):
    with database._connect() as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO videos
            (filename, original_path, dest_path, date_taken, duration, size_bytes, status)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (filename, original_path, dest_path, date_taken, duration, size_bytes, status)
        )

def scan_videos():
    found = 0
    for dirpath, dirs, filenames in os.walk(SOURCE_DIR):
        dirs[:] = [d for d in dirs if not d.startswith('.')]
        for fname in sorted(filenames):
            ext = Path(fname).suffix.lower()
            if ext not in VIDEO_EXTENSIONS:
                continue
            full_path = Path(dirpath) / fname
            duration = get_video_duration(full_path)
            if duration < 20:
                continue
            stat = full_path.stat()
            size_bytes = stat.st_size
            # Fecha de creacion
            date_taken = datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d')
            year = date_taken[:4]
            month = date_taken[5:7]
            dest_folder = DEST_ROOT / year / month / 'videos'
            dest_folder.mkdir(parents=True, exist_ok=True)
            dest_name = f"video1_date_{date_taken.replace('-', '_')}" + ext
            dest_path = dest_folder / dest_name
            insert_video(fname, str(full_path), str(dest_path), date_taken, int(duration), size_bytes)
            found += 1
    return found

def main():
    print(f"Escaneando videos en {SOURCE_DIR}")
    count = scan_videos()
    print(f"Escaneo completo. {count} videos anadidos a la base de datos.")
    with LOG_PATH.open('a') as log:
        log.write(f"Scan: {count} videos anadidos. Ultima carpeta: {datetime.now()}\n")

if __name__ == "__main__":
    main()
