#!/usr/bin/env python3
"""
index_locations.py
------------------
Fast offline GPS & city indexer for photos already stored in reset_photoorganizer.db.
Reads EXIF GPS headers (no pixel decoding) and resolves city names via offline
`reverse-geocode`, updating `photos.latitude`, `photos.longitude`, and `photos.city`.

Usage:
  /usr/local/bin/python3 index_locations.py --sample-per-month 120   # Fast pass across all years
  /usr/local/bin/python3 index_locations.py --year 2025              # Full pass for 2025
  /usr/local/bin/python3 index_locations.py --all                    # Full pass for every photo
"""

import argparse
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from photo_organizer.geo import city_from_image

DEFAULT_DB = str(Path(__file__).parent / "reset_photoorganizer.db")


def _probe_row(row):
    pid, dest_path, orig_path = row
    src = None
    if dest_path and Path(dest_path).exists():
        src = Path(dest_path)
    elif orig_path and Path(orig_path).exists():
        src = Path(orig_path)
    if not src:
        return (pid, None, None, None)
    lat, lon, city = city_from_image(src)
    return (pid, lat, lon, city)


def select_rows(conn: sqlite3.Connection, year: int | None, sample_per_month: int | None):
    if year is not None:
        rows = conn.execute(
            """SELECT id, dest_path, original_path FROM photos
               WHERE status='copied' AND city IS NULL
                 AND date_taken >= ? AND date_taken < ?
               ORDER BY date_taken ASC""",
            (f"{year:04d}-01-01", f"{year + 1:04d}-01-01"),
        ).fetchall()
        return rows

    if sample_per_month:
        months = conn.execute(
            """SELECT DISTINCT substr(date_taken, 1, 7) AS ym
               FROM photos
               WHERE status='copied' AND date_taken IS NOT NULL
               ORDER BY ym DESC"""
        ).fetchall()
        picked = []
        for (ym,) in months:
            m_rows = conn.execute(
                """SELECT id, dest_path, original_path FROM photos
                   WHERE status='copied' AND city IS NULL
                     AND date_taken >= ? AND date_taken < ?
                   ORDER BY date_taken ASC""",
                (f"{ym}-01", f"{ym}-99"),
            ).fetchall()
            if len(m_rows) <= sample_per_month:
                picked.extend(m_rows)
            else:
                step = len(m_rows) / sample_per_month
                picked.extend(m_rows[int(i * step)] for i in range(sample_per_month))
        return picked

    return conn.execute(
        """SELECT id, dest_path, original_path FROM photos
           WHERE status='copied' AND city IS NULL
           ORDER BY date_taken DESC"""
    ).fetchall()


def main():
    parser = argparse.ArgumentParser(description="Index EXIF GPS cities into SQLite database.")
    parser.add_argument("--db", default=DEFAULT_DB)
    parser.add_argument("--year", type=int, default=None, help="Index all photos for a specific year")
    parser.add_argument("--sample-per-month", type=int, default=None, help="Evenly sample N photos per month across all years")
    parser.add_argument("--all", action="store_true", help="Index every unindexed photo in the database")
    parser.add_argument("--workers", type=int, default=8, help="Concurrent EXIF reader threads (default 8)")
    args = parser.parse_args()

    if not args.all and args.year is None and args.sample_per_month is None:
        args.sample_per_month = 120

    conn = sqlite3.connect(args.db)
    conn.execute("PRAGMA journal_mode=WAL")
    rows = select_rows(conn, args.year, None if args.all else args.sample_per_month)
    total = len(rows)
    print(f"Scanning EXIF GPS for {total} photo(s)...")
    if total == 0:
        print("Nothing to index.")
        return

    t0 = time.perf_counter()
    updated = 0
    batch = []

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for idx, (pid, lat, lon, city) in enumerate(pool.map(_probe_row, rows), start=1):
            if lat is not None and lon is not None and city:
                batch.append((lat, lon, city, pid))
                updated += 1
            if len(batch) >= 200:
                conn.executemany(
                    "UPDATE photos SET latitude=?, longitude=?, city=? WHERE id=?",
                    batch,
                )
                conn.commit()
                batch.clear()
            if idx % 500 == 0 or idx == total:
                elapsed = time.perf_counter() - t0
                print(f"  {idx}/{total} scanned · {updated} with GPS/city ({elapsed:.1f}s)")

    if batch:
        conn.executemany(
            "UPDATE photos SET latitude=?, longitude=?, city=? WHERE id=?",
            batch,
        )
        conn.commit()
    conn.close()
    print(f"Done! Indexed {updated} photos with GPS city in {time.perf_counter() - t0:.1f}s.")


if __name__ == "__main__":
    main()
