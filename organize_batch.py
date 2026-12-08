#!/usr/bin/env python3
"""
organize_batch.py
-----------------
Scan and copy a new batch of photos and videos from a source folder into the
organized destination structure on /Volumes/first/fotos, tracking everything in
reset_photoorganizer.db.

Structure:
  Photos: <dest>/YYYY/MM/W1..W4/<n>.<ext>
  Videos: <dest>/YYYY/MM/videos/video<n>_date_YYYY_MM_DD.<ext>  (duration >= 20s)

Usage:
  /usr/local/bin/python3 organize_batch.py --source /Volumes/second/122026 --dry-run
  /usr/local/bin/python3 organize_batch.py --source /Volumes/second/122026
"""

import argparse
import os
import re
import shutil
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional, Tuple

from pymediainfo import MediaInfo

from photo_organizer import database
from photo_organizer.paths import build_cp_command, numbered_name, week_label
from photo_organizer.geo import city_from_image
from photo_organizer.scanner import SUPPORTED_EXTENSIONS, _extract_meta

VIDEO_EXTENSIONS = {
    ".mp4", ".mov", ".avi", ".mkv", ".wmv", ".flv", ".webm", ".mts", ".m2ts",
}

DEFAULT_DEST = "/Volumes/first/fotos"
DEFAULT_DB = str(Path(__file__).parent / "reset_photoorganizer.db")


# -- Helpers ------------------------------------------------------------------

def _photo_folder(dest_root: Path, date_taken: Optional[datetime]) -> Path:
    if date_taken:
        return dest_root / date_taken.strftime("%Y") / date_taken.strftime("%m") / week_label(date_taken.day)
    return dest_root / "Unknown" / "00" / "W0"


def _seed_photo_counters(conn: sqlite3.Connection, dest_root: Path) -> Dict[str, int]:
    """
    Build {folder_str: max_index} from existing DB rows so new photos always
    continue numbering after existing entries without colliding.
    """
    prefix = str(dest_root).rstrip("/") + "/"
    counts: Dict[str, int] = {}
    rows = conn.execute(
        "SELECT dest_path FROM photos WHERE dest_path IS NOT NULL"
    ).fetchall()
    for row in rows:
        dp = row["dest_path"]
        if not dp or not dp.startswith(prefix):
            continue
        p = Path(dp)
        folder = str(p.parent)
        m = re.match(r"^(\d+)", p.stem)
        val = int(m.group(1)) if m else 0
        counts[folder] = max(counts.get(folder, 0), val)
    return counts


def _disk_max_photo_index(folder: Path) -> int:
    if not folder.exists():
        return 0
    best = 0
    for entry in os.listdir(folder):
        if entry.startswith("."):
            continue
        m = re.match(r"^(\d+)", Path(entry).stem)
        if m:
            best = max(best, int(m.group(1)))
    return best


def _seed_video_counters(conn: sqlite3.Connection, dest_root: Path) -> Dict[str, int]:
    """
    Build {folder_str: max_video_index} from existing DB rows.
    """
    prefix = str(dest_root).rstrip("/") + "/"
    counts: Dict[str, int] = {}
    rows = conn.execute(
        "SELECT dest_path FROM videos WHERE dest_path IS NOT NULL"
    ).fetchall()
    for row in rows:
        dp = row["dest_path"]
        if not dp or not dp.startswith(prefix):
            continue
        p = Path(dp)
        folder = str(p.parent)
        m = re.match(r"^video(\d+)_", p.name, re.IGNORECASE)
        val = int(m.group(1)) if m else 0
        counts[folder] = max(counts.get(folder, 0), val)
    return counts


def _disk_max_video_index(folder: Path) -> int:
    if not folder.exists():
        return 0
    best = 0
    for entry in os.listdir(folder):
        if entry.startswith("."):
            continue
        m = re.match(r"^video(\d+)_", entry, re.IGNORECASE)
        if m:
            best = max(best, int(m.group(1)))
    return best


def _extract_valid_date_str(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", str(raw))
    if not m:
        return None
    year, month, day = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if 1995 <= year <= 2099 and 1 <= month <= 12 and 1 <= day <= 31:
        try:
            datetime(year, month, day)
            return f"{year:04d}-{month:02d}-{day:02d}"
        except ValueError:
            return None
    return None


def _filename_date_str(filepath: Path) -> Optional[str]:
    for pat in (r"(\d{4})(\d{2})(\d{2})", r"(\d{4})-(\d{2})-(\d{2})"):
        m = re.search(pat, filepath.stem)
        if m:
            year, month, day = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if 1995 <= year <= 2099:
                try:
                    datetime(year, month, day)
                    return f"{year:04d}-{month:02d}-{day:02d}"
                except ValueError:
                    pass
    return None


def _video_info(filepath: Path) -> Tuple[float, str]:
    """Return (duration_seconds, date_taken_YYYY_MM_DD)."""
    duration = 0.0
    meta_date: Optional[str] = None
    try:
        mi = MediaInfo.parse(filepath)
        general_dur = 0.0
        for track in mi.tracks:
            if track.track_type == "Video" and track.duration:
                duration = float(track.duration) / 1000.0
            elif track.track_type == "General" and track.duration:
                general_dur = float(track.duration) / 1000.0
            if not meta_date:
                for attr in ("encoded_date", "tagged_date", "recorded_date"):
                    val = getattr(track, attr, None)
                    parsed = _extract_valid_date_str(val)
                    if parsed:
                        meta_date = parsed
                        break
                if not meta_date:
                    ocd = getattr(track, "other_creation_date", None)
                    if ocd and isinstance(ocd, list):
                        meta_date = _extract_valid_date_str(ocd[0])
        if duration == 0.0 and general_dur > 0.0:
            duration = general_dur
    except Exception:
        pass

    date_taken = (
        meta_date
        or _filename_date_str(filepath)
        or datetime.fromtimestamp(filepath.stat().st_mtime).strftime("%Y-%m-%d")
    )
    return duration, date_taken


def _copy_verified(src: Path, dst: Path, check_nonzero: bool = True) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    src_size = src.stat().st_size
    dst_size = dst.stat().st_size
    if dst_size != src_size:
        raise RuntimeError(f"Size mismatch after copy: src={src_size}, dst={dst_size}")
    if check_nonzero and src_size > 0:
        with dst.open("rb") as f:
            chunk = f.read(4096)
            if chunk == b"\x00" * len(chunk):
                raise RuntimeError("Copied file starts with all zeros")


# -- Main workflow ------------------------------------------------------------

def run_organize(
    source_dir: str,
    dest_dir: str = DEFAULT_DEST,
    db_path: str = DEFAULT_DB,
    min_video_seconds: float = 20.0,
    min_short_video_seconds: float = 8.0,
    batch_size_photos: int = 150,
    batch_size_videos: int = 10,
    pause_seconds: float = 1.5,
    dry_run: bool = False,
) -> None:
    source = Path(source_dir).expanduser().resolve()
    dest_root = Path(dest_dir).expanduser().resolve()
    if not source.exists():
        raise FileNotFoundError(f"Source directory not found: {source}")
    if not dry_run and not dest_root.exists():
        raise FileNotFoundError(f"Destination root not found: {dest_root}")

    database.set_db_path(db_path)
    database.init_db()

    with database._connect() as conn:
        photo_counters = _seed_photo_counters(conn, dest_root)
        video_counters = _seed_video_counters(conn, dest_root)

    disk_checked_photo_folders: set = set()
    disk_checked_video_folders: set = set()

    stats = {
        "photos_new": 0,
        "photos_dup": 0,
        "photos_already_in_db": 0,
        "screenshots_skipped": 0,
        "videos_new": 0,
        "videos_dup": 0,
        "videos_short_skipped": 0,
        "videos_already_in_db": 0,
        "other_skipped": 0,
        "photos_copied": 0,
        "photos_errors": 0,
        "videos_copied": 0,
        "videos_errors": 0,
    }
    photo_folder_plan: Dict[str, int] = {}
    video_folder_plan: Dict[str, int] = {}

    job_id = None if dry_run else database.create_job(str(source), str(dest_root))
    print(f"{'[DRY RUN] ' if dry_run else ''}Scanning {source} -> {dest_root}")

    # Phase 1: Scan source directory
    with database._connect() as conn:
        for dirpath, dirs, filenames in os.walk(source):
            dirs[:] = sorted(d for d in dirs if not d.startswith("."))
            for fname in sorted(filenames):
                if fname.startswith("."):
                    continue
                full_path = Path(dirpath) / fname
                ext = full_path.suffix.lower()

                # --- Photos ---
                if ext in SUPPORTED_EXTENSIONS:
                    if "screenshot" in fname.lower() or "screenshot" in dirpath.lower():
                        stats["screenshots_skipped"] += 1
                        continue

                    if conn.execute(
                        "SELECT 1 FROM photos WHERE original_path=?", (str(full_path),)
                    ).fetchone():
                        stats["photos_already_in_db"] += 1
                        continue

                    meta = _extract_meta(full_path)
                    lat, lon, city = city_from_image(full_path)
                    meta["latitude"] = lat
                    meta["longitude"] = lon
                    meta["city"] = city
                    date_str = meta["date_taken"].isoformat() if meta["date_taken"] else None
                    dup = conn.execute(
                        """SELECT id FROM photos
                           WHERE (size_bytes=? AND date_taken=?)
                              OR (filename=? AND date_taken=?)""",
                        (meta["size_bytes"], date_str, fname, date_str),
                    ).fetchone()

                    if dup:
                        stats["photos_dup"] += 1
                        if not dry_run:
                            conn.execute(
                                """INSERT OR IGNORE INTO photos
                                   (filename, original_path, dest_path, date_taken,
                                    camera_make, camera_model, width, height,
                                    size_bytes, latitude, longitude, city,
                                    cp_command, status)
                                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                                (
                                    fname, str(full_path), None, date_str,
                                    meta["camera_make"], meta["camera_model"],
                                    meta["width"], meta["height"], meta["size_bytes"],
                                    meta["latitude"], meta["longitude"], meta["city"],
                                    None, "duplicada",
                                ),
                            )
                        continue

                    folder = _photo_folder(dest_root, meta["date_taken"])
                    fkey = str(folder)
                    if fkey not in disk_checked_photo_folders:
                        photo_counters[fkey] = max(
                            photo_counters.get(fkey, 0),
                            _disk_max_photo_index(folder),
                        )
                        disk_checked_photo_folders.add(fkey)

                    while True:
                        photo_counters[fkey] = photo_counters.get(fkey, 0) + 1
                        candidate = folder / numbered_name(photo_counters[fkey], meta["city"], ext)
                        if not candidate.exists():
                            break

                    cp_cmd = build_cp_command(full_path, candidate)
                    stats["photos_new"] += 1
                    photo_folder_plan[fkey] = photo_folder_plan.get(fkey, 0) + 1
                    if not dry_run:
                        conn.execute(
                            """INSERT OR IGNORE INTO photos
                               (filename, original_path, dest_path, date_taken,
                                camera_make, camera_model, width, height,
                                size_bytes, latitude, longitude, city,
                                cp_command, status)
                               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                            (
                                fname, str(full_path), str(candidate), date_str,
                                meta["camera_make"], meta["camera_model"],
                                meta["width"], meta["height"], meta["size_bytes"],
                                meta["latitude"], meta["longitude"], meta["city"],
                                cp_cmd, "todo",
                            ),
                        )

                # --- Videos ---
                elif ext in VIDEO_EXTENSIONS:
                    if conn.execute(
                        "SELECT 1 FROM videos WHERE original_path=?", (str(full_path),)
                    ).fetchone():
                        stats["videos_already_in_db"] += 1
                        continue

                    duration, date_taken = _video_info(full_path)
                    if duration < min_short_video_seconds:
                        stats["videos_short_skipped"] += 1
                        continue

                    is_short = duration < min_video_seconds
                    kind = "short" if is_short else "video"
                    size_bytes = full_path.stat().st_size
                    dup = conn.execute(
                        """SELECT id FROM videos
                           WHERE (size_bytes=? AND date_taken=?)
                              OR (filename=? AND date_taken=?)""",
                        (size_bytes, date_taken, fname, date_taken),
                    ).fetchone()

                    if dup:
                        stats["videos_dup"] += 1
                        if not dry_run:
                            conn.execute(
                                """INSERT OR IGNORE INTO videos
                                   (filename, original_path, dest_path, date_taken,
                                    duration, size_bytes, status, kind)
                                   VALUES (?,?,?,?,?,?,?,?)""",
                                (fname, str(full_path), None, date_taken, int(round(duration)), size_bytes, "duplicada", kind),
                            )
                        continue

                    year, month, day = date_taken[:4], date_taken[5:7], int(date_taken[8:10])
                    if is_short:
                        folder = dest_root / year / month / week_label(day) / "short-videos"
                        name_prefix = "short"
                    else:
                        folder = dest_root / year / month / "videos"
                        name_prefix = "video"
                    fkey = str(folder)
                    if fkey not in disk_checked_video_folders:
                        video_counters[fkey] = max(
                            video_counters.get(fkey, 0),
                            _disk_max_video_index(folder),
                        )
                        disk_checked_video_folders.add(fkey)

                    date_tag = date_taken.replace("-", "_")
                    while True:
                        video_counters[fkey] = video_counters.get(fkey, 0) + 1
                        candidate = folder / f"{name_prefix}{video_counters[fkey]}_date_{date_tag}{ext}"
                        if not candidate.exists():
                            break

                    stats["videos_new"] += 1
                    video_folder_plan[fkey] = video_folder_plan.get(fkey, 0) + 1
                    if not dry_run:
                        conn.execute(
                            """INSERT OR IGNORE INTO videos
                               (filename, original_path, dest_path, date_taken,
                                duration, size_bytes, status, kind)
                               VALUES (?,?,?,?,?,?,?,?)""",
                            (fname, str(full_path), str(candidate), date_taken, int(round(duration)), size_bytes, "todo", kind),
                        )
                else:
                    stats["other_skipped"] += 1
        if not dry_run:
            conn.commit()

    print("\nScan summary:")
    print(f"  Photos -> new: {stats['photos_new']}, duplicates: {stats['photos_dup']}, already in DB: {stats['photos_already_in_db']}, screenshots skipped: {stats['screenshots_skipped']}")
    print(f"  Videos -> new (>= {int(min_video_seconds)}s): {stats['videos_new']}, duplicates: {stats['videos_dup']}, short (< {int(min_video_seconds)}s) skipped: {stats['videos_short_skipped']}, already in DB: {stats['videos_already_in_db']}")
    print(f"  Other files skipped: {stats['other_skipped']}")

    if photo_folder_plan:
        print("\nPhoto destination folders:")
        for folder, count in sorted(photo_folder_plan.items()):
            print(f"  {folder}: +{count}")
    if video_folder_plan:
        print("\nVideo destination folders:")
        for folder, count in sorted(video_folder_plan.items()):
            print(f"  {folder}: +{count}")

    if dry_run:
        print("\n[DRY RUN] No files copied and no database changes written.")
        return

    # Phase 2: Copy pending photos in batches
    source_prefix = str(source).rstrip("/") + "/"
    print("\nCopying photos in batches...")
    batch_num = 1
    while True:
        with database._connect() as conn:
            batch = conn.execute(
                """SELECT * FROM photos
                   WHERE status='todo' AND original_path LIKE ?
                   ORDER BY date_taken, id
                   LIMIT ?""",
                (source_prefix + "%", batch_size_photos),
            ).fetchall()
        if not batch:
            break
        b_ok = 0
        b_err = 0
        for row in batch:
            src = Path(row["original_path"])
            dst = Path(row["dest_path"])
            try:
                _copy_verified(src, dst, check_nonzero=True)
                database.update_photo_copied(row["id"], str(dst))
                stats["photos_copied"] += 1
                b_ok += 1
            except Exception as exc:
                database.update_photo_error(row["id"], str(exc))
                stats["photos_errors"] += 1
                b_err += 1
                print(f"  [PHOTO ERROR] {src} -> {dst}: {exc}")
        print(f"  Photo batch {batch_num}: copied={b_ok}, errors={b_err}")
        batch_num += 1
        time.sleep(pause_seconds)

    # Phase 3: Copy pending videos in batches
    print("\nCopying videos in batches...")
    batch_num = 1
    while True:
        with database._connect() as conn:
            batch = conn.execute(
                """SELECT * FROM videos
                   WHERE status='todo' AND original_path LIKE ?
                   ORDER BY date_taken, id
                   LIMIT ?""",
                (source_prefix + "%", batch_size_videos),
            ).fetchall()
        if not batch:
            break
        b_ok = 0
        b_err = 0
        for row in batch:
            src = Path(row["original_path"])
            dst = Path(row["dest_path"])
            try:
                _copy_verified(src, dst, check_nonzero=False)
                with database._connect() as conn:
                    conn.execute(
                        "UPDATE videos SET status='copied', dest_path=? WHERE id=?",
                        (str(dst), row["id"]),
                    )
                stats["videos_copied"] += 1
                b_ok += 1
            except Exception as exc:
                with database._connect() as conn:
                    conn.execute(
                        "UPDATE videos SET status='error', error_msg=? WHERE id=?",
                        (str(exc), row["id"]),
                    )
                stats["videos_errors"] += 1
                b_err += 1
                print(f"  [VIDEO ERROR] {src} -> {dst}: {exc}")
        print(f"  Video batch {batch_num}: copied={b_ok}, errors={b_err}")
        batch_num += 1
        time.sleep(pause_seconds)

    total_found = stats["photos_new"] + stats["videos_new"]
    total_copied = stats["photos_copied"] + stats["videos_copied"]
    total_errors = stats["photos_errors"] + stats["videos_errors"]
    msg = (
        f"photos_copied={stats['photos_copied']} photos_dup={stats['photos_dup']} "
        f"photos_err={stats['photos_errors']} videos_copied={stats['videos_copied']} "
        f"videos_dup={stats['videos_dup']} videos_err={stats['videos_errors']}"
    )
    if job_id is not None:
        database.finish_job(
            job_id,
            status="done" if total_errors == 0 else "error",
            total_found=total_found,
            total_copied=total_copied,
            message=msg,
        )

    print("\nDone!")
    print(f"  Photos copied: {stats['photos_copied']} (errors: {stats['photos_errors']})")
    print(f"  Videos copied: {stats['videos_copied']} (errors: {stats['videos_errors']})")


def main() -> None:
    parser = argparse.ArgumentParser(description="Organize photos and videos into /Volumes/first/fotos.")
    parser.add_argument("--source", required=True, help="Source directory to scan")
    parser.add_argument("--dest", default=DEFAULT_DEST, help=f"Destination root (default: {DEFAULT_DEST})")
    parser.add_argument("--db", default=DEFAULT_DB, help=f"SQLite DB path (default: {DEFAULT_DB})")
    parser.add_argument("--min-video-seconds", type=float, default=20.0, help="Min video duration in seconds (default: 20)")
    parser.add_argument("--dry-run", action="store_true", help="Preview plan without writing to DB or copying files")
    args = parser.parse_args()
    run_organize(
        source_dir=args.source,
        dest_dir=args.dest,
        db_path=args.db,
        min_video_seconds=args.min_video_seconds,
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    main()
