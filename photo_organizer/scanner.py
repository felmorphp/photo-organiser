#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Walk a source directory, extract metadata from every image, and store
each file as a row in the `photos` table with status='todo'.
Supported extensions: jpg jpeg png heic heif tiff tif bmp webp raw cr2 nef arw dng gif
"""

import json
import os
import re
from datetime import datetime
from pathlib import Path

try:
    from PIL import Image
    from PIL.ExifTags import TAGS
    _PIL_OK = True
except ImportError:
    _PIL_OK = False

from .database import photo_exists, insert_photo, get_folder_counts
from .geo import city_from_image
from .paths import week_folder, numbered_name, build_cp_command

SUPPORTED_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".heic", ".heif",
    ".tiff", ".tif", ".bmp", ".webp",
    ".raw", ".cr2", ".nef", ".arw", ".dng", ".gif",
}


# ?? Date extraction ??????????????????????????????????????????????????????????

def _exif_date(filepath: Path):
    if not _PIL_OK:
        return None
    try:
        with Image.open(filepath) as img:
            exif = img._getexif()  # type: ignore[attr-defined]
            if exif:
                tags = {TAGS.get(k, k): v for k, v in exif.items()}
                raw = tags.get("DateTimeOriginal") or tags.get("DateTime")
                if raw:
                    return datetime.strptime(str(raw), "%Y:%m:%d %H:%M:%S")
    except Exception:
        pass
    return None


def _google_json_date(filepath: Path):
    for candidate in [
        filepath.parent / (filepath.name + ".json"),
        filepath.parent / (filepath.stem + ".json"),
    ]:
        if candidate.exists():
            try:
                data = json.loads(candidate.read_text(encoding="utf-8"))
                block = data.get("photoTakenTime") or data.get("creationTime")
                if block:
                    ts = int(block.get("timestamp", 0))
                    if ts > 0:
                        return datetime.utcfromtimestamp(ts)
            except Exception:
                pass
    return None


def _filename_date(filepath: Path):
    for pat in (r"(\d{4})(\d{2})(\d{2})", r"(\d{4})-(\d{2})-(\d{2})"):
        m = re.search(pat, filepath.stem)
        if m:
            try:
                return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            except ValueError:
                pass
    return None


def _best_date(filepath: Path):
    return (
        _exif_date(filepath)
        or _google_json_date(filepath)
        or _filename_date(filepath)
        or datetime.utcfromtimestamp(filepath.stat().st_mtime)
    )


# ?? Camera metadata ??????????????????????????????????????????????????????????

def _extract_meta(filepath: Path) -> dict:
    meta = {
        "date_taken":   None,
        "camera_make":  None,
        "camera_model": None,
        "width":        None,
        "height":       None,
        "size_bytes":   filepath.stat().st_size,
        "latitude":     None,
        "longitude":    None,
        "city":         None,
    }
    meta["date_taken"] = _best_date(filepath)

    if _PIL_OK:
        try:
            with Image.open(filepath) as img:
                meta["width"], meta["height"] = img.size
                # No EXIF camera make/model extraction
        except Exception:
            pass

    # No GPS, no reverse geocode
    meta["latitude"]  = None
    meta["longitude"] = None
    meta["city"]      = None

    return meta


# ?? Main scanner ?????????????????????????????????????????????????????????????

DEFAULT_DEST = "/Volumes/helper512/fotos"


def scan_directory(source_dir: str, dest_dir: str = DEFAULT_DEST) -> int:
    """
    Walk *source_dir* and add every image not yet in the database.
    Pre-computes dest_path and cp_command for each photo so the
    full copy plan is visible in the DB before any file is moved.
    Returns the count of newly added photos.
    """
    source = Path(source_dir).expanduser().resolve()
    if not source.exists():
        raise FileNotFoundError(f"Source directory not found: {source}")

    dest_root = Path(dest_dir).expanduser().resolve()

    folder_counts: dict[str, int] = get_folder_counts(str(dest_root))
    found = 0
    from .database import _connect
    for dirpath, dirs, filenames in os.walk(source):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for fname in sorted(filenames):
            ext = Path(fname).suffix.lower()
            if ext not in SUPPORTED_EXTENSIONS:
                continue
            if "screenshot" in fname.lower() or "screenshot" in dirpath.lower():
                continue
            full_path = str(Path(dirpath) / fname)
            if photo_exists(full_path):
                continue
            meta = _extract_meta(Path(full_path))
            # Duplicate detection by size/date and name/date
            is_duplicate = False
            with _connect() as conn:
                if meta["date_taken"] is not None:
                    date_str = meta["date_taken"].isoformat()
                else:
                    date_str = None
                row = conn.execute(
                    "SELECT id FROM photos WHERE size_bytes=? AND date_taken=?",
                    (meta["size_bytes"], date_str)
                ).fetchone()
                if row:
                    is_duplicate = True
                row2 = conn.execute(
                    "SELECT id FROM photos WHERE filename=? AND date_taken=?",
                    (fname, date_str)
                ).fetchone()
                if row2:
                    is_duplicate = True
            folder = week_folder(dest_root, meta["date_taken"])
            fkey   = str(folder)
            folder_counts[fkey] = folder_counts.get(fkey, 0) + 1
            n    = folder_counts[fkey]
            name = numbered_name(n, meta["city"], ext)
            dest = folder / name
            cp_cmd = build_cp_command(Path(full_path), dest)
            status = "duplicada" if is_duplicate else "todo"
            insert_photo(
                filename=fname,
                original_path=full_path,
                dest_path=str(dest),
                cp_command=cp_cmd,
                status=status,
                **meta,
            )
            found += 1
    return found
