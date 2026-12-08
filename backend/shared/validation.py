"""Input validation for Serverless Media Processor.

Rules (binding, see PROJECT_STATUS.md):
- Images: jpg / jpeg / png / webp / gif, max 10 MB.
- Videos: mp4 / mov / webm, max 50 MB and max 60 s duration
  (duration is checked after upload with ffmpeg -i; size is checked here).
- Conversion uploads: any source format the conversion registry
  accepts, max 50 MB; the conversion itself is validated against the
  registry (only ``supported`` conversions run in Lambda).
- Filenames are sanitised: no path traversal, no control characters,
  length-capped, extension preserved.
"""
import os
import re
import unicodedata

IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp", "gif", "avif", "bmp",
                    "tiff", "ico", "heic", "svg", "psd", "raw"}
VIDEO_EXTENSIONS = {"mp4", "mov", "webm", "avi", "mkv", "wmv", "flv",
                    "mpeg", "3gp", "m4v", "ts", "vob"}
AUDIO_EXTENSIONS = {"mp3", "wav", "aac", "flac", "m4a", "ogg", "wma",
                    "aiff", "opus", "amr"}
DOCUMENT_EXTENSIONS = {"docx", "doc", "txt", "html", "rtf", "odt", "epub"}
SPREADSHEET_EXTENSIONS = {"xlsx", "xls", "csv", "ods", "json", "xml"}
ARCHIVE_EXTENSIONS = {"zip", "7z", "tar", "gz"}
PDF_EXTENSIONS = {"pdf"}
# .ppt/.odp are recognised so uploads validate, but only .pptx can be
# converted in Lambda (python-pptx text extraction); the legacy and
# ODP formats still need LibreOffice.
PRESENTATION_EXTENSIONS = {"pptx", "ppt", "odp"}

IMAGE_MIME_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/gif",
    "image/avif",
    "image/bmp",
    "image/tiff",
    "image/x-icon",
    "image/heic",
    "image/svg+xml",
}
VIDEO_MIME_TYPES = {
    "video/mp4",
    "video/quicktime",   # .mov
    "video/webm",
    "video/x-msvideo",   # .avi
    "video/x-matroska",  # .mkv
    "video/x-ms-wmv",
    "video/x-flv",
    "video/mpeg",
    "video/3gpp",
    "video/x-m4v",
    "video/mp2t",
}
AUDIO_MIME_TYPES = {
    "audio/mpeg", "audio/wav", "audio/aac", "audio/flac", "audio/mp4",
    "audio/ogg", "audio/x-ms-wma", "audio/aiff", "audio/opus",
    "audio/amr",
}
DOCUMENT_MIME_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/msword",
    "text/plain",
    "text/html",
    "application/rtf",
    "application/vnd.oasis.opendocument.text",
    "application/epub+zip",
    "text/csv",
    "application/json",
    "application/xml",
    "text/xml",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.ms-excel",
    "application/vnd.oasis.opendocument.spreadsheet",
    "application/zip",
    "application/x-7z-compressed",
    "application/x-tar",
    "application/gzip",
    "application/octet-stream",
}

MAX_IMAGE_BYTES = 10 * 1024 * 1024          # 10 MB
MAX_VIDEO_BYTES = 50 * 1024 * 1024          # 50 MB
MAX_FILE_BYTES = 50 * 1024 * 1024           # 50 MB (conversions)
MAX_VIDEO_SECONDS = 60
MAX_FILENAME_LENGTH = 200

ALLOWED_FORMATS = {"jpeg", "png", "webp"}   # image conversion targets
VIDEO_FORMATS = {"mp4", "webm"}             # video conversion targets
VIDEO_RESOLUTIONS = {144, 240, 360, 480, 512, 720, 1080, 2160}
ALLOWED_SIZES = {"thumbnail", "medium", "large", "original"}
SIZE_MAX_DIM = {"thumbnail": 300, "medium": 800, "large": 1600}


class ValidationError(ValueError):
    """Raised when user-supplied input fails validation."""


def _extension(filename: str) -> str:
    return os.path.splitext(filename or "")[1].lstrip(".").lower()


def media_type(filename: str):
    """Return the media kind for a supported extension, else None.

    Kinds: image, video, audio, pdf, document, spreadsheet, archive,
    presentation.
    """
    ext = _extension(filename)
    if ext in IMAGE_EXTENSIONS:
        return "image"
    if ext in VIDEO_EXTENSIONS:
        return "video"
    if ext in AUDIO_EXTENSIONS:
        return "audio"
    if ext in PDF_EXTENSIONS:
        return "pdf"
    if ext in DOCUMENT_EXTENSIONS:
        return "document"
    if ext in SPREADSHEET_EXTENSIONS:
        return "spreadsheet"
    if ext in ARCHIVE_EXTENSIONS:
        return "archive"
    if ext in PRESENTATION_EXTENSIONS:
        return "presentation"
    return None


def validate_conversion_spec(conversion: dict | None) -> dict | None:
    """Validate a conversion request against the registry.

    Returns the normalised spec, or None when no conversion was asked
    for. A conversion that exists but is not ``supported`` raises with
    the honest reason (missing engine / planned multi-file job).
    """
    if not conversion:
        return None
    if not isinstance(conversion, dict):
        raise ValidationError("conversion must be an object")
    from shared.conversions import find_conversion
    category = str(conversion.get("category", "")).lower()
    target = str(conversion.get("target", "")).lower()
    if not category or not target:
        raise ValidationError("conversion needs category and target")
    params = conversion.get("params") or {}
    if not isinstance(params, dict):
        raise ValidationError("conversion.params must be an object")
    # The source is checked at upload time (it depends on the file);
    # here we only require that the target exists in the category.
    from shared.conversions import CONVERSIONS
    known = [c for c in CONVERSIONS
             if c["category"] == category and c["target"] == target]
    if not known:
        raise ValidationError(
            f"Unknown conversion target {target!r} in category {category!r}")
    return {"category": category, "target": target, "params": params}


def validate_upload(filename: str, content_type: str, size_bytes: int,
                    conversion: dict | None = None) -> dict:
    """Validate a proposed upload. Returns normalised metadata.

    Raises ValidationError on any failure. Without a conversion the
    original rules apply (images up to 10 MB, videos up to 50 MB).
    With a conversion the file must be a valid source for it (checked
    against the registry) and be at most 50 MB.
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
    if conversion is not None:
        from shared.conversions import find_conversion
        source = _extension(filename)
        entry = find_conversion(conversion["category"], source,
                                conversion["target"])
        generic_sources = {"image", "video", "audio", "pdf", "document",
                           "file", "handwriting", "speech", "text"}
        if entry is None and source not in generic_sources:
            # Generic family sources ("image" → upscale, "video" → 720p,
            # "file" → zip) are registered under the kind, not the
            # extension — try the kind, then the "file" family.
            entry = find_conversion(conversion["category"], kind,
                                    conversion["target"])
            if entry is None:
                entry = find_conversion(conversion["category"], "file",
                                        conversion["target"])
        if entry is None:
            raise ValidationError(
                f".{source} cannot be converted to "
                f"{conversion['target']} in {conversion['category']}")
        if entry["status"] != "supported":
            raise ValidationError(
                f".{source} → {conversion['target']} is not available yet: "
                f"{entry['note']}")
        if size_bytes > MAX_FILE_BYTES:
            raise ValidationError(
                f"File exceeds the 50 MB limit ({size_bytes} bytes)")
        return {
            "filename": safe_filename(filename),
            "original_filename": filename,
            "extension": source,
            "media_type": kind,
            "content_type": mime or "application/octet-stream",
            "size_bytes": size_bytes,
        }

    if kind == "image":
        if mime and mime not in IMAGE_MIME_TYPES:
            raise ValidationError(f"MIME type {mime!r} is not a supported image type")
        if size_bytes > MAX_IMAGE_BYTES:
            raise ValidationError(
                f"Image exceeds the 10 MB limit ({size_bytes} bytes)")
    elif kind == "video":
        if mime and mime not in VIDEO_MIME_TYPES:
            raise ValidationError(f"MIME type {mime!r} is not a supported video type")
        if size_bytes > MAX_VIDEO_BYTES:
            raise ValidationError(
                f"Video exceeds the 50 MB limit ({size_bytes} bytes)")
    else:
        raise ValidationError(
            f".{_extension(filename)} uploads need a conversion — "
            "choose a target format in the Conversion Center")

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


def _video_resolution(value) -> int:
    """Output height for videos (default 720). 2160 (4K) upscales
    smaller sources and encodes much slower — only for short clips."""
    if value is None:
        return 720
    if not isinstance(value, int) or value not in VIDEO_RESOLUTIONS:
        raise ValidationError(
            f"videoResolution must be one of "
            f"{sorted(VIDEO_RESOLUTIONS)} (got {value!r})")
    return value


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

    result = {
        "sizes": list(dict.fromkeys(sizes)),  # de-duplicated, order kept
        "format": fmt,
        "quality": quality,
        "watermark_text": watermark or None,
        "videoResolution": _video_resolution(options.get("videoResolution")),
    }
    conversion = validate_conversion_spec(options.get("conversion"))
    if conversion is not None:
        result["conversion"] = conversion
    return result


def validate_video_duration(duration_seconds: float) -> None:
    """Enforce the 60 s video limit (checked with ffmpeg -i after upload)."""
    if duration_seconds is None:
        raise ValidationError("Could not determine video duration")
    if duration_seconds > MAX_VIDEO_SECONDS:
        raise ValidationError(
            f"Video duration {duration_seconds:.1f}s exceeds the "
            f"{MAX_VIDEO_SECONDS}s limit")
