"""
database.py ? plain sqlite3, no SQLAlchemy.

Tables
------
photos
    id, filename, original_path, dest_path,
    date_taken, camera_make, camera_model, width, height, size_bytes,
    latitude, longitude, city,          ? GPS + reverse-geocoded city
    status  (todo | copied | error),
    error_msg, scanned_at

scan_jobs
    id, source_dir, dest_dir,
    total_found, total_copied,
    status  (running | done | error),
    message, started_at, finished_at
"""

import sqlite3
from datetime import datetime
from pathlib import Path

DB_PATH = Path("/Users/felipe/photo-organizer/reset_photoorganizer.db")


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db() -> None:
    with _connect() as conn:
        # Create tables
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS photos (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                filename      TEXT    NOT NULL,
                original_path TEXT    NOT NULL UNIQUE,
                dest_path     TEXT,
                date_taken    TEXT,
                camera_make   TEXT,
                camera_model  TEXT,
                width         INTEGER,
                height        INTEGER,
                size_bytes    INTEGER,
                latitude      REAL,
                longitude     REAL,
                city          TEXT,
                cp_command    TEXT,
                status        TEXT    NOT NULL DEFAULT 'todo',
                error_msg     TEXT,
                scanned_at    TEXT    NOT NULL DEFAULT (datetime('now'))
            );
            CREATE INDEX IF NOT EXISTS idx_photos_status     ON photos(status);
            CREATE INDEX IF NOT EXISTS idx_photos_date_taken ON photos(date_taken);
            CREATE INDEX IF NOT EXISTS idx_photos_status_date ON photos(status, date_taken);
            CREATE INDEX IF NOT EXISTS idx_photos_city       ON photos(city);

            CREATE TABLE IF NOT EXISTS videos (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                filename      TEXT    NOT NULL,
                original_path TEXT    NOT NULL UNIQUE,
                dest_path     TEXT,
                date_taken    TEXT,
                duration      INTEGER,
                size_bytes    INTEGER,
                status        TEXT    NOT NULL DEFAULT 'todo',
                error_msg     TEXT,
                scanned_at    TEXT    NOT NULL DEFAULT (datetime('now'))
            );
            CREATE INDEX IF NOT EXISTS idx_videos_status     ON videos(status);
            CREATE INDEX IF NOT EXISTS idx_videos_date_taken ON videos(date_taken);

            CREATE TABLE IF NOT EXISTS custom_locations (
                year   INTEGER NOT NULL,
                month  INTEGER NOT NULL,
                week   INTEGER NOT NULL DEFAULT 0,
                label  TEXT    NOT NULL,
                PRIMARY KEY (year, month, week)
            );

            CREATE TABLE IF NOT EXISTS scan_jobs (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                source_dir   TEXT    NOT NULL,
                dest_dir     TEXT,
                total_found  INTEGER DEFAULT 0,
                total_copied INTEGER DEFAULT 0,
                status       TEXT    NOT NULL DEFAULT 'running',
                message      TEXT,
                started_at   TEXT    NOT NULL DEFAULT (datetime('now')),
                finished_at  TEXT
            );
        """)
        # Migrate existing databases: add geo columns if missing
        existing = {row[1] for row in conn.execute("PRAGMA table_info(photos)").fetchall()}
        for col, typedef in (
            ("latitude",   "REAL"),
            ("longitude",  "REAL"),
            ("city",       "TEXT"),
            ("cp_command", "TEXT"),
        ):
            if col not in existing:
                conn.execute(f"ALTER TABLE photos ADD COLUMN {col} {typedef}")
        v_existing = {row[1] for row in conn.execute("PRAGMA table_info(videos)").fetchall()}
        if "kind" not in v_existing:
            conn.execute("ALTER TABLE videos ADD COLUMN kind TEXT NOT NULL DEFAULT 'video'")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_videos_kind_date ON videos(kind, date_taken)")
        conn.commit()


# ?? Photos ??????????????????????????????????????????????????????????????????

def get_folder_counts(dest_root: str) -> dict:
    """
    Return {folder_path_str: count} for every week-folder that already has
    rows in the DB (any status).  Used to seed sequential counters so that
    an incremental rescan doesn't reset numbering to 1.
    """
    prefix = dest_root.rstrip("/") + "/"
    with _connect() as conn:
        rows = conn.execute(
            "SELECT dest_path FROM photos WHERE dest_path IS NOT NULL"
        ).fetchall()
    counts: dict = {}
    for row in rows:
        dp = row["dest_path"]
        if dp and dp.startswith(prefix):
            folder = str(Path(dp).parent)
            counts[folder] = counts.get(folder, 0) + 1
    return counts


def photo_exists(original_path: str) -> bool:
    with _connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM photos WHERE original_path=?", (original_path,)
        ).fetchone()
    return row is not None


def insert_photo(
    filename: str,
    original_path: str,
    date_taken,          # datetime | None
    camera_make,         # str | None
    camera_model,        # str | None
    width,               # int | None
    height,              # int | None
    size_bytes,          # int | None
    latitude=None,       # float | None
    longitude=None,      # float | None
    city=None,           # str | None
    dest_path=None,      # str | None  ? pre-computed at scan time
    cp_command=None,     # str | None  ? shell command ready to execute
    status="todo",      # str | None  estado de la foto
) -> int:
    date_str = date_taken.isoformat() if date_taken else None
    # status ahora es argumento explicito
    with _connect() as conn:
        cur = conn.execute(
            """INSERT OR IGNORE INTO photos
               (filename, original_path, dest_path, date_taken, camera_make,
                camera_model, width, height, size_bytes, latitude, longitude,
                city, cp_command, status)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (filename, original_path, dest_path, date_str, camera_make,
             camera_model, width, height, size_bytes, latitude, longitude,
             city, cp_command, status),
        )
        return cur.lastrowid or 0


def update_photo_geo(photo_id: int, latitude: float, longitude: float, city: str) -> None:
    """Store GPS coordinates and resolved city for an already-inserted photo."""
    with _connect() as conn:
        conn.execute(
            "UPDATE photos SET latitude=?, longitude=?, city=? WHERE id=?",
            (latitude, longitude, city, photo_id),
        )


def update_photo_copied(photo_id: int, dest_path: str) -> None:
    with _connect() as conn:
        conn.execute(
            "UPDATE photos SET status='copied', dest_path=? WHERE id=?",
            (dest_path, photo_id),
        )


def update_photo_error(photo_id: int, msg: str) -> None:
    with _connect() as conn:
        conn.execute(
            "UPDATE photos SET status='error', error_msg=? WHERE id=?",
            (msg, photo_id),
        )


def get_pending_photos():
    with _connect() as conn:
        return conn.execute(
            "SELECT * FROM photos WHERE status='todo' ORDER BY date_taken, filename"
        ).fetchall()


def get_photos_filtered(
    year=None,
    month=None,
    status=None,
    limit=500,
):
    clauses, params = [], []
    if year:
        clauses.append("strftime('%Y', date_taken) = ?")
        params.append(str(year))
    if month:
        clauses.append("strftime('%m', date_taken) = ?")
        params.append(f"{month:02d}")
    if status:
        clauses.append("status = ?")
        params.append(status)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    params.append(limit)
    with _connect() as conn:
        return conn.execute(
            f"SELECT * FROM photos {where} ORDER BY date_taken DESC LIMIT ?",
            params,
        ).fetchall()


def get_stats() -> dict:
    with _connect() as conn:
        total       = conn.execute("SELECT COUNT(*) FROM photos").fetchone()[0]
        copied      = conn.execute("SELECT COUNT(*) FROM photos WHERE status='copied'").fetchone()[0]
        pending     = conn.execute("SELECT COUNT(*) FROM photos WHERE status='todo'").fetchone()[0]
        duplicates  = conn.execute("SELECT COUNT(*) FROM photos WHERE status='duplicada'").fetchone()[0]
        screenshots = conn.execute("SELECT COUNT(*) FROM photos WHERE status='screenshot'").fetchone()[0]
        errors      = conn.execute("SELECT COUNT(*) FROM photos WHERE status='error'").fetchone()[0]
        videos      = conn.execute("SELECT COUNT(*) FROM videos WHERE status='copied'").fetchone()[0]
        years       = conn.execute(
            "SELECT DISTINCT strftime('%Y', date_taken) AS y "
            "FROM photos WHERE status='copied' AND date_taken IS NOT NULL ORDER BY y DESC"
        ).fetchall()
    return {
        "total":       total,
        "copied":      copied,
        "pending":     pending,
        "duplicates":  duplicates,
        "screenshots": screenshots,
        "skipped":     duplicates + screenshots,
        "errors":      errors,
        "videos":      videos,
        "years":       [r["y"] for r in years if r["y"]],
    }


# ?? Scan Jobs ????????????????????????????????????????????????????????????????

def create_job(source_dir: str, dest_dir=None) -> int:
    with _connect() as conn:
        cur = conn.execute(
            "INSERT INTO scan_jobs (source_dir, dest_dir) VALUES (?,?)",
            (source_dir, dest_dir),
        )
        return cur.lastrowid


def finish_job(
    job_id: int,
    status: str,
    total_found: int = 0,
    total_copied: int = 0,
    message=None,
) -> None:
    with _connect() as conn:
        conn.execute(
            """UPDATE scan_jobs
               SET status=?, total_found=?, total_copied=?,
                   message=?, finished_at=datetime('now')
               WHERE id=?""",
            (status, total_found, total_copied, message, job_id),
        )


def get_jobs(limit: int = 20):
    with _connect() as conn:
        return conn.execute(
            "SELECT * FROM scan_jobs ORDER BY started_at DESC LIMIT ?", (limit,)
        ).fetchall()

def set_db_path(new_path):
    global DB_PATH
    DB_PATH = Path(new_path)


# -- Visual Gallery Queries ---------------------------------------------------

SPANISH_MONTHS = {
    1: "enero", 2: "febrero", 3: "marzo", 4: "abril",
    5: "mayo", 6: "junio", 7: "julio", 8: "agosto",
    9: "septiembre", 10: "octubre", 11: "noviembre", 12: "diciembre",
}


def _split_label_cities(label: str) -> list:
    if not label:
        return []
    parts = [p.strip() for p in label.replace(",", "-").split("-")]
    return [p for p in parts if p]


def _dedupe_cities(city_list, max_cities: int | None = None) -> list:
    seen = set()
    out = []
    for c in city_list:
        if not c:
            continue
        clean = str(c).strip()
        if not clean:
            continue
        key = clean.lower()
        if key not in seen:
            seen.add(key)
            out.append(clean)
        if max_cities is not None and len(out) >= max_cities:
            break
    return out


def _month_title_with_cities(base_title: str, cities: list) -> str:
    if not cities:
        return base_title
    return f"{base_title} ({' - '.join(cities)})"


def _week_title_with_cities(base_title: str, cities: list) -> str:
    if not cities:
        return base_title
    return f"{base_title} · {' - '.join(cities)}"


def set_custom_location(year: int, month: int, week: int = 0, label: str = "") -> None:
    """Save or clear a custom location label for a month (week=0) or week (week=1..4)."""
    clean = (label or "").strip()
    with _connect() as conn:
        if not clean:
            conn.execute(
                "DELETE FROM custom_locations WHERE year=? AND month=? AND week=?",
                (year, month, week),
            )
        else:
            conn.execute(
                """INSERT INTO custom_locations (year, month, week, label)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(year, month, week) DO UPDATE SET label=excluded.label""",
                (year, month, week, clean),
            )
        conn.commit()


def _get_custom_locations_map(conn, year: int | None = None) -> dict:
    if year is not None:
        rows = conn.execute(
            "SELECT year, month, week, label FROM custom_locations WHERE year=?",
            (year,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT year, month, week, label FROM custom_locations"
        ).fetchall()
    return {(r["year"], r["month"], r["week"]): r["label"] for r in rows}


def _top_cities_for_range(conn, start_str: str, end_str: str, max_cities: int | None = None) -> list:
    rows = conn.execute(
        """SELECT city, COUNT(*) AS cnt
           FROM photos
           WHERE status='copied' AND city IS NOT NULL AND city != ''
             AND date_taken >= ? AND date_taken < ?
           GROUP BY city
           ORDER BY cnt DESC""",
        (start_str, end_str),
    ).fetchall()
    return _dedupe_cities([r["city"] for r in rows], max_cities=max_cities)


def _resolve_month_cities(conn, custom_map: dict, year: int, month: int, m_start: str, m_end: str) -> tuple[list, str]:
    """Return (all_cities_list, custom_month_label) combining month custom, week customs, and all EXIF GPS cities."""
    month_custom = custom_map.get((year, month, 0), "")
    week_custom_cities = []
    for w in (1, 2, 3, 4):
        lbl = custom_map.get((year, month, w))
        if lbl:
            week_custom_cities.extend(_split_label_cities(lbl))

    exif_cities = _top_cities_for_range(conn, m_start, m_end, max_cities=None)
    month_custom_cities = _split_label_cities(month_custom) if month_custom else []
    combined = _dedupe_cities(month_custom_cities + week_custom_cities + exif_cities, max_cities=None)
    return combined, month_custom


def get_gallery_years() -> list:
    """
    Return all years with copied photos/videos, sorted descending, each with
    photo_count, video_count, month_count, top cities, and a random cover_photo_id.
    """
    import random

    with _connect() as conn:
        custom_map = _get_custom_locations_map(conn)
        photo_rows = conn.execute(
            """SELECT substr(date_taken, 1, 4) AS y,
                      COUNT(*) AS photo_count,
                      COUNT(DISTINCT substr(date_taken, 6, 2)) AS month_count
               FROM photos
               WHERE status='copied' AND date_taken IS NOT NULL
               GROUP BY y
               ORDER BY y DESC"""
        ).fetchall()

        video_counts = {
            r["y"]: r["cnt"]
            for r in conn.execute(
                """SELECT substr(date_taken, 1, 4) AS y, COUNT(*) AS cnt
                   FROM videos
                   WHERE status='copied' AND date_taken IS NOT NULL
                   GROUP BY y"""
            ).fetchall()
        }

        years_data = []
        for r in photo_rows:
            y = r["y"]
            if not y or not y.isdigit():
                continue
            yi = int(y)
            y_start = f"{y}-01-01"
            y_end = f"{yi + 1:04d}-01-01"
            cnt = r["photo_count"]
            offset = random.randint(0, max(cnt - 1, 0))
            cover_row = conn.execute(
                """SELECT id FROM photos
                   WHERE status='copied' AND date_taken >= ? AND date_taken < ?
                   LIMIT 1 OFFSET ?""",
                (y_start, y_end, offset),
            ).fetchone()
            custom_year_cities = []
            for (cy, cm, cw), lbl in custom_map.items():
                if cy == yi:
                    custom_year_cities.extend(_split_label_cities(lbl))
            exif_cities = _top_cities_for_range(conn, y_start, y_end, max_cities=5)
            cities = _dedupe_cities(custom_year_cities + exif_cities, max_cities=5)
            years_data.append({
                "year": yi,
                "photo_count": cnt,
                "video_count": video_counts.get(y, 0),
                "month_count": r["month_count"],
                "cover_photo_id": cover_row["id"] if cover_row else None,
                "cities": cities,
            })
    return years_data


def get_gallery_months(year: int) -> list:
    """
    Return all months in *year* that have copied photos, sorted 1..12,
    each with a random cover_photo_id, preview_ids, and top GPS/custom cities.
    """
    import random

    y_start = f"{year:04d}-01-01"
    y_end = f"{year + 1:04d}-01-01"

    with _connect() as conn:
        custom_map = _get_custom_locations_map(conn, year)
        rows = conn.execute(
            """SELECT CAST(substr(date_taken, 6, 2) AS INTEGER) AS m,
                      COUNT(*) AS photo_count,
                      COUNT(DISTINCT CASE
                          WHEN CAST(substr(date_taken, 9, 2) AS INTEGER) <= 7  THEN 1
                          WHEN CAST(substr(date_taken, 9, 2) AS INTEGER) <= 14 THEN 2
                          WHEN CAST(substr(date_taken, 9, 2) AS INTEGER) <= 21 THEN 3
                          ELSE 4 END) AS weeks_count
               FROM photos
               WHERE status='copied' AND date_taken >= ? AND date_taken < ?
               GROUP BY m
               ORDER BY m ASC""",
            (y_start, y_end),
        ).fetchall()

        video_counts = {
            r["m"]: r["cnt"]
            for r in conn.execute(
                """SELECT CAST(substr(date_taken, 6, 2) AS INTEGER) AS m, COUNT(*) AS cnt
                   FROM videos
                   WHERE status='copied' AND date_taken >= ? AND date_taken < ?
                   GROUP BY m""",
                (y_start, y_end),
            ).fetchall()
        }

        months_data = []
        for r in rows:
            m = r["m"]
            if not m or m < 1 or m > 12:
                continue
            m_start = f"{year:04d}-{m:02d}-01"
            m_end = f"{year + 1:04d}-01-01" if m == 12 else f"{year:04d}-{m + 1:02d}-01"
            id_rows = conn.execute(
                """SELECT id FROM photos
                   WHERE status='copied' AND date_taken >= ? AND date_taken < ?""",
                (m_start, m_end),
            ).fetchall()
            ids = [x["id"] for x in id_rows]
            cover_id = random.choice(ids) if ids else None
            sample_ids = random.sample(ids, min(4, len(ids))) if ids else []
            if cover_id and cover_id not in sample_ids:
                sample_ids = [cover_id] + sample_ids[:3]
            cities, custom_label = _resolve_month_cities(conn, custom_map, year, m, m_start, m_end)
            m_name = SPANISH_MONTHS[m]
            base_title = f"{m_name.capitalize()} {year}"
            months_data.append({
                "year": year,
                "month": m,
                "name": m_name.capitalize(),
                "base_title": base_title,
                "cities": cities,
                "custom_location": custom_label,
                "title": _month_title_with_cities(base_title, cities),
                "photo_count": r["photo_count"],
                "video_count": video_counts.get(m, 0),
                "weeks_count": r["weeks_count"],
                "cover_photo_id": cover_id,
                "preview_ids": sample_ids,
            })
    return months_data


def get_gallery_weeks(year: int, month: int) -> dict:
    """
    Return all weeks (W1..W4) with copied photos in (year, month), each with
    its Spanish title + GPS/custom cities (e.g. 'Semana 1 del 1 al 7 de enero 2026 · Madrid - Barcelona'),
    photo count, preview_ids, and any videos for the month.
    """
    import calendar
    import random
    from collections import Counter

    last_day = calendar.monthrange(year, month)[1]
    week_ranges = [
        (1, 1, 7),
        (2, 8, 14),
        (3, 15, 21),
        (4, 22, last_day),
    ]
    m_name = SPANISH_MONTHS[month]
    m_start = f"{year:04d}-{month:02d}-01"
    m_end = f"{year + 1:04d}-01-01" if month == 12 else f"{year:04d}-{month + 1:02d}-01"

    with _connect() as conn:
        custom_map = _get_custom_locations_map(conn, year)
        rows = conn.execute(
            """SELECT id, date_taken, city
               FROM photos
               WHERE status='copied' AND date_taken >= ? AND date_taken < ?
               ORDER BY date_taken ASC, id ASC""",
            (m_start, m_end),
        ).fetchall()

        buckets = {1: [], 2: [], 3: [], 4: []}
        week_city_counts = {1: Counter(), 2: Counter(), 3: Counter(), 4: Counter()}

        for r in rows:
            dt = r["date_taken"] or ""
            try:
                day = int(dt[8:10])
            except (ValueError, IndexError):
                day = 1
            if day <= 7:
                w = 1
            elif day <= 14:
                w = 2
            elif day <= 21:
                w = 3
            else:
                w = 4
            buckets[w].append(r["id"])
            if r["city"]:
                c = str(r["city"]).strip()
                if c:
                    week_city_counts[w][c] += 1

        weeks_data = []
        for w, d1, d2 in week_ranges:
            ids = buckets[w]
            if not ids:
                continue
            if len(ids) <= 8:
                preview_ids = list(ids)
            else:
                step = len(ids) / 8
                preview_ids = [ids[int(i * step)] for i in range(8)]
            cover_id = random.choice(ids)
            w_custom = custom_map.get((year, month, w), "")
            if w_custom:
                w_cities = _dedupe_cities(_split_label_cities(w_custom), max_cities=None)
            else:
                w_cities = _dedupe_cities([c for c, _ in week_city_counts[w].most_common()], max_cities=None)
            base_w_title = f"Semana {w} del {d1} al {d2} de {m_name} {year}"
            weeks_data.append({
                "year": year,
                "month": month,
                "week": w,
                "week_code": f"W{w}",
                "day_start": d1,
                "day_end": d2,
                "base_title": base_w_title,
                "cities": w_cities,
                "custom_location": w_custom,
                "title": _week_title_with_cities(base_w_title, w_cities),
                "short_title": f"Semana {w} ({d1}–{d2} {m_name[:3]})",
                "photo_count": len(ids),
                "cover_photo_id": cover_id,
                "preview_ids": preview_ids,
            })

        video_rows = conn.execute(
            """SELECT id, filename, dest_path, date_taken, duration, size_bytes,
                      COALESCE(kind, 'video') AS kind
               FROM videos
               WHERE status='copied' AND date_taken >= ? AND date_taken < ?
               ORDER BY date_taken ASC, id ASC""",
            (m_start, m_end),
        ).fetchall()
        videos = []
        short_buckets = {1: [], 2: [], 3: [], 4: []}
        for vr in video_rows:
            vd = dict(vr)
            if vd.get("kind") == "short":
                dt = vd.get("date_taken") or ""
                try:
                    vday = int(dt[8:10])
                except (ValueError, IndexError):
                    vday = 1
                vw = 1 if vday <= 7 else (2 if vday <= 14 else (3 if vday <= 21 else 4))
                short_buckets[vw].append(vd)
            else:
                videos.append(vd)

        # Ensure weeks that only have short videos are also included, and attach short_videos to each week
        existing_week_nums = {w["week"] for w in weeks_data}
        for w_num, d1, d2 in week_ranges:
            if w_num not in existing_week_nums and short_buckets[w_num]:
                w_custom = custom_map.get((year, month, w_num), "")
                w_cities = _dedupe_cities(_split_label_cities(w_custom), max_cities=None) if w_custom else []
                base_w_title = f"Semana {w_num} del {d1} al {d2} de {m_name} {year}"
                weeks_data.append({
                    "year": year,
                    "month": month,
                    "week": w_num,
                    "week_code": f"W{w_num}",
                    "day_start": d1,
                    "day_end": d2,
                    "base_title": base_w_title,
                    "cities": w_cities,
                    "custom_location": w_custom,
                    "title": _week_title_with_cities(base_w_title, w_cities),
                    "short_title": f"Semana {w_num} ({d1}–{d2} {m_name[:3]})",
                    "photo_count": 0,
                    "cover_photo_id": None,
                    "preview_ids": [],
                })
        weeks_data.sort(key=lambda x: x["week"])
        for w_item in weeks_data:
            sv = short_buckets[w_item["week"]]
            w_item["short_videos"] = sv
            w_item["short_video_count"] = len(sv)

        month_cities, month_custom = _resolve_month_cities(conn, custom_map, year, month, m_start, m_end)

    base_m_title = f"{m_name.capitalize()} {year}"
    return {
        "year": year,
        "month": month,
        "month_name": m_name.capitalize(),
        "base_title": base_m_title,
        "cities": month_cities,
        "custom_location": month_custom,
        "title": _month_title_with_cities(base_m_title, month_cities),
        "weeks": weeks_data,
        "videos": videos,
    }


def get_gallery_week_photos(year: int, month: int, week: int) -> dict:
    """
    Return all copied photos for a specific (year, month, week) ordered
    chronologically, plus top GPS/custom cities for that week.
    """
    import calendar
    from collections import Counter

    last_day = calendar.monthrange(year, month)[1]
    bounds = {1: (1, 7), 2: (8, 14), 3: (15, 21), 4: (22, last_day)}
    d1, d2 = bounds.get(week, (1, last_day))
    m_name = SPANISH_MONTHS[month]

    start_str = f"{year:04d}-{month:02d}-{d1:02d}"
    if d2 < last_day:
        end_str = f"{year:04d}-{month:02d}-{d2 + 1:02d}"
    elif month == 12:
        end_str = f"{year + 1:04d}-01-01"
    else:
        end_str = f"{year:04d}-{month + 1:02d}-01"

    with _connect() as conn:
        custom_map = _get_custom_locations_map(conn, year)
        rows = conn.execute(
            """SELECT id, filename, date_taken, width, height, size_bytes, city
               FROM photos
               WHERE status='copied' AND date_taken >= ? AND date_taken < ?
               ORDER BY date_taken ASC, id ASC""",
            (start_str, end_str),
        ).fetchall()
        sv_rows = conn.execute(
            """SELECT id, filename, dest_path, date_taken, duration, size_bytes,
                      COALESCE(kind, 'video') AS kind
               FROM videos
               WHERE status='copied' AND kind='short'
                 AND date_taken >= ? AND date_taken < ?
               ORDER BY date_taken ASC, id ASC""",
            (start_str, end_str),
        ).fetchall()

    photos = [dict(r) for r in rows]
    short_videos = [dict(r) for r in sv_rows]
    w_custom = custom_map.get((year, month, week), "")
    if w_custom:
        cities = _dedupe_cities(_split_label_cities(w_custom), max_cities=None)
    else:
        c_counts = Counter(str(p["city"]).strip() for p in photos if p.get("city"))
        cities = _dedupe_cities([c for c, _ in c_counts.most_common()], max_cities=None)
    base_title = f"Semana {week} del {d1} al {d2} de {m_name} {year}"
    return {
        "year": year,
        "month": month,
        "week": week,
        "week_code": f"W{week}",
        "day_start": d1,
        "day_end": d2,
        "month_name": m_name.capitalize(),
        "base_title": base_title,
        "cities": cities,
        "custom_location": w_custom,
        "title": _week_title_with_cities(base_title, cities),
        "photo_count": len(photos),
        "photos": photos,
        "short_videos": short_videos,
        "short_video_count": len(short_videos),
    }


def delete_photo_record(photo_id: int):
    """Delete a photo row from the database and return its previous row dict (or None)."""
    with _connect() as conn:
        row = conn.execute(
            "SELECT id, filename, original_path, dest_path FROM photos WHERE id=?",
            (photo_id,),
        ).fetchone()
        if not row:
            return None
        conn.execute("DELETE FROM photos WHERE id=?", (photo_id,))
        conn.commit()
        return dict(row)


def get_photo_paths(photo_id: int):
    with _connect() as conn:
        return conn.execute(
            "SELECT id, filename, original_path, dest_path FROM photos WHERE id=?",
            (photo_id,),
        ).fetchone()


def get_video_paths(video_id: int):
    with _connect() as conn:
        return conn.execute(
            "SELECT id, filename, original_path, dest_path FROM videos WHERE id=?",
            (video_id,),
        ).fetchone()


# -- Search & Travel Map Queries ----------------------------------------------

def _norm_text(s: str) -> str:
    import unicodedata
    if not s:
        return ""
    nfkd = unicodedata.normalize("NFKD", str(s))
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch)).lower().strip()


def search_gallery(query: str, limit: int = 40) -> dict:
    """
    Accent-insensitive search across cities (EXIF + custom_locations),
    months (Spanish name + year), and weeks.
    """
    q_norm = _norm_text(query)
    if not q_norm:
        return {"query": query, "places": [], "months": [], "weeks": []}
    tokens = [t for t in q_norm.split() if t]

    def _matches(haystack: str) -> bool:
        h = _norm_text(haystack)
        return all(t in h for t in tokens)

    with _connect() as conn:
        custom_map = _get_custom_locations_map(conn)

        # 1) Matching EXIF cities
        city_rows = conn.execute(
            """SELECT city,
                      COUNT(*) AS photo_count,
                      MIN(substr(date_taken, 1, 4)) AS min_year,
                      MAX(substr(date_taken, 1, 4)) AS max_year,
                      MAX(id) AS cover_photo_id
               FROM photos
               WHERE status='copied' AND city IS NOT NULL AND city != ''
               GROUP BY city
               ORDER BY photo_count DESC"""
        ).fetchall()

        places_by_key = {}
        for r in city_rows:
            if _matches(r["city"]):
                key = _norm_text(r["city"])
                places_by_key[key] = {
                    "city": r["city"],
                    "photo_count": r["photo_count"],
                    "min_year": r["min_year"],
                    "max_year": r["max_year"],
                    "cover_photo_id": r["cover_photo_id"],
                    "source": "gps",
                }

        # Include matching custom_location labels as searchable places too
        for (cy, cm, cw), lbl in custom_map.items():
            for part in _split_label_cities(lbl):
                if _matches(part):
                    key = _norm_text(part)
                    if key not in places_by_key:
                        # Count photos in that month or week
                        m_start = f"{cy:04d}-{cm:02d}-01"
                        m_end = f"{cy + 1:04d}-01-01" if cm == 12 else f"{cy:04d}-{cm + 1:02d}-01"
                        if cw == 0:
                            s_str, e_str = m_start, m_end
                        else:
                            import calendar
                            ld = calendar.monthrange(cy, cm)[1]
                            d1, d2 = {1: (1, 7), 2: (8, 14), 3: (15, 21), 4: (22, ld)}[cw]
                            s_str = f"{cy:04d}-{cm:02d}-{d1:02d}"
                            e_str = f"{cy:04d}-{cm:02d}-{d2 + 1:02d}" if d2 < ld else m_end
                        row_cnt = conn.execute(
                            """SELECT COUNT(*) AS cnt, MAX(id) AS cid
                               FROM photos
                               WHERE status='copied' AND date_taken >= ? AND date_taken < ?""",
                            (s_str, e_str),
                        ).fetchone()
                        places_by_key[key] = {
                            "city": part,
                            "photo_count": row_cnt["cnt"] if row_cnt else 0,
                            "min_year": str(cy),
                            "max_year": str(cy),
                            "cover_photo_id": row_cnt["cid"] if row_cnt else None,
                            "source": "custom",
                        }

        places = sorted(places_by_key.values(), key=lambda x: x["photo_count"], reverse=True)[:limit]

        # 2) Matching months (by month name, year, EXIF cities, or custom locations)
        ym_rows = conn.execute(
            """SELECT CAST(substr(date_taken, 1, 4) AS INTEGER) AS y,
                      CAST(substr(date_taken, 6, 2) AS INTEGER) AS m,
                      COUNT(*) AS photo_count,
                      MAX(id) AS cover_photo_id
               FROM photos
               WHERE status='copied' AND date_taken IS NOT NULL
               GROUP BY y, m
               ORDER BY y DESC, m DESC"""
        ).fetchall()

        # Pre-aggregate cities per (year, month) in one fast query
        ym_city_rows = conn.execute(
            """SELECT CAST(substr(date_taken, 1, 4) AS INTEGER) AS y,
                      CAST(substr(date_taken, 6, 2) AS INTEGER) AS m,
                      city, COUNT(*) AS cnt
               FROM photos
               WHERE status='copied' AND city IS NOT NULL AND city != ''
               GROUP BY y, m, city
               ORDER BY cnt DESC"""
        ).fetchall()
        ym_cities: dict = {}
        for r in ym_city_rows:
            ym_cities.setdefault((r["y"], r["m"]), []).append(r["city"])

        months = []
        for r in ym_rows:
            y, m = r["y"], r["m"]
            if not y or not m or m < 1 or m > 12:
                continue
            m_name = SPANISH_MONTHS[m]
            base_title = f"{m_name.capitalize()} {y}"
            c_list = []
            if (y, m, 0) in custom_map:
                c_list.extend(_split_label_cities(custom_map[(y, m, 0)]))
            for w in (1, 2, 3, 4):
                if (y, m, w) in custom_map:
                    c_list.extend(_split_label_cities(custom_map[(y, m, w)]))
            c_list.extend(ym_cities.get((y, m), []))
            cities = _dedupe_cities(c_list, max_cities=None)
            full_title = _month_title_with_cities(base_title, cities)
            if _matches(full_title):
                months.append({
                    "year": y,
                    "month": m,
                    "base_title": base_title,
                    "cities": cities,
                    "title": full_title,
                    "photo_count": r["photo_count"],
                    "cover_photo_id": r["cover_photo_id"],
                })
                if len(months) >= limit:
                    break

    return {
        "query": query,
        "places": places,
        "months": months,
    }


def get_gallery_city_photos(city_name: str, year: int | None = None) -> dict:
    """
    Return copied photos taken in *city_name* (accent-insensitive match on
    EXIF `photos.city` OR custom month/week locations).
    """
    import calendar
    target_norm = _norm_text(city_name)

    with _connect() as conn:
        # Find exact DB city spellings matching accent-insensitively
        all_cities = conn.execute(
            "SELECT DISTINCT city FROM photos WHERE status='copied' AND city IS NOT NULL AND city != ''"
        ).fetchall()
        matched_cities = [r["city"] for r in all_cities if _norm_text(r["city"]) == target_norm]

        photos_by_id = {}
        display_name = matched_cities[0] if matched_cities else city_name

        if matched_cities:
            placeholders = ",".join("?" for _ in matched_cities)
            params = list(matched_cities)
            year_clause = ""
            if year is not None:
                year_clause = " AND date_taken >= ? AND date_taken < ?"
                params.extend([f"{year:04d}-01-01", f"{year + 1:04d}-01-01"])
            rows = conn.execute(
                f"""SELECT id, filename, date_taken, width, height, size_bytes, city
                    FROM photos
                    WHERE status='copied' AND city IN ({placeholders}){year_clause}
                    ORDER BY date_taken DESC, id DESC""",
                params,
            ).fetchall()
            for r in rows:
                photos_by_id[r["id"]] = dict(r)

        # Also check custom_locations matching this city name
        custom_map = _get_custom_locations_map(conn, year)
        for (cy, cm, cw), lbl in custom_map.items():
            parts = _split_label_cities(lbl)
            if any(_norm_text(p) == target_norm for p in parts):
                m_start = f"{cy:04d}-{cm:02d}-01"
                m_end = f"{cy + 1:04d}-01-01" if cm == 12 else f"{cy:04d}-{cm + 1:02d}-01"
                if cw == 0:
                    s_str, e_str = m_start, m_end
                else:
                    ld = calendar.monthrange(cy, cm)[1]
                    d1, d2 = {1: (1, 7), 2: (8, 14), 3: (15, 21), 4: (22, ld)}[cw]
                    s_str = f"{cy:04d}-{cm:02d}-{d1:02d}"
                    e_str = f"{cy:04d}-{cm:02d}-{d2 + 1:02d}" if d2 < ld else m_end
                rows = conn.execute(
                    """SELECT id, filename, date_taken, width, height, size_bytes, city
                       FROM photos
                       WHERE status='copied' AND date_taken >= ? AND date_taken < ?
                       ORDER BY date_taken DESC, id DESC""",
                    (s_str, e_str),
                ).fetchall()
                for r in rows:
                    d = dict(r)
                    if not d.get("city"):
                        d["city"] = display_name
                    photos_by_id[r["id"]] = d

    photos = sorted(
        photos_by_id.values(),
        key=lambda p: (p.get("date_taken") or "", p["id"]),
        reverse=True,
    )
    return {
        "city": display_name,
        "year": year,
        "title": f"📍 {display_name}" + (f" ({year})" if year else ""),
        "photo_count": len(photos),
        "photos": photos,
    }


def get_gallery_map_points(year: int | None = None) -> dict:
    """
    Return aggregated GPS locations grouped by city for the interactive Travel Map.
    """
    params = []
    year_clause = ""
    if year is not None:
        year_clause = " AND date_taken >= ? AND date_taken < ?"
        params.extend([f"{year:04d}-01-01", f"{year + 1:04d}-01-01"])

    with _connect() as conn:
        rows = conn.execute(
            f"""SELECT city,
                       AVG(latitude) AS lat,
                       AVG(longitude) AS lon,
                       COUNT(*) AS photo_count,
                       MIN(substr(date_taken, 1, 4)) AS min_year,
                       MAX(substr(date_taken, 1, 4)) AS max_year,
                       MAX(id) AS cover_photo_id
                FROM photos
                WHERE status='copied'
                  AND latitude IS NOT NULL AND longitude IS NOT NULL
                  AND city IS NOT NULL AND city != ''{year_clause}
                GROUP BY city
                ORDER BY photo_count DESC""",
            params,
        ).fetchall()

        avail_years = [
            int(r["y"])
            for r in conn.execute(
                """SELECT DISTINCT substr(date_taken, 1, 4) AS y
                   FROM photos
                   WHERE status='copied' AND latitude IS NOT NULL
                     AND city IS NOT NULL AND city != ''
                   ORDER BY y DESC"""
            ).fetchall()
            if r["y"] and r["y"].isdigit()
        ]

    points = [dict(r) for r in rows]
    return {
        "year": year,
        "total_places": len(points),
        "total_geo_photos": sum(p["photo_count"] for p in points),
        "available_years": avail_years,
        "points": points,
    }
