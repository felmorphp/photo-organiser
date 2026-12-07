#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sqlite3
import subprocess
from pathlib import Path

DB_PATH = Path("/Users/felipe/photo-organizer/reset_photoorganizer.db")
LOG_PATH = Path("/Users/felipe/photo-organizer/copy_conflict_dd.log")
BATCH_SIZE = 50
PAUSE_SECONDS = 1

def get_conflict_photos():
    with sqlite3.connect(str(DB_PATH)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT id, original_path, dest_path FROM photos
            WHERE status='todo' AND strftime('%Y', date_taken)='2019'
            ORDER BY date_taken DESC
            LIMIT ?
            """,
            (BATCH_SIZE,)
        ).fetchall()
    return rows

def mark_copied(photo_id, dest_path):
    with sqlite3.connect(str(DB_PATH)) as conn:
        conn.execute(
            "UPDATE photos SET status='copied', dest_path=? WHERE id=?",
            (dest_path, photo_id),
        )
        conn.commit()

def mark_error(photo_id, msg):
    with sqlite3.connect(str(DB_PATH)) as conn:
        conn.execute(
            "UPDATE photos SET status='error', error_msg=? WHERE id=?",
            (msg, photo_id),
        )
        conn.commit()

def log_result(batch_num, copied, errors):
    with LOG_PATH.open("a") as log:
        log.write(f"Batch {batch_num}: Copied {copied}, Errors {errors}\n")
    print(f"Batch {batch_num}: Copied {copied}, Errors {errors}")

def copy_with_dd(src, dst):
    cmd = f'rm -f {dst!r} && dd if={src!r} of={dst!r} bs=4M conv=fsync && sync && file {dst!r}'
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    return result.returncode, result.stdout, result.stderr

def main():
    batch_num = 1
    while True:
        photos = get_conflict_photos()
        if not photos:
            break
        copied = 0
        errors = 0
        for photo in photos:
            src = photo["original_path"]
            dst = photo["dest_path"]
            photo_id = photo["id"]
            if not src or not dst:
                mark_error(photo_id, "missing src or dst")
                errors += 1
                continue
            ret, out, err = copy_with_dd(src, dst)
            if ret == 0:
                mark_copied(photo_id, dst)
                copied += 1
            else:
                mark_error(photo_id, err or out)
                errors += 1
        log_result(batch_num, copied, errors)
        batch_num += 1
        import time; time.sleep(PAUSE_SECONDS)
    print("Proceso terminado.")

if __name__ == "__main__":
    main()
