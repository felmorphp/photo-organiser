import time
import shutil
from pathlib import Path
from datetime import datetime, timedelta
from calendar import monthrange
from photo_organizer.database import _connect, update_photo_copied, update_photo_error

DB_PATH = Path(__file__).parent / "reset_photoorganizer.db"
LOG_PATH = Path(__file__).parent / "copy_by_calendar_week.log"

START_YEAR = 2026
END_YEAR = 2010
PAUSE_SECONDS = 3

WEEK_RANGES = [
    (1, 7),
    (8, 14),
    (15, 21),
    (22, 31),
]

def get_photos_for_range(year, month, day_start, day_end):
    start = datetime(year, month, day_start)
    last_day = monthrange(year, month)[1]
    day_end = min(day_end, last_day)
    end = datetime(year, month, day_end, 23, 59, 59)
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT * FROM photos
            WHERE status='todo' AND date_taken >= ? AND date_taken <= ?
            ORDER BY date_taken
            """,
            (start.isoformat(), end.isoformat())
        ).fetchall()
    return rows

def copy_photo_bin(photo):
    src = Path(photo["original_path"])
    dst = Path(photo["dest_path"])
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        if dst.stat().st_size != src.stat().st_size:
            raise Exception("File size does not match after copy")
        with dst.open("rb") as f:
            chunk = f.read(4096)
            if chunk == b"\x00" * len(chunk):
                raise Exception("File copied is all zeros")
        update_photo_copied(photo["id"], str(dst))
        return True, None
    except Exception as e:
        update_photo_error(photo["id"], str(e))
        return False, str(e)

def log_week(year, month, day_start, day_end, copied, errors):
    with LOG_PATH.open("a") as log:
        log.write(f"{year:04d}-{month:02d} days {day_start}-{day_end}: Copied {copied}, Errors {errors}\n")
    print(f"{year:04d}-{month:02d} days {day_start}-{day_end}: Copied {copied}, Errors {errors}")

def main():
    for year in range(START_YEAR, END_YEAR - 1, -1):
        for month in range(12, 0, -1):
            for day_start, day_end in WEEK_RANGES:
                photos = get_photos_for_range(year, month, day_start, day_end)
                copied = 0
                errors = 0
                if photos:
                    for photo in photos:
                        ok, err = copy_photo_bin(photo)
                        if ok:
                            copied += 1
                        else:
                            errors += 1
                log_week(year, month, day_start, day_end, copied, errors)
                time.sleep(PAUSE_SECONDS)
    print("\nFull custom week-by-week copy finished.")

if __name__ == "__main__":
    main()
