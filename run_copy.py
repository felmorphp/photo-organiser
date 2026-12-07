"""Run the copy process with progress output."""
import time
import sys
sys.path.insert(0, ".")

from photo_organizer.database import init_db, _connect
from photo_organizer.copier import copy_photos

init_db()

with _connect() as c:
    pending = c.execute("SELECT COUNT(*) FROM photos WHERE status='todo'").fetchone()[0]
print(f"Starting copy of {pending} photos to /Volumes/helper512/fotos ...", flush=True)

copied_count = [0]
error_count = [0]
t0 = time.time()

def progress(filename, status, detail):
    if status == "copied":
        copied_count[0] += 1
        if copied_count[0] % 500 == 0:
            elapsed = time.time() - t0
            print(f"  [{copied_count[0]} copied, {error_count[0]} errors] {elapsed:.0f}s ? {filename}", flush=True)
    elif status == "error":
        error_count[0] += 1
        print(f"  ERROR #{error_count[0]}: {filename} ? {detail}", flush=True)

result = copy_photos(dest_dir="/Volumes/helper512/fotos", progress_cb=progress)

elapsed = time.time() - t0
print(f"\nDone in {elapsed:.0f}s", flush=True)
print(f"  Copied:  {result['copied']}", flush=True)
print(f"  Errors:  {result['errors']}", flush=True)
print(f"  Skipped: {result['skipped']}", flush=True)
