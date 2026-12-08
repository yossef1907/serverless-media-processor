"""Input validation for Serverless Media Processor.

Rules (binding, see PROJECT_STATUS.md):
- Images: jpg / jpeg / png / webp / gif, max 10 MB.
- Videos: mp4 / mov / webm, max 50 MB and max 60 s duration
  (duration is checked after upload with ffprobe; size is checked here).
- Filenames are sanitised: no path traversal, no control characters,
  length-capped, extension preserved.
"""
import os
import re
import unicodedata

IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp", "gif"}
VIDEO_EXTENSIONS = {"mp4", "mov", "webm"}

IMAGE_MIME_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/gif",
}
VIDEO_MIME_TYPES = {
    "video/mp4",
    "video/quicktime",   # .mov
    "video/webm",
}

MAX_IMAGE_BYTES = 10 * 1024 * 1024          # 10 MB
MAX_VIDEO_BYTES = 50 * 1024 * 1024          # 50 MB
MAX_VIDEO_SECONDS = 60
MAX_FILENAME_LENGTH = 200

ALLOWED_FORMATS = {"jpeg", "png", "webp"}   # image conversion targets
VIDEO_FORMATS = {"mp4", "webm"}             # video conversion targets
ALLOWED_SIZES = {"thumbnail", "medium", "large", "original"}
SIZE_MAX_DIM = {"thumbnail": 300, "medium": 800, "large": 1600}


class ValidationError(ValueError):
    """Raised when user-supplied input fails validation."""


def _extension(filename: str) -> str:
    return os.path.splitext(filename or "")[1].lstrip(".").lower()


def media_type(filename: str):
    """Return 'image' or 'video' for a supported extension, else None."""
    ext = _extension(filename)
    if ext in IMAGE_EXTENSIONS:
        return "image"
    if ext in VIDEO_EXTENSIONS:
        return "video"
    return None


def validate_upload(filename: str, content_type: str, size_bytes: int) -> dict:
    """Validate a proposed upload. Returns normalised metadata.

    Raises ValidationError on any failure. Checks extension, MIME type
    (must match the extension family) and size limit.
    """
    if not filename or not isinstance(filename, str):
        raise ValidationError("filename is required")
    if size_bytes is None or not isinstance(size_bytes, int) or size_bytes <= 0:
        raise ValidationError("size_bytes must be a positive integer")

    kind = media_type(filename)
    if kind is None:
        raise ValidationError(
            f"Unsupported file type: .{_extension(filename) or '?'} — "
            "supported images: jpg, jpeg, png, webp, gif; "
            "supported videos: mp4, mov, webm"
        )

    mime = (content_type or "").split(";")[0].strip().lower()
    if kind == "image":
        if mime and mime not in IMAGE_MIME_TYPES:
            raise ValidationError(f"MIME type {mime!r} is not a supported image type")
        if size_bytes > MAX_IMAGE_BYTES:
            raise ValidationError(
                f"Image exceeds the 10 MB limit ({size_bytes} bytes)")
    else:
        if mime and mime not in VIDEO_MIME_TYPES:
            raise ValidationError(f"MIME type {mime!r} is not a supported video type")
        if size_bytes > MAX_VIDEO_BYTES:
            raise ValidationError(
                f"Video exceeds the 50 MB limit ({size_bytes} bytes)")

    return {
        "filename": safe_filename(filename),
        "original_filename": filename,
        "extension": _extension(filename),
        "media_type": kind,
        "content_type": mime or ("image/jpeg" if kind == "image"
                                 else "video/mp4"),
        "size_bytes": size_bytes,
    }


def safe_filename(filename: str) -> str:
    """Strip directories, normalise unicode, keep only safe characters.

    Prevents path traversal (``../../etc/passwd`` -> ``passwd``) and
    control-character injection. Preserves the extension.
    """
    name = os.path.basename(filename or "file")
    name = unicodedata.normalize("NFKD", name)
    name = name.encode("ascii", "ignore").decode("ascii")
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", name)
    name = name.strip("._")
    if not name:
        name = "file"
    # Keep the extension, truncate the stem to the length cap.
    stem, dot, ext = name.rpartition(".")
    if dot and ext:
        stem = stem[: MAX_FILENAME_LENGTH - len(ext) - 1]
        name = f"{stem}.{ext.lower()}"
    else:
        name = name[:MAX_FILENAME_LENGTH]
    return name


def validate_processing_options(options: dict | None) -> dict:
    """Validate/normalise user processing options. Returns safe defaults."""
    options = options or {}
    sizes = options.get("sizes")
    if sizes is None:
        sizes = ["thumbnail", "medium", "large"]
    if not isinstance(sizes, list) or not sizes:
        raise ValidationError("sizes must be a non-empty list")
    bad = [s for s in sizes if s not in ALLOWED_SIZES]
    if bad:
        raise ValidationError(f"Unsupported output size(s): {bad}")

    fmt = str(options.get("format", "jpeg")).lower()
    if fmt == "jpg":
        fmt = "jpeg"
    if fmt not in ALLOWED_FORMATS | VIDEO_FORMATS:
        raise ValidationError(f"Unsupported output format: {fmt!r}")

    quality = options.get("quality", 80)
    if not isinstance(quality, int) or not 1 <= quality <= 100:
        raise ValidationError("quality must be an integer between 1 and 100")

    watermark = options.get("watermark_text")
    if watermark is not None:
        if not isinstance(watermark, str) or len(watermark) > 100:
            raise ValidationError("watermark_text must be a string of <= 100 chars")
        watermark = watermark.strip()

    return {
        "sizes": list(dict.fromkeys(sizes)),  # de-duplicated, order kept
        "format": fmt,
        "quality": quality,
        "watermark_text": watermark or None,
    }


def validate_video_duration(duration_seconds: float) -> None:
    """Enforce the 60 s video limit (checked with ffprobe after upload)."""
    if duration_seconds is None:
        raise ValidationError("Could not determine video duration")
    if duration_seconds > MAX_VIDEO_SECONDS:
        raise ValidationError(
            f"Video duration {duration_seconds:.1f}s exceeds the "
            f"{MAX_VIDEO_SECONDS}s limit")
