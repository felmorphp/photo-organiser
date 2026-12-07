"""
paths.py
--------
Shared destination path logic used by both scanner (at insert time)
and copier (at execute time).

Destination structure:
  <dest_root>/YYYY/MM/W1-W4/<n>[_City].ext

  e.g.  /Volumes/helper512/fotos/2024/03/W2/5_Bruxelles.jpg
        /Volumes/helper512/fotos/2019/11/W4/12.jpg

Filename rules:
  - Sequential integer per week folder, starting from 1.
  - City name appended if GPS geolocation is available.
  - Original file extension kept, lowercased.
  - Spaces/hyphens in city name replaced with underscores.
"""

import shlex
from datetime import datetime
from pathlib import Path
from typing import Optional


def week_label(day: int) -> str:
    if day <= 7:
        return "W1"
    if day <= 14:
        return "W2"
    if day <= 21:
        return "W3"
    return "W4"


def week_folder(dest_root: Path, date_taken) -> Path:
    """Return the week folder Path for a given date (does not create dirs)."""
    import os
    dt = _parse_date(date_taken)
    if dt:
        folder = dest_root / dt.strftime("%Y") / dt.strftime("%m") / week_label(dt.day)
        # Crear la carpeta si no existe
        os.makedirs(folder, exist_ok=True)
        return folder
    folder = dest_root / "Unknown" / "00" / "W0"
    os.makedirs(folder, exist_ok=True)
    return folder


def safe_city(city: str) -> str:
    return city.strip().replace(" ", "_").replace("-", "_")


def numbered_name(n: int, city: Optional[str], ext: str) -> str:
    """
    Build the destination filename.
      (5, 'Bruxelles', '.jpg')  ?  '5_Bruxelles.jpg'
      (5, None,        '.jpg')  ?  '5.jpg'
    """
    ext = ext.lower()
    return f"{n}_{safe_city(city)}{ext}" if city else f"{n}{ext}"


def build_cp_command(src: Path, dest: Path) -> str:
    """Return the shell cp command that will copy src to dest."""
    return f"cp -n {shlex.quote(str(src))} {shlex.quote(str(dest))}"


def _parse_date(value) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        for fmt in (None,):  # fromisoformat covers all ISO variants
            try:
                return datetime.fromisoformat(value)
            except ValueError:
                pass
    return None
