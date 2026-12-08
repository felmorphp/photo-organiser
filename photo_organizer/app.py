"""
app.py
------
Flask web server ? Photo Organizer dashboard.

Default paths (pre-filled in the UI, always overridable):
  Source : /Volumes/second/032026/bck
  Dest   : /Volumes/helper512/fotos
"""

import io
import os
import subprocess
import types
from datetime import datetime
from pathlib import Path

from flask import Flask, Response, jsonify, render_template, request, send_file
from PIL import Image, ImageOps

from .database import (
    _connect,
    create_job,
    delete_photo_record,
    finish_job,
    get_gallery_months,
    get_gallery_week_photos,
    get_gallery_weeks,
    get_gallery_city_photos,
    get_gallery_map_points,
    get_gallery_years,
    search_gallery,
    get_jobs,
    get_photo_paths,
    get_photos_filtered,
    get_stats,
    get_video_paths,
    init_db,
    set_custom_location,
)
from .copier import copy_photos, prebuild_folders
from .scanner import scan_directory

# ?? Default paths ?????????????????????????????????????????????????????????????
DEFAULT_SOURCE = "/Volumes/second/122026"
DEFAULT_DEST   = "/Volumes/first/fotos"
THUMB_CACHE_DIR = Path(__file__).resolve().parent.parent / ".thumb_cache"
VIDEO_THUMB_BIN = Path(__file__).resolve().parent.parent / "tools" / "video_thumb"
ALLOWED_THUMB_SIZES = (400, 800, 1600)

app = Flask(__name__, template_folder="../templates", static_folder="../static")


# ?? Helpers ???????????????????????????????????????????????????????????????????

def _to_objects(rows):
    """
    Convert sqlite3.Row list into SimpleNamespace objects with proper types:
      - date_taken  ? datetime | None
      - copied      ? bool  (True when status=='copied')
    """
    result = []
    for row in rows:
        d = dict(row)
        raw_date = d.get("date_taken")
        if raw_date:
            try:
                d["date_taken"] = datetime.fromisoformat(str(raw_date))
            except (ValueError, TypeError):
                d["date_taken"] = None
        d["copied"] = d.get("status") == "copied"
        result.append(types.SimpleNamespace(**d))
    return result


# ?? HTML pages ????????????????????????????????????????????????????????????????

@app.route("/")
def index():
    stats = get_stats()
    return render_template(
        "index.html",
        total_photos=stats["total"],
        copied=stats["copied"],
        pending=stats["pending"],
        duplicates=stats["duplicates"],
        screenshots=stats["screenshots"],
        skipped=stats["skipped"],
        videos=stats["videos"],
        errors=stats["errors"],
        years=stats["years"],
        default_source=DEFAULT_SOURCE,
        default_dest=DEFAULT_DEST,
    )


@app.route("/photos")
def photos_page():
    stats = get_stats()
    return render_template(
        "photos.html",
        total_photos=stats["copied"],
        years=stats["years"],
        initial_year=request.args.get("year", type=int),
        initial_month=request.args.get("month", type=int),
        initial_week=request.args.get("week", type=int),
    )


# -- Visual Gallery JSON API --------------------------------------------------

@app.route("/api/gallery/years")
def api_gallery_years():
    years = get_gallery_years()
    total_photos = sum(y["photo_count"] for y in years)
    total_videos = sum(y["video_count"] for y in years)
    return jsonify({
        "total_photos": total_photos,
        "total_videos": total_videos,
        "years": years,
    })


@app.route("/api/gallery/years/<int:year>/months")
def api_gallery_months(year: int):
    months = get_gallery_months(year)
    return jsonify({
        "year": year,
        "total_photos": sum(m["photo_count"] for m in months),
        "total_videos": sum(m["video_count"] for m in months),
        "months": months,
    })


@app.route("/api/gallery/years/<int:year>/months/<int:month>/weeks")
def api_gallery_weeks(year: int, month: int):
    if month < 1 or month > 12:
        return jsonify({"error": "Invalid month"}), 400
    return jsonify(get_gallery_weeks(year, month))


@app.route("/api/gallery/search")
def api_gallery_search():
    q = (request.args.get("q") or "").strip()
    return jsonify(search_gallery(q))


@app.route("/api/gallery/city/<path:city_name>/photos")
def api_gallery_city_photos(city_name: str):
    year = request.args.get("year", type=int)
    return jsonify(get_gallery_city_photos(city_name, year=year))


@app.route("/api/gallery/map")
def api_gallery_map():
    year = request.args.get("year", type=int)
    return jsonify(get_gallery_map_points(year=year))


@app.route("/api/gallery/location", methods=["POST"])
def api_gallery_set_location():
    data = request.get_json(force=True) or {}
    try:
        year = int(data.get("year"))
        month = int(data.get("month"))
        week = int(data.get("week") or 0)
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid year/month/week"}), 400
    if month < 1 or month > 12 or week < 0 or week > 4:
        return jsonify({"error": "Out of range"}), 400
    label = str(data.get("label") or "").strip()
    set_custom_location(year, month, week, label)
    return jsonify({"ok": True, "year": year, "month": month, "week": week, "label": label})


@app.route("/api/gallery/years/<int:year>/months/<int:month>/weeks/<int:week>/photos")
def api_gallery_week_photos(year: int, month: int, week: int):
    if month < 1 or month > 12 or week < 1 or week > 4:
        return jsonify({"error": "Invalid month or week"}), 400
    return jsonify(get_gallery_week_photos(year, month, week))


def _resolve_photo_file(row) -> Path | None:
    if not row:
        return None
    for candidate in (row["dest_path"], row["original_path"]):
        if candidate:
            p = Path(candidate)
            if p.exists():
                return p
    return None


def _snap_size(raw_size: int) -> int:
    for s in ALLOWED_THUMB_SIZES:
        if raw_size <= s:
            return s
    return ALLOWED_THUMB_SIZES[-1]


@app.route("/api/thumb/<int:photo_id>")
def api_thumb(photo_id: int):
    req_size = request.args.get("size", default=400, type=int)
    size = _snap_size(req_size)

    cache_dir = THUMB_CACHE_DIR / str(size)
    cache_file = cache_dir / f"{photo_id}.jpg"

    if cache_file.exists():
        resp = send_file(cache_file, mimetype="image/jpeg")
        resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return resp

    row = get_photo_paths(photo_id)
    src = _resolve_photo_file(row)
    if not src:
        return "File not on disk", 404

    try:
        with Image.open(src) as img:
            img = ImageOps.exif_transpose(img)
            if img.mode not in ("RGB",):
                img = img.convert("RGB")
            img.thumbnail((size, size), Image.Resampling.LANCZOS)
            cache_dir.mkdir(parents=True, exist_ok=True)
            tmp_file = cache_dir / f"{photo_id}.{os.getpid()}.tmp.jpg"
            quality = 82 if size <= 800 else 88
            img.save(tmp_file, format="JPEG", quality=quality, optimize=True, progressive=True)
            tmp_file.replace(cache_file)
        resp = send_file(cache_file, mimetype="image/jpeg")
        resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return resp
    except Exception:
        # Fallback to original if Pillow cannot decode
        return send_file(src)


@app.route("/api/photo/<int:photo_id>", methods=["DELETE"])
def api_photo_delete(photo_id: int):
    row = delete_photo_record(photo_id)
    if not row:
        return jsonify({"error": "Photo not found"}), 404

    file_deleted = False
    dest_path = row.get("dest_path")
    if dest_path:
        p = Path(dest_path)
        # Only remove the organized gallery file (never touch source backups on /Volumes/second)
        try:
            if p.exists() and str(p).startswith("/Volumes/first/fotos/"):
                p.unlink()
                file_deleted = True
        except OSError:
            pass

    # Clean cached thumbnails across all sizes
    for s in ALLOWED_THUMB_SIZES:
        cf = THUMB_CACHE_DIR / str(s) / f"{photo_id}.jpg"
        if cf.exists():
            try:
                cf.unlink()
            except OSError:
                pass

    return jsonify({"ok": True, "id": photo_id, "file_deleted": file_deleted})


@app.route("/api/photo/<int:photo_id>/full")
def api_photo_full(photo_id: int):
    row = get_photo_paths(photo_id)
    src = _resolve_photo_file(row)
    if not src:
        return "File not on disk", 404
    download = request.args.get("download") == "1"
    resp = send_file(src, as_attachment=download, download_name=row["filename"] if download else None)
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp


def _resolve_video_file(row) -> Path | None:
    if not row:
        return None
    candidates = [row["dest_path"], row["original_path"]]
    if row["dest_path"]:
        candidates.append(str(Path("/Volumes/first/videos") / Path(row["dest_path"]).name))
    for c in candidates:
        if c:
            p = Path(c)
            if p.exists():
                return p
    return None


def _get_ffmpeg_exe() -> str | None:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def _extract_video_frame(src: Path, dst: Path, seconds: float = 1.0) -> bool:
    """
    Extract a single preview JPEG frame at *seconds* (default t=1.0s).
    Uses FFmpeg (supports VP9, AVC, HEVC, MOV, MKV, AVI) with fast input seek,
    and falls back to native AVFoundation helper if FFmpeg is unavailable.
    """
    ffmpeg = _get_ffmpeg_exe()
    if ffmpeg:
        for seek in (f"{seconds:.2f}", "0.00"):
            try:
                res = subprocess.run(
                    [
                        ffmpeg,
                        "-hide_banner",
                        "-loglevel", "error",
                        "-ss", seek,
                        "-i", str(src),
                        "-frames:v", "1",
                        "-vf", "scale=480:480:force_original_aspect_ratio=decrease",
                        "-q:v", "4",
                        "-y",
                        str(dst),
                    ],
                    capture_output=True,
                    timeout=15,
                )
                if res.returncode == 0 and dst.exists() and dst.stat().st_size > 0:
                    return True
            except Exception:
                pass
    if VIDEO_THUMB_BIN.exists():
        try:
            res = subprocess.run(
                [str(VIDEO_THUMB_BIN), str(src), str(dst), f"{seconds:.2f}", "480"],
                capture_output=True,
                timeout=15,
            )
            if res.returncode == 0 and dst.exists() and dst.stat().st_size > 0:
                return True
        except Exception:
            pass
    return False


@app.route("/api/video/<int:video_id>/thumb", methods=["GET"])
def api_video_thumb(video_id: int):
    cache_dir = THUMB_CACHE_DIR / "videos"
    cache_file = cache_dir / f"{video_id}.jpg"

    if cache_file.exists():
        resp = send_file(cache_file, mimetype="image/jpeg")
        resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return resp

    row = get_video_paths(video_id)
    src = _resolve_video_file(row)
    if not src:
        return "Video file not found", 404

    cache_dir.mkdir(parents=True, exist_ok=True)
    tmp_file = cache_dir / f"{video_id}.{os.getpid()}.tmp.jpg"
    try:
        if _extract_video_frame(src, tmp_file, seconds=1.0):
            tmp_file.replace(cache_file)
            resp = send_file(cache_file, mimetype="image/jpeg")
            resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
            return resp
    finally:
        if tmp_file.exists():
            try:
                tmp_file.unlink()
            except OSError:
                pass
    return "Could not generate video thumbnail", 404


@app.route("/api/video/<int:video_id>/stream")
def api_video_stream(video_id: int):
    row = get_video_paths(video_id)
    src = _resolve_video_file(row)
    if not src:
        return "Video not on disk", 404
    return send_file(src, conditional=True)


# ?? JSON API ??????????????????????????????????????????????????????????????????

@app.route("/api/stats")
def api_stats():
    return jsonify(get_stats())


@app.route("/api/jobs")
def api_jobs():
    jobs = get_jobs()
    return jsonify([dict(j) for j in jobs])


@app.route("/api/scan", methods=["POST"])
def api_scan():
    data       = request.get_json(force=True)
    source_dir = (data.get("source_dir") or "").strip() or DEFAULT_SOURCE
    dest_dir   = (data.get("dest_dir") or "").strip() or DEFAULT_DEST

    if not Path(source_dir).expanduser().exists():
        return jsonify({"error": f"Directory not found: {source_dir}"}), 400

    job_id = create_job(source_dir=source_dir, dest_dir=dest_dir)
    try:
        found = scan_directory(source_dir, dest_dir)
        finish_job(job_id, status="done", total_found=found)
        return jsonify({"job_id": job_id, "found": found})
    except Exception as exc:
        finish_job(job_id, status="error", message=str(exc))
        return jsonify({"error": str(exc)}), 500


@app.route("/api/copy", methods=["POST"])
def api_copy():
    data     = request.get_json(force=True)
    dest_dir = (data.get("dest_dir") or "").strip() or DEFAULT_DEST

    job_id = create_job(source_dir="(pending photos)", dest_dir=dest_dir)
    try:
        counters = copy_photos(dest_dir)
        finish_job(
            job_id,
            status="done",
            total_copied=counters["copied"],
            message=f"copied={counters['copied']} skipped={counters['skipped']} errors={counters['errors']}",
        )
        return jsonify({"job_id": job_id, **counters})
    except Exception as exc:
        finish_job(job_id, status="error", message=str(exc))
        return jsonify({"error": str(exc)}), 500


@app.route("/api/prebuild", methods=["POST"])
def api_prebuild():
    """Pre-create folder tree on the destination stick without copying."""
    data     = request.get_json(force=True)
    dest_dir = (data.get("dest_dir") or "").strip() or DEFAULT_DEST
    try:
        n = prebuild_folders(Path(dest_dir).expanduser().resolve())
        return jsonify({"ok": True, "folders_created": n})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/photo/<int:photo_id>/thumb")
def photo_thumb(photo_id: int):
    with _connect() as conn:
        row = conn.execute(
            "SELECT original_path, dest_path FROM photos WHERE id=?",
            (photo_id,),
        ).fetchone()
    if not row:
        return "Not found", 404
    path = row["dest_path"] or row["original_path"]
    if not path or not Path(path).exists():
        return "File not on disk", 404
    return send_file(path)


# ?? Entry point ???????????????????????????????????????????????????????????????

def create_app():
    init_db()
    return app
