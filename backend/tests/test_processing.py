"""Unit tests: Pillow image processing and ffmpeg video processing.

Image fixtures are generated in-memory with Pillow (no test media
files committed). Video tests generate a 2 s clip with ffmpeg's
testsrc source — fast and deterministic.
"""
import io
import os
import subprocess
import tempfile

import pytest
from PIL import Image

from functions.processing.processor import (
    extract_video_thumbnail,
    image_info,
    probe_video,
    process_image,
    process_video,
)
from shared.validation import ValidationError

DEFAULT_OPTS = {"sizes": ["thumbnail", "medium", "large"], "format": "jpeg",
                "quality": 80, "watermark_text": None}


def make_jpeg(width=1600, height=1200, quality=90) -> bytes:
    img = Image.new("RGB", (width, height), (30, 120, 200))
    # Add detail so compression actually has something to do.
    for x in range(0, width, 40):
        for y in range(0, height, 40):
            img.paste((x % 255, y % 255, 99), (x, y, x + 20, y + 20))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality)
    return buf.getvalue()


def make_video(path: str, duration: int = 2):
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
         "-i", f"testsrc=duration={duration}:size=1280x720:rate=30",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", path],
        check=True, timeout=120)


def test_resize_keeps_aspect_and_caps_dimensions():
    outputs = process_image(make_jpeg(1600, 1200), DEFAULT_OPTS)
    by_label = {o["label"]: o for o in outputs}
    assert by_label["thumbnail"]["width"] == 300
    assert by_label["thumbnail"]["height"] == 225  # 4:3 kept
    assert by_label["medium"]["width"] == 800
    assert by_label["medium"]["height"] == 600
    assert by_label["large"]["width"] == 1600
    assert by_label["large"]["height"] == 1200


def test_small_image_is_not_upscaled():
    outputs = process_image(make_jpeg(100, 80),
                            {"sizes": ["thumbnail"], "format": "jpeg",
                             "quality": 80, "watermark_text": None})
    assert outputs[0]["width"] == 100 and outputs[0]["height"] == 80


def test_lower_quality_is_smaller():
    data = make_jpeg()
    small = process_image(data, {**DEFAULT_OPTS, "sizes": ["large"],
                                 "quality": 30})
    big = process_image(data, {**DEFAULT_OPTS, "sizes": ["large"],
                               "quality": 95})
    assert len(small[0]["data"]) < len(big[0]["data"])


def test_format_conversion_to_webp_and_png():
    data = make_jpeg()
    webp = process_image(data, {**DEFAULT_OPTS, "sizes": ["thumbnail"],
                                "format": "webp"})
    assert webp[0]["content_type"] == "image/webp"
    with Image.open(io.BytesIO(webp[0]["data"])) as img:
        assert img.format == "WEBP"
    png = process_image(data, {**DEFAULT_OPTS, "sizes": ["thumbnail"],
                               "format": "png"})
    assert png[0]["content_type"] == "image/png"


def test_watermark_changes_pixels_but_keeps_size():
    data = make_jpeg(800, 600)
    plain = process_image(data, {**DEFAULT_OPTS, "sizes": ["medium"]})
    marked = process_image(data, {**DEFAULT_OPTS, "sizes": ["medium"],
                                  "watermark_text": "SMP Demo"})
    assert marked[0]["width"] == plain[0]["width"]
    assert marked[0]["data"] != plain[0]["data"]


def test_corrupt_image_rejected():
    with pytest.raises(ValidationError):
        process_image(b"this is not an image", DEFAULT_OPTS)


def test_unsupported_format_rejected():
    with pytest.raises(ValidationError):
        process_image(make_jpeg(), {**DEFAULT_OPTS, "format": "tiff"})


def test_image_info():
    info = image_info(make_jpeg(640, 480))
    assert info == {"format": "jpeg", "width": 640, "height": 480,
                    "mode": "RGB"}


@pytest.fixture()
def video_path(tmp_path):
    path = str(tmp_path / "clip.mp4")
    make_video(path)
    return path


def test_probe_video_metadata(video_path):
    meta = probe_video(video_path)
    assert meta["width"] == 1280 and meta["height"] == 720
    assert 1.5 < meta["durationSeconds"] < 2.5
    assert meta["codec"] == "h264"


def test_extract_video_thumbnail(video_path):
    thumb = extract_video_thumbnail(video_path)
    with Image.open(io.BytesIO(thumb)) as img:
        assert img.format == "JPEG"
        assert img.width == 800


def test_process_video_end_to_end(video_path):
    result = process_video(video_path)
    assert result["metadata"]["durationSeconds"] <= 60
    assert len(result["thumbnail"]) > 0
    assert os.path.exists(result["compressed_path"])
    assert result["metadata"]["compressedSizeBytes"] > 0
    with Image.open(io.BytesIO(result["thumbnail"])) as img:
        assert img.format == "JPEG"


def test_process_video_webm_format(video_path):
    result = process_video(video_path, {"format": "webm"})
    assert result["format"] == "webm"
    assert result["compressed_path"].endswith(".compressed.webm")
    assert os.path.getsize(result["compressed_path"]) > 0
    assert result["metadata"]["compressedSizeBytes"] > 0


def test_process_video_unknown_format_defaults_to_mp4(video_path):
    result = process_video(video_path, {"format": "jpeg"})
    assert result["format"] == "mp4"
    assert result["compressed_path"].endswith(".compressed.mp4")


def test_process_video_resolution_option(video_path):
    result = process_video(video_path, {"videoResolution": 360})
    assert result["metadata"]["outputHeight"] == 360
    assert result["metadata"]["height"] == 360
    assert result["metadata"]["width"] == 640
    # An unknown resolution falls back to the 720p default.
    result = process_video(video_path, {"videoResolution": 999})
    assert result["metadata"]["outputHeight"] == 720
    assert result["metadata"]["height"] == 720
