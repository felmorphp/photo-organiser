#!/usr/bin/env python3
"""
scan_short_videos.py
--------------------
Scan source backup folders for short videos (default: 8s <= duration < 20s),
organize them into:
    <dest>/YYYY/MM/W1..W4/short-videos/short<n>_date_YYYY_MM_DD.<ext>
verify each copy by size, and register them in `reset_photoorganizer.db`
(`videos` table with `kind='short'`).

Usage:
  /usr/local/bin/python3 scan_short_videos.py \
      --sources /Volumes/second/122026 /Volumes/second/032026/bck0926 /Volumes/second/032026/bck
"""

import argparse
import json
import os
import re
import shutil
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from pymediainfo import MediaInfo

from photo_organizer import database
from photo_organizer.paths import week_label

VIDEO_EXTENSIONS = {
    ".mp4", ".mov", ".avi", ".mkv", ".wmv", ".flv", ".webm", ".mts", ".m2ts",
}
DEFAULT_DEST = "/Volumes/first/fotos"
DEFAULT_DB = str(Path(__file__).parent / "reset_photoorganizer.db")
DEFAULT_SOURCES = [
    "/Volumes/second/122026",
    "/Volumes/second/032026/bck0926",
    "/Volumes/second/032026/bck",
]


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


def _google_json_date_str(filepath: Path) -> Optional[str]:
    for cand in (
        filepath.parent / (filepath.name + ".json"),
        filepath.parent / (filepath.name + ".supplemental-metadata.json"),
        filepath.parent / (filepath.stem + ".json"),
    ):
        if cand.exists():
            try:
                data = json.loads(cand.read_text(encoding="utf-8"))
                block = data.get("photoTakenTime") or data.get("creationTime")
                if block:
                    ts = int(block.get("timestamp", 0))
                    if ts > 0:
                        return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")
            except Exception:
                pass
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
                    parsed = _extract_valid_date_str(getattr(track, attr, None))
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
        or _google_json_date_str(filepath)
        or _filename_date_str(filepath)
        or datetime.fromtimestamp(filepath.stat().st_mtime).strftime("%Y-%m-%d")
    )
    return duration, date_taken


def _seed_short_counters(conn: sqlite3.Connection, dest_root: Path) -> Dict[str, int]:
    prefix = str(dest_root).rstrip("/") + "/"
    counts: Dict[str, int] = {}
    rows = conn.execute(
        "SELECT dest_path FROM videos WHERE kind='short' AND dest_path IS NOT NULL"
    ).fetchall()
    for row in rows:
        dp = row["dest_path"]
        if not dp or not dp.startswith(prefix):
            continue
        p = Path(dp)
        folder = str(p.parent)
        m = re.match(r"^short(\d+)_", p.name, re.IGNORECASE)
        val = int(m.group(1)) if m else 0
        counts[folder] = max(counts.get(folder, 0), val)
    return counts


def _disk_max_short_index(folder: Path) -> int:
    if not folder.exists():
        return 0
    best = 0
    for entry in os.listdir(folder):
        if entry.startswith("."):
            continue
        m = re.match(r"^short(\d+)_", entry, re.IGNORECASE)
        if m:
            best = max(best, int(m.group(1)))
    return best


def run_short_scan(
    sources: List[str],
    dest_dir: str = DEFAULT_DEST,
    db_path: str = DEFAULT_DB,
    min_seconds: float = 8.0,
    max_seconds: float = 20.0,
    batch_size: int = 20,
    pause_seconds: float = 1.0,
    dry_run: bool = False,
) -> None:
    dest_root = Path(dest_dir).expanduser().resolve()
    database.set_db_path(db_path)
    database.init_db()

    with database._connect() as conn:
        counters = _seed_short_counters(conn, dest_root)

    disk_checked: set = set()
    stats = {
        "scanned": 0,
        "added": 0,
        "dup": 0,
        "already_in_db": 0,
        "too_short": 0,
        "long_or_other": 0,
        "copied": 0,
        "errors": 0,
    }
    by_year: Dict[str, int] = {}

    print(f"{'[DRY RUN] ' if dry_run else ''}Scanning short videos ({min_seconds:.0f}s <= dur < {max_seconds:.0f}s)...")
    with database._connect() as conn:
        for src_str in sources:
            src = Path(src_str).expanduser().resolve()
            if not src.exists():
                print(f"  [SKIP] Not found: {src}")
                continue
            print(f"  Walking {src} ...")
            for dirpath, dirs, filenames in os.walk(src):
                dirs[:] = sorted(d for d in dirs if not d.startswith("."))
                for fname in sorted(filenames):
                    if fname.startswith("."):
                        continue
                    full_path = Path(dirpath) / fname
                    ext = full_path.suffix.lower()
                    if ext not in VIDEO_EXTENSIONS:
                        continue
                    stats["scanned"] += 1

                    if conn.execute(
                        "SELECT 1 FROM videos WHERE original_path=?", (str(full_path),)
                    ).fetchone():
                        stats["already_in_db"] += 1
                        continue

                    dur, date_taken = _video_info(full_path)
                    if dur < min_seconds:
                        stats["too_short"] += 1
                        continue
                    if dur >= max_seconds:
                        stats["long_or_other"] += 1
                        continue

                    size_bytes = full_path.stat().st_size
                    dup = conn.execute(
                        """SELECT id FROM videos
                           WHERE (size_bytes=? AND date_taken=?)
                              OR (filename=? AND date_taken=?)""",
                        (size_bytes, date_taken, fname, date_taken),
                    ).fetchone()
                    if dup:
                        stats["dup"] += 1
                        if not dry_run:
                            conn.execute(
                                """INSERT OR IGNORE INTO videos
                                   (filename, original_path, dest_path, date_taken,
                                    duration, size_bytes, status, kind)
                                   VALUES (?,?,?,?,?,?,?,?)""",
                                (fname, str(full_path), None, date_taken, int(round(dur)), size_bytes, "duplicada", "short"),
                            )
                        continue

                    year = date_taken[:4]
                    month = date_taken[5:7]
                    day = int(date_taken[8:10])
                    w_lbl = week_label(day)
                    folder = dest_root / year / month / w_lbl / "short-videos"
                    fkey = str(folder)
                    if fkey not in disk_checked:
                        counters[fkey] = max(counters.get(fkey, 0), _disk_max_short_index(folder))
                        disk_checked.add(fkey)

                    date_tag = date_taken.replace("-", "_")
                    while True:
                        counters[fkey] = counters.get(fkey, 0) + 1
                        candidate = folder / f"short{counters[fkey]}_date_{date_tag}{ext}"
                        if not candidate.exists():
                            break

                    stats["added"] += 1
                    by_year[year] = by_year.get(year, 0) + 1
                    if not dry_run:
                        conn.execute(
                            """INSERT OR IGNORE INTO videos
                               (filename, original_path, dest_path, date_taken,
                                duration, size_bytes, status, kind)
                               VALUES (?,?,?,?,?,?,?,?)""",
                            (fname, str(full_path), str(candidate), date_taken, int(round(dur)), size_bytes, "todo", "short"),
                        )
                        if stats["added"] % 50 == 0:
                            conn.commit()
        if not dry_run:
            conn.commit()

    print("\nScan summary:")
    print(
        f"  Videos seen: {stats['scanned']} | Short ({int(min_seconds)}-{int(max_seconds)}s) new: {stats['added']} | "
        f"Duplicates: {stats['dup']} | Already in DB: {stats['already_in_db']} | "
        f"< {int(min_seconds)}s skipped: {stats['too_short']} | >= {int(max_seconds)}s skipped: {stats['long_or_other']}"
    )
    if by_year:
        print("  New short videos by year:", sorted(by_year.items(), reverse=True))

    if dry_run or stats["added"] == 0:
        return

    print("\nCopying short videos to YYYY/MM/W1..W4/short-videos/ in batches...")
    batch_num = 1
    while True:
        with database._connect() as conn:
            batch = conn.execute(
                """SELECT * FROM videos
                   WHERE status='todo' AND kind='short'
                   ORDER BY date_taken DESC, id ASC
                   LIMIT ?""",
                (batch_size,),
            ).fetchall()
        if not batch:
            break
        b_ok = 0
        b_err = 0
        for row in batch:
            src = Path(row["original_path"])
            dst = Path(row["dest_path"])
            try:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dst)
                if dst.stat().st_size != src.stat().st_size:
                    raise RuntimeError("File size mismatch after copy")
                with database._connect() as conn:
                    conn.execute(
                        "UPDATE videos SET status='copied', dest_path=? WHERE id=?",
                        (str(dst), row["id"]),
                    )
                stats["copied"] += 1
                b_ok += 1
            except Exception as exc:
                with database._connect() as conn:
                    conn.execute(
                        "UPDATE videos SET status='error', error_msg=? WHERE id=?",
                        (str(exc), row["id"]),
                    )
                stats["errors"] += 1
                b_err += 1
                print(f"  [ERROR] {src} -> {dst}: {exc}")
        print(f"  Batch {batch_num}: copied={b_ok}, errors={b_err} (total copied={stats['copied']}/{stats['added']})")
        batch_num += 1
        time.sleep(pause_seconds)

    print(f"\nDone! Short videos copied: {stats['copied']} (errors: {stats['errors']})")


def main():
    parser = argparse.ArgumentParser(description="Scan and copy 8-20s short videos into YYYY/MM/W1..W4/short-videos/.")
    parser.add_argument("--sources", nargs="+", default=DEFAULT_SOURCES)
    parser.add_argument("--dest", default=DEFAULT_DEST)
    parser.add_argument("--db", default=DEFAULT_DB)
    parser.add_argument("--min-seconds", type=float, default=8.0)
    parser.add_argument("--max-seconds", type=float, default=20.0)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    run_short_scan(
        sources=args.sources,
        dest_dir=args.dest,
        db_path=args.db,
        min_seconds=args.min_seconds,
        max_seconds=args.max_seconds,
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    main()
