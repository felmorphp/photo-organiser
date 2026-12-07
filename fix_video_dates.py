import sqlite3
from pathlib import Path
from pymediainfo import MediaInfo
from datetime import datetime

DB_PATH = Path(__file__).parent / 'reset_photoorganizer.db'
DEST_ROOT = Path('/Volumes/first/fotos')

VIDEO_EXTENSIONS = {'.mp4', '.mov', '.avi', '.mkv', '.wmv', '.flv', '.webm', '.mts', '.m2ts'}

def get_video_date(filepath):
    # Intenta extraer la fecha de creacion real del video de los metadatos
    try:
        media_info = MediaInfo.parse(filepath)
        for track in media_info.tracks:
            # QuickTime/MP4
            if hasattr(track, 'encoded_date') and track.encoded_date:
                return track.encoded_date
            if hasattr(track, 'tagged_date') and track.tagged_date:
                return track.tagged_date
            if hasattr(track, 'other_creation_date') and track.other_creation_date:
                return track.other_creation_date[0]
            if hasattr(track, 'recorded_date') and track.recorded_date:
                return track.recorded_date
        return None
    except Exception:
        return None

def parse_date(date_str):
    # Intenta extraer YYYY-MM-DD de los formatos comunes
    if not date_str:
        return None
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S.%fZ", "%a %b %d %H:%M:%S %Y"):
        try:
            return datetime.strptime(date_str[:19], fmt).strftime('%Y-%m-%d')
        except Exception:
            continue
    # fallback: solo anio-mes-dia si lo contiene
    import re
    m = re.search(r'(\\d{4}-\\d{2}-\\d{2})', date_str)
    if m:
        return m.group(1)
    return None

def main():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute("SELECT id, filename, original_path, dest_path, date_taken FROM videos WHERE status='todo'")
    rows = cur.fetchall()
    updated = 0
    for row in rows:
        orig = Path(row['original_path'])
        if not orig.exists():
            continue
        date_str = get_video_date(orig)
        date_taken = parse_date(date_str) or row['date_taken']
        if not date_taken:
            # fallback: fecha de modificacion
            date_taken = datetime.fromtimestamp(orig.stat().st_mtime).strftime('%Y-%m-%d')
        year = date_taken[:4]
        month = date_taken[5:7]
        ext = orig.suffix.lower()
        dest_folder = DEST_ROOT / year / month / 'videos'
        dest_folder.mkdir(parents=True, exist_ok=True)
        dest_name = f"video{row['id']}_date_{date_taken.replace('-', '_')}" + ext
        dest_path = dest_folder / dest_name
        # Actualizar en la base de datos
        cur.execute("UPDATE videos SET date_taken=?, dest_path=? WHERE id=?", (date_taken, str(dest_path), row['id']))
        updated += 1
    conn.commit()
    print(f"Actualizados {updated} videos con fecha y destino correctos.")

if __name__ == "__main__":
    main()
