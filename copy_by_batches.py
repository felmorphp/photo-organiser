import time
import shutil
from pathlib import Path
from photo_organizer.database import _connect, update_photo_copied, update_photo_error, set_db_path

DB_PATH = Path("/Users/felipe/photo-organizer/reset_photoorganizer.db")
LOG_PATH = Path(__file__).parent / "copy_by_batches.log"
BATCH_SIZE = 150
PAUSE_SECONDS = 3

set_db_path(DB_PATH)

def get_next_batch():
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT * FROM photos
            WHERE status='todo'
            ORDER BY date_taken DESC
            LIMIT ?
            """,
            (BATCH_SIZE,)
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
        return True, str(dst.parent)
    except Exception as e:
        update_photo_error(photo["id"], str(e))
        return False, str(e)

def log_batch(batch_num, copied, errors, error_files):
    # Si hubo copiados, error_files es [(None, last_copied_folder)], si no, puede contener errores
    last_folder = None
    if copied > 0 and error_files and error_files[0][1]:
        last_folder = error_files[0][1]
    with LOG_PATH.open("a") as log:
        log.write(f"Batch {batch_num}: Copied {copied}")
        if last_folder:
            log.write(f", Last folder: {last_folder}")
        log.write("\n")
    print(f"Batch {batch_num}: Copied {copied}")
    if last_folder:
        print(f"  Last folder: {last_folder}")

def main():
    batch_num = 1
    while True:
        photos = get_next_batch()
        if not photos:
            break
        copied = 0
        last_copied_folder = None
        errors = 0
        error_files = []
        for photo in photos:
            ok, info = copy_photo_bin(photo)
            if ok:
                copied += 1
                last_copied_folder = info
            else:
                errors += 1
                error_files.append((photo["filename"], info))
        log_batch(batch_num, copied, errors, error_files if copied == 0 else [(None, last_copied_folder)])
        batch_num += 1
        time.sleep(PAUSE_SECONDS)
    print("\nAll batches copied.")

if __name__ == "__main__":
    main()
