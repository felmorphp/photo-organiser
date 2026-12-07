import time
import shutil
from pathlib import Path
import sqlite3

DB_PATH = Path(__file__).parent / 'reset_photoorganizer.db'
LOG_PATH = Path(__file__).parent / 'copy_videos_by_batches.log'
BATCH_SIZE = 10
PAUSE_SECONDS = 3

def get_next_batch():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """
        SELECT * FROM videos
        WHERE status='todo'
        ORDER BY date_taken DESC
        LIMIT ?
        """,
        (BATCH_SIZE,)
    ).fetchall()
    conn.close()
    return rows

def update_video_copied(video_id, dest_path):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "UPDATE videos SET status='copied', dest_path=? WHERE id=?",
        (dest_path, video_id)
    )
    conn.commit()
    conn.close()

def update_video_error(video_id, msg):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "UPDATE videos SET status='error', error_msg=? WHERE id=?",
        (msg, video_id)
    )
    conn.commit()
    conn.close()

def copy_video_bin(video):
    src = Path(video['original_path'])
    dst = Path(video['dest_path'])
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        if dst.stat().st_size != src.stat().st_size:
            raise Exception("File size does not match after copy")
        update_video_copied(video['id'], str(dst))
        return True, str(dst.parent)
    except Exception as e:
        update_video_error(video['id'], str(e))
        return False, str(e)

def log_batch(batch_num, copied, errors, last_folder):
    with LOG_PATH.open("a") as log:
        log.write(f"Batch {batch_num}: Copied {copied}, Errors {errors}, Last folder: {last_folder}\n")
    print(f"Batch {batch_num}: Copied {copied}, Errors {errors}")
    if last_folder:
        print(f"  Last folder: {last_folder}")

def main():
    batch_num = 1
    while True:
        batch = get_next_batch()
        if not batch:
            print("All batches copied.")
            break
        copied = 0
        errors = 0
        last_folder = None
        for video in batch:
            ok, info = copy_video_bin(video)
            if ok:
                copied += 1
                last_folder = info
            else:
                errors += 1
        log_batch(batch_num, copied, errors, last_folder)
        batch_num += 1
        time.sleep(PAUSE_SECONDS)

if __name__ == "__main__":
    main()
