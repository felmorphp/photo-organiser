import time
import shutil
from pathlib import Path
from photo_organizer.database import _connect, update_photo_copied, update_photo_error

DB_PATH = Path(__file__).parent / "reset_photoorganizer.db"
LOG_PATH = Path(__file__).parent / "copy_by_week.log"

START_YEAR = 2026
END_YEAR = 2000
WEEKS = ["W4", "W3", "W2", "W1"]
MONTHS = list(range(3, 0, -1))


def get_photos_for_week(year, month, week):
    week_folder = f"{year:04d}/{month:02d}/{week}"
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT * FROM photos
            WHERE status='todo' AND dest_path LIKE ?
            ORDER BY date_taken
            """,
            (f"%{week_folder}%",)
        ).fetchall()
    return rows


def copy_photo_bin(photo):
    src = Path(photo["original_path"])
    dst = Path(photo["dest_path"])
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        # Check that the size matches and file is not all zeros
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


def log_week(year, month, week, copied, errors):
    with LOG_PATH.open("a") as log:
        log.write(f"{year:04d}-{month:02d}-{week}: Copiadas {copied}, Errores {errors}\n")
    print(f"{year:04d}-{month:02d}-{week}: Copiadas {copied}, Errores {errors}")


def main():
    for year in range(START_YEAR, END_YEAR - 1, -1):
        for month in MONTHS:
            for week in WEEKS:
                photos = get_photos_for_week(year, month, week)
                if not photos:
                    continue
                copied = 0
                errors = 0
                for photo in photos:
                    ok, err = copy_photo_bin(photo)
                    if ok:
                        copied += 1
                    else:
                        errors += 1
                log_week(year, month, week, copied, errors)
                time.sleep(3)
    print("\nCopia por semanas finalizada.")

if __name__ == "__main__":
    main()
