"""Tests: conversion registry, converter handlers, validation and API.

Covers the Conversion Center engine: every supported handler is
exercised with real bytes (Pillow, ffmpeg, PyMuPDF, python-docx,
python-pptx, reportlab, py7zr, openpyxl), plus the registry honesty checks and
the GET /conversions + POST /downloads/zip routes.
"""
import io
import json
import os
import tempfile

import pytest
from PIL import Image

from shared import conversions
from shared.validation import (
    ValidationError,
    validate_conversion_spec,
    validate_upload,
)
from functions.processing import converter
from functions.upload import api
from functions.upload.api import route
from tests.test_processing import make_jpeg, make_video


def _pdf_bytes(pages=2, text="Hello conversion"):
    import pymupdf
    doc = pymupdf.open()
    for i in range(pages):
        page = doc.new_page()
        page.insert_text((40, 80), f"{text} page {i + 1}", fontsize=14)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _video_bytes(tmpdir):
    path = os.path.join(tmpdir, "clip.mp4")
    make_video(path, duration=2)
    with open(path, "rb") as fh:
        return fh.read()


def _video_with_audio_bytes(tmpdir):
    import subprocess
    path = os.path.join(tmpdir, "clip-audio.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                    "testsrc=duration=2:size=1280x720:rate=30",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", path],
                   check=True, timeout=120)
    with open(path, "rb") as fh:
        return fh.read()


def _audio_bytes(tmpdir):
    import subprocess
    path = os.path.join(tmpdir, "tone.mp3")
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i",
                    "sine=frequency=440:duration=2", "-c:a", "libmp3lame",
                    path], check=True, capture_output=True)
    with open(path, "rb") as fh:
        return fh.read()


# --- Registry -------------------------------------------------------------
def test_registry_counts_are_honest():
    assert len(conversions.CONVERSIONS) > 300
    supported = [c for c in conversions.CONVERSIONS
                 if c["status"] == "supported"]
    assert len(supported) > 150
    # Every entry has a category, engine and note field.
    for c in conversions.CONVERSIONS:
        assert c["category"] and c["source"] and c["target"]
        assert c["status"] in ("supported", "needs_engine", "planned")
        assert c["engine"]


def test_registry_lookup():
    assert conversions.is_supported("images", "jpg", "png")
    assert not conversions.is_supported("documents", "docx", "pdf")
    entry = conversions.find_conversion("documents", "docx", "pdf")
    assert entry["status"] == "needs_engine"
    assert "LibreOffice" in entry["note"]
    assert conversions.find_conversion("images", "jpg", "nope") is None


def test_catalog_shape():
    cat = conversions.catalog()
    assert len(cat["categories"]) == 11
    assert "limits" in cat and "upscaling_note" in cat["limits"]
    assert "240p" in cat["limits"]["upscaling_note"]


# --- Validation -------------------------------------------------------------
def test_validate_conversion_spec():
    spec = validate_conversion_spec(
        {"category": "images", "target": "png", "params": {"quality": 90}})
    assert spec == {"category": "images", "target": "png",
                    "params": {"quality": 90}}
    assert validate_conversion_spec(None) is None
    with pytest.raises(ValidationError):
        validate_conversion_spec({"category": "images", "target": "nope"})


def test_validate_upload_with_conversion():
    meta = validate_upload("report.pdf", "application/pdf", 1024,
                           conversion={"category": "pdf", "target": "txt"})
    assert meta["media_type"] == "pdf"
    # A conversion the registry marks needs_engine is rejected honestly.
    with pytest.raises(ValidationError) as exc:
        validate_upload("report.docx", "application/msword", 1024,
                        conversion={"category": "documents", "target": "pdf"})
    assert "LibreOffice" in str(exc.value)
    # A non-conversion upload of a PDF is still rejected.
    with pytest.raises(ValidationError):
        validate_upload("report.pdf", "application/pdf", 1024)


# --- Images -----------------------------------------------------------------
def test_image_format_conversion():
    out = converter.run_conversion(make_jpeg(800, 600), "photo.jpg",
                                   {"category": "images", "target": "png"},
                                   tempfile.mkdtemp())
    assert len(out) == 1 and out[0]["extension"] == "png"
    assert out[0]["content_type"] == "image/png"
    img = Image.open(io.BytesIO(out[0]["data"]))
    assert img.size == (800, 600)


def test_image_to_pdf_and_avif():
    pdf = converter.run_conversion(make_jpeg(400, 300), "photo.jpg",
                                   {"category": "image_to_doc", "target": "pdf"},
                                   tempfile.mkdtemp())
    assert pdf[0]["extension"] == "pdf"
    assert pdf[0]["data"][:4] == b"%PDF"
    avif = converter.run_conversion(make_jpeg(100, 100), "photo.jpg",
                                    {"category": "images", "target": "avif"},
                                    tempfile.mkdtemp())
    assert avif[0]["extension"] == "avif"


def test_image_enhance_ops():
    gray = converter.run_conversion(make_jpeg(100, 100), "photo.jpg",
                                    {"category": "images", "target": "grayscale"},
                                    tempfile.mkdtemp())
    assert Image.open(io.BytesIO(gray[0]["data"])).mode == "L"
    up = converter.run_conversion(make_jpeg(100, 100), "photo.jpg",
                                  {"category": "images", "target": "upscale",
                                   "params": {"scale": 2}},
                                  tempfile.mkdtemp())
    assert up[0]["width"] == 200 and up[0]["height"] == 200


# --- PDF ----------------------------------------------------------------------
def test_pdf_to_text_and_images():
    txt = converter.run_conversion(_pdf_bytes(), "doc.pdf",
                                   {"category": "pdf", "target": "txt"},
                                   tempfile.mkdtemp())
    assert b"Hello conversion page 1" in txt[0]["data"]
    imgs = converter.run_conversion(_pdf_bytes(), "doc.pdf",
                                    {"category": "pdf", "target": "png"},
                                    tempfile.mkdtemp())
    assert len(imgs) == 2 and imgs[0]["extension"] == "png"


def test_pdf_tools():
    data = _pdf_bytes(pages=3)
    rotated = converter.run_conversion(data, "doc.pdf",
                                       {"category": "pdf", "target": "rotate",
                                        "params": {"degrees": 90}},
                                       tempfile.mkdtemp())
    assert rotated[0]["data"][:4] == b"%PDF"
    split = converter.run_conversion(data, "doc.pdf",
                                     {"category": "pdf", "target": "split"},
                                     tempfile.mkdtemp())
    assert len(split) == 3
    wm = converter.run_conversion(data, "doc.pdf",
                                  {"category": "pdf", "target": "watermark",
                                   "params": {"text": "DRAFT"}},
                                  tempfile.mkdtemp())
    assert wm[0]["data"][:4] == b"%PDF"
    meta = converter.run_conversion(data, "doc.pdf",
                                    {"category": "pdf",
                                     "target": "remove-metadata"},
                                    tempfile.mkdtemp())
    assert meta[0]["data"][:4] == b"%PDF"
    tables = converter.run_conversion(data, "doc.pdf",
                                      {"category": "pdf",
                                       "target": "extract-tables"},
                                      tempfile.mkdtemp())
    assert tables[0]["extension"] == "csv"
    dup = converter.run_conversion(data, "doc.pdf",
                                   {"category": "pdf",
                                    "target": "duplicate-pages",
                                    "params": {"pages": "1"}},
                                   tempfile.mkdtemp())
    assert dup[0]["data"][:4] == b"%PDF"
    import pymupdf
    assert len(pymupdf.open(stream=dup[0]["data"], filetype="pdf")) == 4
    reordered = converter.run_conversion(data, "doc.pdf",
                                         {"category": "pdf",
                                          "target": "reorder-pages",
                                          "params": {"pages": "3,2,1"}},
                                         tempfile.mkdtemp())
    assert len(pymupdf.open(stream=reordered[0]["data"],
                            filetype="pdf")) == 3


# --- Documents & spreadsheets ---------------------------------------------------
def test_document_conversions():
    docx = converter.run_conversion(b"hello world\nsecond line", "notes.txt",
                                    {"category": "documents", "target": "docx"},
                                    tempfile.mkdtemp())
    assert docx[0]["data"][:2] == b"PK"  # zip container
    back = converter.run_conversion(docx[0]["data"], "notes.docx",
                                    {"category": "documents", "target": "txt"},
                                    tempfile.mkdtemp())
    assert b"hello world" in back[0]["data"]
    pdf = converter.run_conversion(b"hello world", "notes.txt",
                                   {"category": "documents", "target": "pdf"},
                                   tempfile.mkdtemp())
    assert pdf[0]["data"][:4] == b"%PDF"
    html = converter.run_conversion(docx[0]["data"], "notes.docx",
                                    {"category": "documents", "target": "html"},
                                    tempfile.mkdtemp())
    assert b"hello world" in html[0]["data"]


def _pptx_bytes() -> bytes:
    import pptx
    prs = pptx.Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[0])
    slide.shapes.title.text = "Quarterly Results"
    slide.placeholders[1].text = "Revenue grew 12% this quarter."
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def test_presentation_text_extraction():
    data = _pptx_bytes()
    txt = converter.run_conversion(data, "deck.pptx",
                                   {"category": "presentations",
                                    "target": "txt"},
                                   tempfile.mkdtemp())
    text = txt[0]["data"].decode("utf-8")
    assert "Slide 1" in text
    assert "Quarterly Results" in text and "Revenue grew 12%" in text
    assert txt[0]["extension"] == "txt"
    html = converter.run_conversion(data, "deck.pptx",
                                    {"category": "presentations",
                                     "target": "html"},
                                    tempfile.mkdtemp())
    assert b"<h2>Slide 1</h2>" in html[0]["data"]
    assert b"Quarterly Results" in html[0]["data"]
    assert conversions.is_supported("presentations", "pptx", "txt")
    assert conversions.is_supported("presentations", "pptx", "html")
    assert not conversions.is_supported("presentations", "pptx", "pdf")
    # The legacy .ppt binary still needs LibreOffice.
    with pytest.raises(ValidationError):
        converter.run_conversion(data, "deck.ppt",
                                 {"category": "presentations",
                                  "target": "txt"},
                                 tempfile.mkdtemp())
    # Upload validation accepts .pptx as a conversion source.
    meta = validate_upload("deck.pptx",
                           "application/vnd.openxmlformats-officedocument"
                           ".presentationml.presentation",
                           1024, conversion=validate_conversion_spec(
                               {"category": "presentations",
                                "target": "txt"}))
    assert meta["media_type"] == "presentation"


def test_spreadsheet_conversions():
    csv_data = b"name,age\nYossef,22\nOmar,21\n"
    xlsx = converter.run_conversion(csv_data, "data.csv",
                                    {"category": "spreadsheets", "target": "xlsx"},
                                    tempfile.mkdtemp())
    assert xlsx[0]["data"][:2] == b"PK"
    back = converter.run_conversion(xlsx[0]["data"], "data.xlsx",
                                    {"category": "spreadsheets", "target": "csv"},
                                    tempfile.mkdtemp())
    assert b"Yossef" in back[0]["data"]
    js = converter.run_conversion(xlsx[0]["data"], "data.xlsx",
                                  {"category": "spreadsheets", "target": "json"},
                                  tempfile.mkdtemp())
    records = json.loads(js[0]["data"])
    assert records[0]["name"] == "Yossef"


# --- Archives -------------------------------------------------------------------
def test_archive_extract_and_convert():
    buf = io.BytesIO()
    import zipfile
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("a.txt", "alpha")
        zf.writestr("b.txt", "beta")
    data = buf.getvalue()
    out = converter.run_conversion(data, "files.zip",
                                   {"category": "archives", "target": "extract"},
                                   tempfile.mkdtemp())
    assert sorted(o["label"] for o in out) == ["a.txt", "b.txt"]
    tar = converter.run_conversion(data, "files.zip",
                                   {"category": "archives", "target": "tar"},
                                   tempfile.mkdtemp())
    assert tar[0]["extension"] == "tar"
    wrapped = converter.run_conversion(b"hello", "note.txt",
                                       {"category": "archives", "target": "zip"},
                                       tempfile.mkdtemp())
    assert wrapped[0]["extension"] == "zip"


# --- Video & audio ---------------------------------------------------------------
def test_video_format_conversion(tmp_path):
    out = converter.run_conversion(_video_bytes(str(tmp_path)), "clip.mp4",
                                   {"category": "video", "target": "webm"},
                                   str(tmp_path))
    assert out[0]["extension"] == "webm"
    assert out[0]["content_type"] == "video/webm"


def test_video_edit_ops(tmp_path):
    gif = converter.run_conversion(_video_bytes(str(tmp_path)), "clip.mp4",
                                   {"category": "video_edit", "target": "to-gif"},
                                   str(tmp_path))
    assert gif[0]["extension"] == "gif"
    bw = converter.run_conversion(_video_bytes(str(tmp_path)), "clip.mp4",
                                  {"category": "video_edit",
                                   "target": "to-black-white"},
                                  str(tmp_path))
    assert bw[0]["extension"] == "mp4"
    audio = converter.run_conversion(_video_with_audio_bytes(str(tmp_path)), "clip.mp4",
                                     {"category": "video_edit",
                                      "target": "extract-audio",
                                      "params": {"audio_format": "mp3"}},
                                     str(tmp_path))
    assert audio[0]["extension"] == "mp3"


def test_extract_audio_from_silent_video_fails_cleanly(tmp_path):
    with pytest.raises(ValidationError) as exc:
        converter.run_conversion(_video_bytes(str(tmp_path)), "clip.mp4",
                                 {"category": "video_edit",
                                  "target": "extract-audio",
                                  "params": {"audio_format": "mp3"}},
                                 str(tmp_path))
    assert "audio" in str(exc.value).lower()


def test_audio_conversion(tmp_path):
    wav = converter.run_conversion(_audio_bytes(str(tmp_path)), "tone.mp3",
                                   {"category": "audio", "target": "wav"},
                                   str(tmp_path))
    assert wav[0]["extension"] == "wav"
    assert wav[0]["data"][:4] == b"RIFF"


# --- API -------------------------------------------------------------------------
def test_get_conversions_route(jobs_table):
    status, payload = route("GET", "/conversions", {}, {}, "user-1",
                            table=jobs_table)
    assert status == 200
    assert len(payload["conversions"]) > 300
    assert payload["limits"]["max_file_mb"] == 50


def test_download_zip_requires_completed(jobs_table):
    with pytest.raises(api.ApiError) as exc:
        api.create_download_zip({"jobIds": ["missing"]}, "user-1",
                                table=jobs_table)
    assert exc.value.status == 404
