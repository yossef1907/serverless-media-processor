"""Top-level unit tests (smoke layer).

The full unit suite lives in backend/tests/ (64 tests, pytest).
These tests double-check the shared validation contract from the
repository root so `pytest tests/` alone still exercises it.
"""
import pytest

from shared.validation import (
    ValidationError,
    safe_filename,
    validate_processing_options,
    validate_upload,
)


def test_image_and_video_limits():
    validate_upload("a.jpg", "image/jpeg", 10 * 1024 * 1024)
    validate_upload("a.mp4", "video/mp4", 50 * 1024 * 1024)
    with pytest.raises(ValidationError):
        validate_upload("a.jpg", "image/jpeg", 10 * 1024 * 1024 + 1)
    with pytest.raises(ValidationError):
        validate_upload("a.mp4", "video/mp4", 50 * 1024 * 1024 + 1)


def test_rejects_executables_and_archives():
    for name in ("run.exe", "data.zip", "doc.pdf", "clip.avi"):
        with pytest.raises(ValidationError):
            validate_upload(name, "application/octet-stream", 100)


def test_filename_traversal_blocked():
    assert safe_filename("../../../etc/passwd") == "passwd"
    assert "/" not in safe_filename("a/b/c.jpg")


def test_processing_options_contract():
    opts = validate_processing_options(
        {"sizes": ["thumbnail"], "format": "webp", "quality": 70})
    assert opts == {"sizes": ["thumbnail"], "format": "webp", "quality": 70,
                    "watermark_text": None, "videoResolution": 720}
    with pytest.raises(ValidationError):
        validate_processing_options({"format": "bmp"})
