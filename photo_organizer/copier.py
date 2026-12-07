"""
copier.py
----------
Execute the pre-computed cp commands stored in the database.

The scanner already filled dest_path and cp_command for every photo,
so this module simply:
  1. Pre-creates the destination directories.
  2. Runs each cp command via subprocess.
  3. Marks the row as 'copied' or 'error'.
"""

import subprocess
from pathlib import Path
from typing import Callable, Optional

from .database import get_pending_photos, update_photo_copied, update_photo_error

DEFAULT_DEST = "/Volumes/helper512/fotos"


def prebuild_folders(dest_root: Path) -> int:
    """
    Pre-create every destination folder needed by pending photos.
    Reads dest_path from the database ? no path recomputation.
    Returns the number of unique folders created.
    """
    photos = get_pending_photos()
    seen: set = set()
    for photo in photos:
        dp = photo["dest_path"]
        if not dp:
            continue
        folder = str(Path(dp).parent)
        if folder not in seen:
            Path(folder).mkdir(parents=True, exist_ok=True)
            seen.add(folder)
    return len(seen)


def copy_photos(
    dest_dir: str = DEFAULT_DEST,
    progress_cb: Optional[Callable] = None,
) -> dict:
    """
    Execute the stored cp_command for every photo with status='todo'.

    Returns:
        dict with keys: copied, errors, skipped
    """
    dest_root = Path(dest_dir).expanduser().resolve()
    dest_root.mkdir(parents=True, exist_ok=True)

    # Pre-build the folder tree before launching copies
    prebuild_folders(dest_root)

    photos   = get_pending_photos()
    counters = {"copied": 0, "errors": 0, "skipped": 0}

    for photo in photos:
        photo_id = photo["id"]
        cp_cmd   = photo["cp_command"]
        dp       = photo["dest_path"]

        if not cp_cmd or not dp:
            update_photo_error(photo_id, "missing cp_command or dest_path")
            counters["errors"] += 1
            continue

        src = Path(photo["original_path"])
        if not src.exists():
            update_photo_error(photo_id, "source file not found")
            counters["errors"] += 1
            if progress_cb:
                progress_cb(photo["filename"], "error", "source not found")
            continue

        try:
            # Ensure parent dir exists (prebuild should have done this)
            Path(dp).parent.mkdir(parents=True, exist_ok=True)
            result = subprocess.run(cp_cmd, shell=True, capture_output=True, text=True)
            if result.returncode != 0:
                # cp -n returns 1 if dest exists, or -p fails on exFAT ACLs;
                # if the dest file exists and matches source size, count as OK.
                dest_p = Path(dp)
                if dest_p.exists() and dest_p.stat().st_size == src.stat().st_size:
                    pass  # file is fine, fall through to mark copied
                else:
                    raise RuntimeError(result.stderr.strip() or f"cp exited {result.returncode}")
            update_photo_copied(photo_id, dp)
            counters["copied"] += 1
            if progress_cb:
                progress_cb(photo["filename"], "copied", dp)
        except Exception as exc:
            update_photo_error(photo_id, str(exc))
            counters["errors"] += 1
            if progress_cb:
                progress_cb(photo["filename"], "error", str(exc))

    return counters
