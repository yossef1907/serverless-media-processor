"""Unit tests: upload / filename / processing-option validation."""
import pytest

from shared.validation import (
    ValidationError,
    media_type,
    safe_filename,
    validate_processing_options,
    validate_upload,
    validate_video_duration,
)


def test_valid_image_upload():
    meta = validate_upload("photo.JPG", "image/jpeg", 1024)
    assert meta["media_type"] == "image"
    assert meta["extension"] == "jpg"
    assert meta["filename"] == "photo.jpg"


def test_valid_video_upload():
    meta = validate_upload("clip.mp4", "video/mp4", 40 * 1024 * 1024)
    assert meta["media_type"] == "video"


@pytest.mark.parametrize("name", ["doc.pdf", "archive.zip", "script.exe",
                                  "photo.bmp", "clip.avi", "noext"])
def test_unsupported_extension_rejected(name):
    with pytest.raises(ValidationError):
        validate_upload(name, "application/octet-stream", 100)


def test_mime_must_match_family():
    with pytest.raises(ValidationError):
        validate_upload("photo.jpg", "application/pdf", 100)
    with pytest.raises(ValidationError):
        validate_upload("clip.mp4", "image/jpeg", 100)


def test_oversize_image_rejected():
    with pytest.raises(ValidationError, match="10 MB"):
        validate_upload("big.jpg", "image/jpeg", 10 * 1024 * 1024 + 1)


def test_oversize_video_rejected():
    with pytest.raises(ValidationError, match="50 MB"):
        validate_upload("big.mp4", "video/mp4", 50 * 1024 * 1024 + 1)


def test_zero_or_negative_size_rejected():
    with pytest.raises(ValidationError):
        validate_upload("photo.jpg", "image/jpeg", 0)


def test_video_duration_limit():
    validate_video_duration(60)
    validate_video_duration(12.5)
    with pytest.raises(ValidationError, match="60s"):
        validate_video_duration(61)


@pytest.mark.parametrize("raw,expected", [
    ("../../etc/passwd", "passwd"),
    ("my photo (1).jpg", "my_photo_1_.jpg"),
    ("a" * 300 + ".jpg", None),  # just check it is capped, not the value
    ("", "file"),
])
def test_safe_filename(raw, expected):
    safe = safe_filename(raw)
    assert "/" not in safe and "\\" not in safe
    assert len(safe) <= 200
    if expected:
        assert safe == expected


def test_media_type_detection():
    assert media_type("a.png") == "image"
    assert media_type("a.WEBP") == "image"
    assert media_type("a.mov") == "video"
    # Conversion Center kinds (new with the conversion engine).
    assert media_type("a.txt") == "document"
    assert media_type("a.pdf") == "pdf"
    assert media_type("a.mp3") == "audio"
    assert media_type("a.pptx") == "presentation"
    assert media_type("a.ppt") == "presentation"
    assert media_type("a.unknown") is None
    assert media_type("a.xlsx") == "spreadsheet"
    assert media_type("a.zip") == "archive"
    assert media_type("a.unknown") is None


def test_processing_options_defaults():
    opts = validate_processing_options(None)
    assert opts["sizes"] == ["thumbnail", "medium", "large"]
    assert opts["format"] == "jpeg"
    assert opts["quality"] == 80
    assert opts["watermark_text"] is None
    assert opts["videoResolution"] == 720


def test_processing_options_video_resolution():
    opts = validate_processing_options({"videoResolution": 1080})
    assert opts["videoResolution"] == 1080
    for bad in (999, 0, "1080", 720.5):
        with pytest.raises(ValidationError):
            validate_processing_options({"videoResolution": bad})


def test_processing_options_valid_custom():
    opts = validate_processing_options(
        {"sizes": ["thumbnail"], "format": "webp", "quality": 70,
         "watermark_text": "© Yossef"})
    assert opts["format"] == "webp" and opts["quality"] == 70


@pytest.mark.parametrize("bad", [
    {"sizes": []},
    {"sizes": ["huge"]},
    {"format": "tiff"},
    {"quality": 0},
    {"quality": 101},
    {"quality": "high"},
    {"watermark_text": "x" * 101},
])
def test_processing_options_rejected(bad):
    with pytest.raises(ValidationError):
        validate_processing_options(bad)
