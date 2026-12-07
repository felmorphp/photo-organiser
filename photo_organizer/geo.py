"""
geo.py
------
Extract GPS coordinates from image EXIF data and reverse-geocode to a
human-readable city name.

Uses offline `reverse-geocode` when installed (instant, zero API limits),
falling back to Nominatim (`geopy`) if unavailable.
"""

from functools import lru_cache
from pathlib import Path
from typing import Optional, Tuple

try:
    from PIL import Image
    from PIL.ExifTags import GPSTAGS
    _PIL_OK = True
except ImportError:
    _PIL_OK = False

try:
    import reverse_geocode as _rg
    _OFFLINE_RG_OK = True
except ImportError:
    _rg = None
    _OFFLINE_RG_OK = False

try:
    from geopy.geocoders import Nominatim
    from geopy.exc import GeocoderTimedOut, GeocoderServiceError
    _GEOPY_OK = True
except ImportError:
    _GEOPY_OK = False

_geolocator = None
GPS_IFD_TAG = 0x8825  # 34853


def _get_geolocator():
    global _geolocator
    if _geolocator is None and _GEOPY_OK:
        _geolocator = Nominatim(user_agent="photo-organizer/1.0", timeout=5)
    return _geolocator


# -- EXIF GPS extraction ------------------------------------------------------

def _rational_to_float(val) -> float:
    if isinstance(val, tuple) and len(val) == 2:
        num, den = val
        return float(num) / float(den) if den else 0.0
    return float(val)


def _to_decimal(values, ref: str) -> Optional[float]:
    """Convert EXIF DMS rational tuple to signed decimal degrees."""
    if not values or len(values) < 3:
        return None
    try:
        d = _rational_to_float(values[0])
        m = _rational_to_float(values[1])
        s = _rational_to_float(values[2])
        decimal = d + m / 60.0 + s / 3600.0
        if str(ref).strip().upper() in ("S", "W"):
            decimal = -decimal
        if decimal != decimal:  # NaN guard
            return None
        return decimal
    except Exception:
        return None


def get_gps_from_exif(filepath: Path) -> Tuple[Optional[float], Optional[float]]:
    """
    Return (latitude, longitude) decimal degrees from image EXIF, or (None, None).
    Uses modern Pillow `getexif().get_ifd(0x8825)` with legacy `_getexif()` fallback.
    """
    if not _PIL_OK:
        return None, None
    try:
        with Image.open(filepath) as img:
            gps_raw = None
            exif = img.getexif()
            if exif:
                gps_raw = exif.get_ifd(GPS_IFD_TAG)
            if not gps_raw and hasattr(img, "_getexif"):
                legacy = img._getexif()  # type: ignore[attr-defined]
                if legacy:
                    gps_raw = legacy.get(GPS_IFD_TAG)
            if not gps_raw:
                return None, None

            gps = {GPSTAGS.get(k, k): v for k, v in gps_raw.items()}
            lat = _to_decimal(gps.get("GPSLatitude"), str(gps.get("GPSLatitudeRef", "N")))
            lon = _to_decimal(gps.get("GPSLongitude"), str(gps.get("GPSLongitudeRef", "E")))

            if lat is None or lon is None:
                return None, None
            # Reject null-island bogus coordinates
            if abs(lat) < 0.0001 and abs(lon) < 0.0001:
                return None, None
            if -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0:
                return lat, lon
    except Exception:
        pass
    return None, None


# -- Reverse geocoding --------------------------------------------------------

@lru_cache(maxsize=8192)
def _cached_reverse(lat_r: float, lon_r: float) -> Optional[str]:
    """
    Cached city lookup for coordinates rounded to 2 decimal places (~1 km).
    Prefers instant offline `reverse-geocode`, falling back to Nominatim.
    """
    if _OFFLINE_RG_OK and _rg is not None:
        try:
            res = _rg.get((lat_r, lon_r))
            if res and res.get("city"):
                return str(res["city"]).strip() or None
        except Exception:
            pass

    geo = _get_geolocator()
    if geo is None:
        return None
    try:
        location = geo.reverse((lat_r, lon_r), exactly_one=True, language="es")
        if location is None:
            return None
        addr = location.raw.get("address", {})
        city = (
            addr.get("city")
            or addr.get("town")
            or addr.get("village")
            or addr.get("municipality")
            or addr.get("county")
            or addr.get("state")
        )
        return city or None
    except (GeocoderTimedOut, GeocoderServiceError):
        return None
    except Exception:
        return None


def reverse_geocode(lat: float, lon: float) -> Optional[str]:
    """Return a city name for the given coordinates, or None."""
    if lat is None or lon is None:
        return None
    return _cached_reverse(round(lat, 2), round(lon, 2))


def city_from_image(filepath: Path) -> Tuple[Optional[float], Optional[float], Optional[str]]:
    """
    Extract GPS + reverse-geocode city in one call.
    Returns (latitude, longitude, city_name) — any field may be None.
    """
    lat, lon = get_gps_from_exif(filepath)
    city = reverse_geocode(lat, lon) if (lat is not None and lon is not None) else None
    return lat, lon, city
