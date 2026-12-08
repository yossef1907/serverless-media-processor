"""Media processing core (Pillow images, ffmpeg video).

Pure functions operating on bytes / local files so they can be unit
tested without AWS. Limits (binding): images <= 10 MB, videos
<= 50 MB and <= 60 s. Image outputs keep aspect ratio (max-dimension
resize): thumbnail 300, medium 800, large 1600.
"""
import io
import os
import re
import subprocess

from PIL import Image, ImageDraw, ImageFont

from shared.validation import (
    ALLOWED_FORMATS,
    SIZE_MAX_DIM,
    ValidationError,
    validate_video_duration,
)

# Pillow format names and MIME types for conversion targets.
FORMAT_MAP = {
    "jpeg": ("JPEG", "image/jpeg", "jpg"),
    "png": ("PNG", "image/png", "png"),
    "webp": ("WEBP", "image/webp", "webp"),
}

FFMPEG_TIMEOUT_SECONDS = 240  # well inside the Lambda 15-min limit


def _apply_watermark(image: Image.Image, text: str) -> Image.Image:
    """Bottom-right semi-transparent text watermark."""
    if not text:
        return image
    base = image.convert("RGBA") if image.mode != "RGBA" else image.copy()
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    try:
        font = ImageFont.truetype("DejaVuSans.ttf",
                                  max(14, base.width // 40))
    except OSError:
        font = ImageFont.load_default()
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x, y = base.width - tw - 16, base.height - th - 16
    draw.rectangle([x - 8, y - 4, x + tw + 8, y + th + 4],
                   fill=(0, 0, 0, 110))
    draw.text((x, y), text, font=font, fill=(255, 255, 255, 220))
    return Image.alpha_composite(base, overlay)


def _encode(image: Image.Image, fmt: str, quality: int) -> bytes:
    """Encode a Pillow image to bytes in the requested format."""
    pil_format, _, _ = FORMAT_MAP[fmt]
    out = image
    if fmt == "jpeg" and out.mode in ("RGBA", "LA", "P"):
        out = out.convert("RGB")
    buf = io.BytesIO()
    save_kwargs = {"format": pil_format}
    if fmt in ("jpeg", "webp"):
        save_kwargs["quality"] = quality
        save_kwargs["optimize"] = True
    if fmt == "webp":
        save_kwargs["method"] = 4
    out.save(buf, **save_kwargs)
    return buf.getvalue()


def process_image(data: bytes, options: dict) -> list[dict]:
    """Resize / convert / watermark an image.

    ``options``: {sizes: [thumbnail|medium|large|original],
    format: jpeg|png|webp, quality: 1-100, watermark_text: str|None}.
    Returns a list of {label, data, content_type, width, height}.
    """
    fmt = options.get("format", "jpeg")
    if fmt not in ALLOWED_FORMATS:
        raise ValidationError(f"Unsupported output format: {fmt}")
    quality = int(options.get("quality", 80))
    watermark = options.get("watermark_text")
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except Exception as exc:
        raise ValidationError(f"Could not decode image: {exc}") from exc

    outputs = []
    for label in options.get("sizes", ["thumbnail", "medium", "large"]):
        if label == "original":
            resized = image.copy()
        else:
            max_dim = SIZE_MAX_DIM[label]
            resized = image.copy()
            resized.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
        if watermark:
            resized = _apply_watermark(resized, watermark)
        _, mime, ext = FORMAT_MAP[fmt]
        outputs.append({
            "label": label,
            "data": _encode(resized, fmt, quality),
            "content_type": mime,
            "width": resized.width,
            "height": resized.height,
            "extension": ext,
        })
    return outputs


def image_info(data: bytes) -> dict:
    with Image.open(io.BytesIO(data)) as image:
        return {"format": (image.format or "").lower(),
                "width": image.width, "height": image.height,
                "mode": image.mode}


# --- Video ------------------------------------------------------------------
def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True,
                          timeout=FFMPEG_TIMEOUT_SECONDS)


_DURATION_RE = re.compile(r"Duration: (\d+):(\d+):([\d.]+)")
_VIDEO_STREAM_RE = re.compile(
    r"Stream #\d+:\d+.*Video: (\w+)[^,]*, [^,]*, (\d+)x(\d+)")
_INPUT_FORMAT_RE = re.compile(r"Input #\d+, ([^,]+(?:,[^,]+)*), from ")


def probe_video(path: str) -> dict:
    """Video metadata via ``ffmpeg -i`` — no ffprobe in the Lambda layer.

    The layer ships ffmpeg only: ffprobe's ~75 MB would push the
    function code + layer over Lambda's 250 MB limit (seen live:
    301,444,972 bytes on 2026-12-08, deploy rolled back). ``ffmpeg -i``
    with no output file prints the same metadata to stderr and exits
    non-zero, which is expected here — only a missing Duration line
    means the file could not be read.
    """
    result = _run(["ffmpeg", "-i", path])
    text = result.stderr or ""
    match = _DURATION_RE.search(text)
    if not match:
        raise ValidationError(
            f"Could not read video metadata: {text.strip()[:300]}")
    hours, minutes, seconds = match.groups()
    duration = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
    video = _VIDEO_STREAM_RE.search(text)
    fmt = _INPUT_FORMAT_RE.search(text)
    return {
        "durationSeconds": duration,
        "width": int(video.group(2)) if video else 0,
        "height": int(video.group(3)) if video else 0,
        "codec": video.group(1) if video else None,
        "format": fmt.group(1) if fmt else None,
        "sizeBytes": os.path.getsize(path),
    }


def extract_video_thumbnail(path: str) -> bytes:
    """JPEG thumbnail of the frame at 1 s, max 800 px wide."""
    out = path + ".thumb.jpg"
    result = _run(["ffmpeg", "-y", "-v", "error", "-ss", "1", "-i", path,
                   "-frames:v", "1", "-vf", "scale=800:-1", out])
    if result.returncode != 0 or not os.path.exists(out):
        raise ValidationError(
            f"Thumbnail extraction failed: {result.stderr.strip()[:300]}")
    with open(out, "rb") as fh:
        return fh.read()


def compress_video(path: str, out_path: str, fmt: str = "mp4",
                   height: int = 720) -> dict:
    """Re-encode to the chosen output height (default 720p). MP4:
    H.264, CRF 28, AAC 128k. WebM: VP9, CRF 32, Opus 128k (cpu-used 4
    keeps short clips inside the Lambda timeout). 1080p/4K encode much
    slower — 4K is only realistic for short clips."""
    if fmt == "webm":
        cmd = ["ffmpeg", "-y", "-v", "error", "-i", path,
               "-vf", f"scale=-2:{height}", "-c:v", "libvpx-vp9", "-crf", "32",
               "-b:v", "0", "-cpu-used", "4", "-deadline", "good",
               "-row-mt", "1", "-c:a", "libopus", "-b:a", "128k", out_path]
    else:
        cmd = ["ffmpeg", "-y", "-v", "error", "-i", path,
               "-vf", f"scale=-2:{height}", "-c:v", "libx264", "-crf", "28",
               "-preset", "fast", "-c:a", "aac", "-b:a", "128k",
               "-movflags", "+faststart", out_path]
    result = _run(cmd)
    if result.returncode != 0:
        raise ValidationError(
            f"Video compression failed: {result.stderr.strip()[:300]}")
    return {"sizeBytes": os.path.getsize(out_path)}


def process_video(path: str, options: dict | None = None) -> dict:
    """Full video pipeline: probe -> duration check -> thumbnail + compress.

    ``options`` may carry ``format``: ``mp4`` (H.264, default) or
    ``webm`` (VP9), and ``videoResolution``: output height in
    {144, 240, 360, 480, 512, 720, 1080, 2160} (default 720).
    Returns {metadata, thumbnail: bytes,
    compressed_path: str, format: str}.
    Raises ValidationError for unsupported/too-long files.
    """
    opts = options or {}
    fmt = str(opts.get("format", "mp4")).lower()
    if fmt not in ("mp4", "webm"):
        fmt = "mp4"
    height = opts.get("videoResolution", 720)
    if not isinstance(height, int) or height not in (
            144, 240, 360, 480, 512, 720, 1080, 2160):
        height = 720
    meta = probe_video(path)
    validate_video_duration(meta["durationSeconds"])
    thumb = extract_video_thumbnail(path)
    compressed_path = path + f".compressed.{fmt}"
    compressed = compress_video(path, compressed_path, fmt, height)
    meta["compressedSizeBytes"] = compressed["sizeBytes"]
    meta["outputHeight"] = height
    # Record the real output dimensions (they differ from the source
    # when a lower — or higher — resolution was chosen).
    out_meta = probe_video(compressed_path)
    meta["width"] = out_meta["width"]
    meta["height"] = out_meta["height"]
    return {"metadata": meta, "thumbnail": thumb,
            "compressed_path": compressed_path, "format": fmt}
