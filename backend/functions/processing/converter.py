"""Conversion engine for the Serverless Media Processor.

Routes a job's ``processingOptions.conversion`` ({category, target,
params}) to the engine that can do it — Pillow, ffmpeg, PyMuPDF,
python-docx, python-pptx, reportlab, py7zr, openpyxl or the standard
library.

Every handler returns outputs in the same shape as ``process_image``:
``[{label, extension, data, content_type, width?, height?}]`` so the
SQS handler uploads them with the existing generic loop.

Only conversions the registry marks ``supported`` reach this module
(``validate_conversion_spec`` enforces that at upload time); anything
else raises ValidationError with the honest reason.
"""
import csv
import html as _html
import io
import json
import os
import re
import subprocess
import tarfile
import zipfile
from html.parser import HTMLParser

from PIL import Image, ImageEnhance, ImageFilter

from shared.conversions import find_conversion
from shared.validation import ValidationError
from functions.processing.processor import (
    _run,
    extract_video_thumbnail,
    probe_video,
)

MAX_PDF_PAGES = 20
MAX_FRAMES = 30
MAX_ARCHIVE_MEMBERS = 50

CONTENT_TYPES = {
    "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png",
    "webp": "image/webp", "avif": "image/avif", "bmp": "image/bmp",
    "tiff": "image/tiff", "gif": "image/gif", "ico": "image/x-icon",
    "pdf": "application/pdf", "txt": "text/plain",
    "html": "text/html", "csv": "text/csv", "json": "application/json",
    "xml": "application/xml", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "mp4": "video/mp4", "webm": "video/webm", "mov": "video/quicktime",
    "avi": "video/x-msvideo", "mkv": "video/x-matroska",
    "wmv": "video/x-ms-wmv", "flv": "video/x-flv",
    "mpeg": "video/mpeg", "3gp": "video/3gpp", "m4v": "video/x-m4v",
    "ts": "video/mp2t", "vob": "video/x-ms-vob",
    "mp3": "audio/mpeg", "wav": "audio/wav", "aac": "audio/aac",
    "flac": "audio/flac", "m4a": "audio/mp4", "ogg": "audio/ogg",
    "wma": "audio/x-ms-wma", "aiff": "audio/aiff",
    "opus": "audio/opus", "amr": "audio/amr",
    "zip": "application/zip", "7z": "application/x-7z-compressed",
    "tar": "application/x-tar", "gz": "application/gzip",
}


def _out(label, extension, data, width=None, height=None):
    out = {"label": label, "extension": extension, "data": data,
           "content_type": CONTENT_TYPES.get(extension,
                                             "application/octet-stream")}
    if width is not None:
        out["width"] = width
    if height is not None:
        out["height"] = height
    return out


def _extension(filename: str) -> str:
    return os.path.splitext(filename or "")[1].lstrip(".").lower()


# --------------------------------------------------------------------------
# Images (Pillow)
# --------------------------------------------------------------------------
def _open_image(data: bytes) -> Image.Image:
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception as exc:
        raise ValidationError(f"Could not decode image: {exc}") from exc
    return img


def _save_image(img: Image.Image, fmt: str, quality: int = 85) -> bytes:
    fmt = "jpeg" if fmt in ("jpg", "jpeg") else fmt
    if fmt in ("jpeg", "jpg") and img.mode in ("RGBA", "LA", "P"):
        bg = Image.new("RGB", img.size, "white")
        bg.paste(img, mask=img.split()[-1] if img.mode in ("RGBA", "LA") else None)
        img = bg
    elif fmt in ("bmp", "jpeg") and img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    buf = io.BytesIO()
    kw = {"format": fmt.upper() if fmt != "jpg" else "JPEG"}
    if fmt in ("jpeg", "webp", "avif"):
        kw["quality"] = quality
    if fmt == "png":
        kw["optimize"] = True
    img.save(buf, **kw)
    return buf.getvalue()


def convert_image(data: bytes, target: str, params: dict) -> list[dict]:
    """Image format conversion, enhancement and resizing."""
    img = _open_image(data)
    quality = int(params.get("quality", 85))
    if target == "pdf":
        rgb = img.convert("RGB")
        buf = io.BytesIO()
        rgb.save(buf, format="PDF")
        return [_out("converted", "pdf", buf.getvalue())]
    if target in ("upscale", "downscale"):
        w, h = img.size
        scale = float(params.get("scale", 2.0 if target == "upscale" else 0.5))
        new = (max(1, int(w * scale)), max(1, int(h * scale)))
        img = img.resize(new, Image.Resampling.LANCZOS)
        fmt = params.get("format", "jpeg")
        return [_out("converted", fmt, _save_image(img, fmt, quality),
                     new[0], new[1])]
    if target == "sharpen":
        img = img.filter(ImageFilter.UnsharpMask(radius=2, percent=120))
    elif target == "denoise":
        img = img.filter(ImageFilter.MedianFilter(size=3))
    elif target == "grayscale":
        img = img.convert("L")
    elif target == "color-enhance":
        img = ImageEnhance.Color(img).enhance(float(params.get("saturation", 1.4)))
        img = ImageEnhance.Brightness(img).enhance(float(params.get("brightness", 1.1)))
        img = ImageEnhance.Contrast(img).enhance(float(params.get("contrast", 1.1)))
    fmt = target if target in CONTENT_TYPES and target not in (
        "sharpen", "denoise", "grayscale", "color-enhance", "compress") else params.get("format", "jpeg")
    if target == "compress":
        fmt = params.get("format", "jpeg")
        quality = int(params.get("quality", 60))
    data_out = _save_image(img, fmt, quality)
    return [_out("converted", fmt, data_out, img.size[0], img.size[1])]


# --------------------------------------------------------------------------
# Video & audio (ffmpeg)
# --------------------------------------------------------------------------
_VIDEO_CODECS = {
    "mp4": ["-c:v", "libx264", "-c:a", "aac"],
    "m4v": ["-c:v", "libx264", "-c:a", "aac"],
    "mov": ["-c:v", "libx264", "-c:a", "aac"],
    "mkv": ["-c:v", "libx264", "-c:a", "aac"],
    "webm": ["-c:v", "libvpx-vp9", "-b:v", "0", "-crf", "30", "-c:a", "libopus"],
    "avi": ["-c:v", "libx264", "-c:a", "aac"],
    "wmv": ["-c:v", "wmv2", "-c:a", "wmav2"],
    "flv": ["-c:v", "flv", "-c:a", "mp3"],
    "mpeg": ["-c:v", "mpeg2video", "-c:a", "mp2"],
    "3gp": ["-c:v", "mpeg4", "-c:a", "aac"],
    "ts": ["-c:v", "libx264", "-c:a", "aac"],
    "vob": ["-c:v", "mpeg2video", "-c:a", "ac3"],
}

_AUDIO_CODECS = {
    "mp3": ["-c:a", "libmp3lame"], "wav": ["-c:a", "pcm_s16le"],
    "aac": ["-c:a", "aac"], "flac": ["-c:a", "flac"],
    "m4a": ["-c:a", "aac"], "ogg": ["-c:a", "libvorbis"],
    "wma": ["-c:a", "wmav2"], "aiff": ["-c:a", "pcm_s16le"],
    "opus": ["-c:a", "libopus"], "amr": ["-c:a", "libopencore_amrnb"],
}

_RESOLUTIONS = {"144p": 144, "240p": 240, "360p": 360, "480p": 480,
                "720p": 720, "1080p": 1080, "1440p": 1440,
                "2160p": 2160, "4320p": 4320}


def _ffmpeg(in_path: str, out_path: str, args: list[str]) -> None:
    try:
        _run(["ffmpeg", "-y", "-i", in_path, *args, out_path])
    except FileNotFoundError as exc:
        raise ValidationError(
            "Video/audio conversion needs ffmpeg — attach the FFmpeg "
            f"Lambda layer (deployment guide §6). ({exc})") from exc
    except subprocess.CalledProcessError as exc:
        raise ValidationError(
            f"ffmpeg failed: {(exc.stderr or b'').decode('utf-8', 'replace')[-500:]}"
        ) from exc
    if not os.path.exists(out_path):
        raise ValidationError(
            "ffmpeg produced no output — the input may not have the "
            "stream this conversion needs (for example, a video with no "
            "audio track cannot have its audio extracted)")


def _video_thumbnail(in_path: str) -> bytes:
    try:
        return extract_video_thumbnail(in_path)
    except Exception:
        return b""


def convert_video(data: bytes, filename: str, target: str, params: dict,
                  tmpdir: str) -> list[dict]:
    """Video format, resolution and editing conversions via ffmpeg."""
    ext = _extension(filename) or "mp4"
    in_path = os.path.join(tmpdir, f"input.{ext}")
    with open(in_path, "wb") as fh:
        fh.write(data)
    meta = probe_video(in_path)
    from shared.validation import validate_video_duration
    validate_video_duration(meta.get("duration_seconds") or 0)

    out_ext = params.get("format", "mp4")
    vf: list[str] = []
    extra: list[str] = []
    if target in _RESOLUTIONS:
        out_ext = params.get("format", "mp4")
        vf.append(f"scale=-2:{_RESOLUTIONS[target]}")
    elif target in _VIDEO_CODECS:
        out_ext = target
    elif target == "gif":
        out_ext = "gif"
        vf += ["fps=12", "scale=480:-1:flags=lanczos"]
        extra += ["-t", "10"]
    elif target == "compress":
        out_ext = params.get("format", "mp4")
        extra += ["-crf", str(params.get("crf", 28))]
    elif target == "trim" or target == "cut":
        extra += ["-ss", str(params.get("start", 0)),
                  "-to", str(params.get("end", 10))]
    elif target == "split":
        return _split_video(in_path, tmpdir, params)
    elif target == "crop":
        vf.append(f"crop={params.get('width', 640)}:{params.get('height', 360)}"
                  f":{params.get('x', 0)}:{params.get('y', 0)}")
    elif target == "rotate":
        turns = {"90": "transpose=1", "180": "hflip,vflip",
                 "270": "transpose=2"}
        vf.append(turns.get(str(params.get("degrees", 90)), "transpose=1"))
    elif target == "flip":
        vf.append("hflip" if params.get("direction", "horizontal") == "horizontal"
                  else "vflip")
    elif target == "resize":
        vf.append(f"scale={params.get('width', 1280)}:{params.get('height', 720)}")
    elif target == "change-fps":
        vf.append(f"fps={params.get('fps', 30)}")
    elif target == "change-bitrate":
        extra += ["-b:v", f"{params.get('bitrate_kbps', 2000)}k"]
    elif target == "change-codec":
        codec = {"h264": "libx264", "h265": "libx265",
                 "vp9": "libvpx-vp9", "av1": "libaom-av1"}.get(
                     params.get("codec", "h264"), "libx264")
        extra += ["-c:v", codec]
    elif target == "extract-audio":
        out_ext = params.get("audio_format", "mp3")
        return _extract_audio(in_path, out_ext, tmpdir)
    elif target == "remove-audio":
        extra += ["-an"]
    elif target == "thumbnail":
        return [_out("thumbnail", "jpg", _video_thumbnail(in_path))]
    elif target in ("extract-frames", "to-image-sequence"):
        return _extract_frames(in_path, tmpdir, params)
    elif target == "to-gif":
        out_ext = "gif"
        vf += ["fps=12", "scale=480:-1:flags=lanczos"]
        extra += ["-t", "10"]
    elif target == "gif-to-video":
        out_ext = "mp4"
    elif target == "to-black-white":
        vf.append("format=gray")
    elif target == "sharpen":
        vf.append("unsharp=5:5:1.0:5:5:0.0")
    elif target == "denoise":
        vf.append("hqdn3d=1.5:1.5:6:6")
    elif target == "stabilize":
        return _stabilize_video(in_path, tmpdir, params)
    elif target == "frame-interpolation":
        vf.append("minterpolate=fps=60")
    elif target == "color-enhance":
        vf.append("eq=brightness=0.05:contrast=1.1:saturation=1.2")
    elif target == "hdr-to-sdr":
        vf.append("tonemap=clip")
    elif target == "add-watermark" or target == "add-text":
        return _watermark_video(in_path, tmpdir, params)
    elif target == "extract-subtitles":
        return _extract_subtitles(in_path, tmpdir)
    elif target == "add-subtitles":
        raise ValidationError(
            "add-subtitles needs the .srt file in the same job — "
            "upload the video and its subtitle file together (multi-file "
            "jobs are planned).")

    if vf:
        extra = ["-vf", ",".join(vf)] + extra
    codec_args = _VIDEO_CODECS.get(out_ext, ["-c:v", "libx264", "-c:a", "aac"])
    if out_ext == "gif":
        codec_args = []
    out_path = os.path.join(tmpdir, f"output.{out_ext}")
    _ffmpeg(in_path, out_path, [*extra, *codec_args])
    with open(out_path, "rb") as fh:
        out_data = fh.read()
    outputs = [_out("converted", out_ext, out_data)]
    thumb = _video_thumbnail(out_path) if out_ext != "gif" else b""
    if thumb:
        outputs.append(_out("thumbnail", "jpg", thumb))
    return outputs


def _split_video(in_path: str, tmpdir: str, params: dict) -> list[dict]:
    parts = max(2, min(6, int(params.get("parts", 2))))
    meta = probe_video(in_path)
    total = meta.get("duration_seconds") or 0
    seg = max(1, total / parts)
    outputs = []
    for i in range(parts):
        out_path = os.path.join(tmpdir, f"part-{i + 1}.mp4")
        _ffmpeg(in_path, out_path, ["-ss", str(i * seg), "-t", str(seg),
                                    "-c:v", "libx264", "-c:a", "aac"])
        with open(out_path, "rb") as fh:
            outputs.append(_out(f"part-{i + 1}", "mp4", fh.read()))
    return outputs


def _extract_audio(in_path: str, fmt: str, tmpdir: str) -> list[dict]:
    out_path = os.path.join(tmpdir, f"audio.{fmt}")
    _ffmpeg(in_path, out_path, ["-vn", *_AUDIO_CODECS.get(fmt, ["-c:a", "libmp3lame"])])
    with open(out_path, "rb") as fh:
        return [_out("converted", fmt, fh.read())]


def _extract_frames(in_path: str, tmpdir: str, params: dict) -> list[dict]:
    count = max(1, min(MAX_FRAMES, int(params.get("count", 10))))
    pattern = os.path.join(tmpdir, "frame-%02d.jpg")
    _ffmpeg(in_path, pattern, ["-vf", "fps=1", "-frames:v", str(count),
                               "-q:v", "2"])
    outputs = []
    for i in range(1, count + 1):
        path = os.path.join(tmpdir, f"frame-{i:02d}.jpg")
        if os.path.exists(path):
            with open(path, "rb") as fh:
                outputs.append(_out(f"frame-{i}", "jpg", fh.read()))
    if not outputs:
        raise ValidationError("No frames could be extracted from this video")
    return outputs


def _stabilize_video(in_path: str, tmpdir: str, params: dict) -> list[dict]:
    out_path = os.path.join(tmpdir, "output.mp4")
    transforms = os.path.join(tmpdir, "transforms.trf")
    _run(["ffmpeg", "-y", "-i", in_path, "-vf",
          "vidstabdetect=shakiness=5:accuracy=15:result=" + transforms,
          "-f", "null", "-"])
    _ffmpeg(in_path, out_path, ["-vf",
                                "vidstabtransform=input=" + transforms,
                                "-c:v", "libx264", "-c:a", "aac"])
    with open(out_path, "rb") as fh:
        return [_out("converted", "mp4", fh.read())]


def _watermark_video(in_path: str, tmpdir: str, params: dict) -> list[dict]:
    from PIL import ImageDraw, ImageFont
    text = params.get("text", "Media Processor")
    img = Image.new("RGBA", (len(text) * 22 + 20, 44), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.text((10, 10), text, fill=(255, 255, 255, 200))
    overlay = os.path.join(tmpdir, "watermark.png")
    img.save(overlay)
    out_path = os.path.join(tmpdir, "output.mp4")
    _ffmpeg(in_path, out_path,
            ["-i", overlay, "-filter_complex",
             "overlay=10:10", "-c:v", "libx264", "-c:a", "aac"])
    with open(out_path, "rb") as fh:
        return [_out("converted", "mp4", fh.read())]


def _extract_subtitles(in_path: str, tmpdir: str) -> list[dict]:
    out_path = os.path.join(tmpdir, "subtitles.srt")
    try:
        _ffmpeg(in_path, out_path, ["-map", "0:s:0"])
    except ValidationError as exc:
        raise ValidationError(
            "No embedded subtitle stream found in this video") from exc
    with open(out_path, "rb") as fh:
        return [_out("converted", "txt", fh.read())]


def convert_audio(data: bytes, filename: str, target: str, params: dict,
                  tmpdir: str) -> list[dict]:
    """Audio format and enhancement conversions via ffmpeg."""
    ext = _extension(filename) or "mp3"
    in_path = os.path.join(tmpdir, f"input.{ext}")
    with open(in_path, "wb") as fh:
        fh.write(data)
    af: list[str] = []
    extra: list[str] = []
    out_ext = target
    if target in _AUDIO_CODECS:
        pass
    elif target == "noise-reduction":
        af.append("afftdn=nf=-25")
    elif target == "enhance":
        af += ["loudnorm", "afftdn=nf=-25"]
    elif target == "normalize":
        af.append("loudnorm")
    elif target == "equalize":
        af.append("equalizer=f=1000:width_type=h:width=200:g=5")
    elif target == "volume-boost":
        af.append(f"volume={params.get('db', 6)}dB")
    elif target == "volume-reduce":
        af.append(f"volume={params.get('db', -6)}dB")
    elif target == "bitrate":
        extra += ["-b:a", f"{params.get('bitrate_kbps', 128)}k"]
    elif target == "sample-rate":
        extra += ["-ar", str(params.get("sample_rate", 44100))]
    elif target == "mono-to-stereo":
        extra += ["-ac", "2"]
    elif target == "stereo-to-mono":
        extra += ["-ac", "1"]
    elif target == "trim":
        extra += ["-ss", str(params.get("start", 0)),
                  "-to", str(params.get("end", 10))]
    elif target == "split":
        return _split_audio(in_path, tmpdir, params)
    else:
        raise ValidationError(f"Unsupported audio conversion: {target}")
    if target not in _AUDIO_CODECS:
        out_ext = params.get("format", ext)
    if af:
        extra = ["-af", ",".join(af)] + extra
    codec_args = _AUDIO_CODECS.get(out_ext, ["-c:a", "libmp3lame"])
    out_path = os.path.join(tmpdir, f"output.{out_ext}")
    _ffmpeg(in_path, out_path, [*extra, *codec_args])
    with open(out_path, "rb") as fh:
        return [_out("converted", out_ext, fh.read())]


def _split_audio(in_path: str, tmpdir: str, params: dict) -> list[dict]:
    parts = max(2, min(6, int(params.get("parts", 2))))
    meta = probe_video(in_path)  # ffmpeg -i works for audio too
    total = meta.get("duration_seconds") or 0
    seg = max(1, total / parts)
    ext = _extension(in_path)
    outputs = []
    for i in range(parts):
        out_path = os.path.join(tmpdir, f"part-{i + 1}.{ext}")
        _ffmpeg(in_path, out_path, ["-ss", str(i * seg), "-t", str(seg),
                                    "-c:a", "libmp3lame"])
        with open(out_path, "rb") as fh:
            outputs.append(_out(f"part-{i + 1}", ext, fh.read()))
    return outputs

# --------------------------------------------------------------------------
# PDF (PyMuPDF)
# --------------------------------------------------------------------------
def _open_pdf(data: bytes, password: str | None = None):
    import pymupdf
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise ValidationError(f"Could not open PDF: {exc}") from exc
    if doc.needs_pass:
        if not password or not doc.authenticate(password):
            raise ValidationError(
                "This PDF is password-protected — provide the password")
    return doc


def _pdf_bytes(doc) -> bytes:
    buf = io.BytesIO()
    doc.save(buf, garbage=4, deflate=True)
    return buf.getvalue()


def _page_list(params: dict, count: int) -> list[int]:
    pages = params.get("pages")
    if pages is None:
        return list(range(count))
    if isinstance(pages, str):
        pages = [p.strip() for p in pages.split(",") if p.strip()]
    out = []
    for p in pages:
        try:
            n = int(p) - 1
        except (TypeError, ValueError):
            continue
        if 0 <= n < count:
            out.append(n)
    return out or list(range(count))


def process_pdf(data: bytes, target: str, params: dict) -> list[dict]:
    """PDF conversions and editing tools via PyMuPDF."""
    import pymupdf
    doc = _open_pdf(data, params.get("password"))
    count = len(doc)
    if target == "txt" or target == "extract-text":
        text = "\n".join(page.get_text() for page in doc)
        return [_out("converted", "txt", text.encode("utf-8"))]
    if target == "html":
        html = "\n".join(page.get_text("html") for page in doc)
        return [_out("converted", "html", html.encode("utf-8"))]
    if target in ("jpg", "png", "webp", "tiff", "bmp"):
        outputs = []
        for i, page in enumerate(doc):
            if i >= MAX_PDF_PAGES:
                break
            pix = page.get_pixmap(dpi=150)
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            fmt = "jpeg" if target == "jpg" else target
            outputs.append(_out(f"page-{i + 1}", target,
                                _save_image(img, fmt), pix.width, pix.height))
        return outputs
    if target in ("xlsx", "csv", "extract-tables"):
        rows = []
        for page in doc:
            for table in page.find_tables():
                rows.extend(table.extract() or [])
        if target == "csv" or target == "extract-tables":
            buf = io.StringIO()
            csv.writer(buf).writerows(rows)
            return [_out("converted", "csv", buf.getvalue().encode("utf-8"))]
        import openpyxl
        wb = openpyxl.Workbook()
        ws = wb.active
        for row in rows:
            ws.append(row)
        buf = io.BytesIO()
        wb.save(buf)
        return [_out("converted", "xlsx", buf.getvalue())]
    if target == "pdfa":
        return [_out("converted", "pdf", _pdf_bytes(doc))]
    if target == "grayscale-pdf":
        new = pymupdf.open()
        for page in doc:
            pix = page.get_pixmap(dpi=150, colorspace=pymupdf.csGRAY)
            new_page = new.new_page(width=page.rect.width,
                                    height=page.rect.height)
            new_page.insert_image(page.rect, pixmap=pix)
        return [_out("converted", "pdf", _pdf_bytes(new))]
    if target in ("compressed-pdf", "compress", "small-pdf"):
        return [_out("converted", "pdf", _pdf_bytes(doc))]
    if target == "unlock":
        return [_out("converted", "pdf", _pdf_bytes(doc))]
    if target == "protect":
        password = params.get("password")
        if not password:
            raise ValidationError("protect needs a password in params.password")
        new = pymupdf.open(stream=data, filetype="pdf")
        new.encrypt(pymupdf.PDF_ENCRYPT_AES_256, user_pw=password,
                    owner_pw=password)
        return [_out("converted", "pdf", _pdf_bytes(new))]
    if target == "rotate":
        degrees = int(params.get("degrees", 90))
        for n in _page_list(params, count):
            doc[n].set_rotation((doc[n].rotation + degrees) % 360)
        return [_out("converted", "pdf", _pdf_bytes(doc))]
    if target == "crop":
        rect = pymupdf.Rect(float(params.get("x", 0)), float(params.get("y", 0)),
                            float(params.get("x2", 612)), float(params.get("y2", 792)))
        for n in _page_list(params, count):
            doc[n].set_cropbox(rect)
        return [_out("converted", "pdf", _pdf_bytes(doc))]
    if target == "repair":
        buf = io.BytesIO()
        doc.save(buf, garbage=4, deflate=True, clean=True)
        return [_out("converted", "pdf", buf.getvalue())]
    if target == "flatten":
        new = pymupdf.open()
        for page in doc:
            pix = page.get_pixmap(dpi=150)
            new_page = new.new_page(width=page.rect.width,
                                    height=page.rect.height)
            new_page.insert_image(page.rect, pixmap=pix)
        return [_out("converted", "pdf", _pdf_bytes(new))]
    if target == "delete-pages":
        keep = [n for n in range(count)
                if n not in set(_page_list(params, count))]
        doc.select(keep)
        return [_out("converted", "pdf", _pdf_bytes(doc))]
    if target == "extract-pages":
        doc.select(_page_list(params, count))
        return [_out("converted", "pdf", _pdf_bytes(doc))]
    if target == "reorder-pages":
        doc.select(_page_list(params, count))
        return [_out("converted", "pdf", _pdf_bytes(doc))]
    if target == "duplicate-pages":
        pages = set(_page_list(params, count))
        new = pymupdf.open()
        for i in range(count):
            new.insert_pdf(doc, from_page=i, to_page=i)
            if i in pages:
                new.insert_pdf(doc, from_page=i, to_page=i)
        return [_out("converted", "pdf", _pdf_bytes(new))]
    if target == "split":
        outputs = []
        size = max(1, int(params.get("pages_per_file", 1)))
        for start in range(0, count, size):
            part = pymupdf.open()
            part.insert_pdf(doc, from_page=start,
                            to_page=min(start + size - 1, count - 1))
            outputs.append(_out(f"part-{start // size + 1}", "pdf",
                                _pdf_bytes(part)))
        return outputs
    if target == "watermark":
        text = params.get("text", "CONFIDENTIAL")
        for page in doc:
            rect = page.rect
            page.insert_text(
                (rect.width / 2 - 110, rect.height / 2),
                text, fontsize=36, color=(0.85, 0.85, 0.85))
        return [_out("converted", "pdf", _pdf_bytes(doc))]
    if target == "page-numbers":
        for i, page in enumerate(doc):
            page.insert_text((page.rect.width - 60, page.rect.height - 30),
                             f"Page {i + 1}", fontsize=10, color=(0.5, 0.5, 0.5))
        return [_out("converted", "pdf", _pdf_bytes(doc))]
    if target == "header-footer":
        header = params.get("header", "")
        footer = params.get("footer", "")
        for page in doc:
            if header:
                page.insert_text((40, 30), header, fontsize=10,
                                 color=(0.5, 0.5, 0.5))
            if footer:
                page.insert_text((40, page.rect.height - 30), footer,
                                 fontsize=10, color=(0.5, 0.5, 0.5))
        return [_out("converted", "pdf", _pdf_bytes(doc))]
    if target == "signature":
        text = params.get("text", "Signed")
        for n in _page_list(params, count):
            page = doc[n]
            page.insert_text((40, page.rect.height - 80),
                             f"— {text}", fontsize=14, color=(0.1, 0.1, 0.6))
        return [_out("converted", "pdf", _pdf_bytes(doc))]
    if target == "remove-metadata":
        doc.set_metadata({})
        return [_out("converted", "pdf", _pdf_bytes(doc))]
    if target == "extract-images":
        outputs = []
        seen = 0
        for page in doc:
            for img in page.get_images(full=True):
                xref = img[0]
                base = doc.extract_image(xref)
                if base:
                    outputs.append(_out(f"image-{seen + 1}", base["ext"],
                                        base["image"]))
                    seen += 1
        if not outputs:
            raise ValidationError("No embedded images found in this PDF")
        return outputs
    if target == "booklet":
        order = _booklet_order(count)
        doc.select(order)
        return [_out("converted", "pdf", _pdf_bytes(doc))]
    raise ValidationError(f"Unsupported PDF conversion: {target}")


def _booklet_order(count: int) -> list[int]:
    """Page indices in booklet imposition order (pads to a multiple of 4)."""
    total = ((count + 3) // 4) * 4
    order = []
    left, right = 0, total - 1
    while left < right:
        order += [right, left, left + 1, right - 1]
        left += 2
        right -= 2
    return [n for n in order if n < count]


# --------------------------------------------------------------------------
# Documents & spreadsheets
# --------------------------------------------------------------------------
class _HTMLToText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data):
        text = data.strip()
        if text:
            self.parts.append(text)


def _strip_rtf(data: bytes) -> str:
    text = data.decode("utf-8", "replace")
    text = re.sub(r"\\'[0-9a-fA-F]{2}", "", text)
    text = re.sub(r"\\[a-zA-Z]+\d*\s?", "", text)
    text = re.sub(r"[{}]", "", text)
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())


def _docx_to_text(data: bytes) -> str:
    import docx
    doc = docx.Document(io.BytesIO(data))
    return "\n".join(p.text for p in doc.paragraphs)


def _text_to_docx(text: str) -> bytes:
    import docx
    doc = docx.Document()
    for line in text.splitlines() or [""]:
        doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _text_to_pdf(text: str) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    y = 800
    for line in text.splitlines() or [""]:
        if y < 40:
            c.showPage()
            y = 800
        c.drawString(40, y, line[:110])
        y -= 14
    c.save()
    return buf.getvalue()


def _docx_to_html(data: bytes) -> bytes:
    import docx
    doc = docx.Document(io.BytesIO(data))
    parts = ["<html><body>"]
    for p in doc.paragraphs:
        tag = "p"
        if p.style.name.startswith("Heading 1"):
            tag = "h1"
        elif p.style.name.startswith("Heading 2"):
            tag = "h2"
        parts.append(f"<{tag}>{p.text}</{tag}>")
    parts.append("</body></html>")
    return "\n".join(parts).encode("utf-8")


def _pptx_slide_texts(data: bytes) -> list[list[str]]:
    """Text of every slide: one list of lines per slide.

    Recurses into grouped shapes and tables; notes are skipped
    (they are speaker notes, not slide content). Only .pptx works —
    the legacy .ppt binary and .odp need LibreOffice.
    """
    import pptx
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    def shape_lines(shape) -> list[str]:
        lines = []
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            for sub in shape.shapes:
                lines.extend(shape_lines(sub))
        elif shape.has_table:
            for row in shape.table.rows:
                for cell in row.cells:
                    lines.extend(t for t in
                                 (p.text for p in cell.text_frame.paragraphs)
                                 if t.strip())
        elif shape.has_text_frame:
            lines.extend(p.text for p in shape.text_frame.paragraphs
                         if p.text.strip())
        return lines

    prs = pptx.Presentation(io.BytesIO(data))
    return [[line for shape in slide.shapes
             for line in shape_lines(shape)]
            for slide in prs.slides]


def _pptx_to_text(data: bytes) -> str:
    parts = []
    for i, lines in enumerate(_pptx_slide_texts(data), 1):
        parts.append(f"Slide {i}")
        parts.extend(lines)
        parts.append("")
    return "\n".join(parts).strip() + "\n"


def _pptx_to_html(data: bytes) -> bytes:
    parts = ["<html><body>"]
    for i, lines in enumerate(_pptx_slide_texts(data), 1):
        parts.append(f"<section><h2>Slide {i}</h2>")
        for line in lines:
            tag = "h3" if line == lines[0] and len(lines) > 1 else "p"
            parts.append(f"<{tag}>{_html.escape(line)}</{tag}>")
        parts.append("</section>")
    parts.append("</body></html>")
    return "\n".join(parts).encode("utf-8")


def convert_presentation(data: bytes, filename: str, target: str,
                         params: dict) -> list[dict]:
    """PowerPoint text extraction via python-pptx.

    Only .pptx works: slide rendering (JPG/PNG/PDF/video) and the
    legacy .ppt / .odp formats need LibreOffice, which does not fit in
    Lambda. TXT extracts every slide's text; HTML is the same text in
    a simple per-slide document — layout and design are not preserved.
    """
    if _extension(filename) != "pptx":
        raise ValidationError(
            "Only .pptx presentations can be converted to text/HTML — "
            ".ppt and .odp need the LibreOffice engine")
    if target == "txt":
        return [_out("converted", "txt",
                     _pptx_to_text(data).encode("utf-8"))]
    if target == "html":
        return [_out("converted", "html", _pptx_to_html(data))]
    raise ValidationError(f"Cannot convert a presentation to .{target}")


def _html_to_docx(data: bytes) -> bytes:
    parser = _HTMLToText()
    parser.feed(data.decode("utf-8", "replace"))
    return _text_to_docx("\n".join(parser.parts))


def _html_to_pdf(data: bytes) -> bytes:
    import pymupdf
    story = pymupdf.Story(html=data.decode("utf-8", "replace"))
    doc = pymupdf.open()
    page = doc.new_page()
    story.place(page.rect)
    story.draw(page)
    return _pdf_bytes(doc)


def convert_document(data: bytes, filename: str, target: str,
                     params: dict) -> list[dict]:
    """Text, Word, HTML, CSV, JSON, XML and spreadsheet conversions."""
    ext = _extension(filename)
    if target == "txt":
        if ext == "docx":
            return [_out("converted", "txt", _docx_to_text(data).encode("utf-8"))]
        if ext == "pdf":
            return process_pdf(data, "txt", params)
        if ext == "html":
            parser = _HTMLToText()
            parser.feed(data.decode("utf-8", "replace"))
            return [_out("converted", "txt", "\n".join(parser.parts).encode("utf-8"))]
        if ext == "rtf":
            return [_out("converted", "txt", _strip_rtf(data).encode("utf-8"))]
        if ext == "xlsx":
            return [_out("converted", "txt", _sheet_to_text(data).encode("utf-8"))]
    if target == "docx":
        if ext == "txt":
            return [_out("converted", "docx", _text_to_docx(data.decode("utf-8", "replace")))]
        if ext == "html":
            return [_out("converted", "docx", _html_to_docx(data))]
        if ext == "rtf":
            return [_out("converted", "docx", _text_to_docx(_strip_rtf(data)))]
    if target == "pdf":
        if ext == "txt":
            return [_out("converted", "pdf", _text_to_pdf(data.decode("utf-8", "replace")))]
        if ext == "html":
            return [_out("converted", "pdf", _html_to_pdf(data))]
        if ext == "rtf":
            return [_out("converted", "pdf", _text_to_pdf(_strip_rtf(data)))]
        if ext == "csv":
            return [_out("converted", "pdf", _csv_to_pdf(data))]
    if target == "html":
        if ext == "docx":
            return [_out("converted", "html", _docx_to_html(data))]
        if ext == "pdf":
            return process_pdf(data, "html", params)
        if ext == "xlsx":
            return [_out("converted", "html", _sheet_to_html(data).encode("utf-8"))]
    if target == "xlsx":
        if ext == "csv":
            return [_out("converted", "xlsx", _csv_to_xlsx(data))]
        if ext == "json":
            return [_out("converted", "xlsx", _json_to_xlsx(data))]
        if ext == "xml":
            return [_out("converted", "xlsx", _xml_to_xlsx(data))]
        if ext == "txt":
            return [_out("converted", "xlsx", _csv_to_xlsx(data, delimiter="\t"))]
        if ext == "xls":
            return [_out("converted", "xlsx", _xls_to_xlsx(data))]
        if ext == "pdf":
            return process_pdf(data, "xlsx", params)
    if target == "csv":
        if ext == "xlsx":
            return [_out("converted", "csv", _sheet_to_text(data, delimiter=",").encode("utf-8"))]
        if ext == "pdf":
            return process_pdf(data, "csv", params)
    if target == "json":
        if ext == "xlsx":
            return [_out("converted", "json", _sheet_to_json(data).encode("utf-8"))]
    if target == "xml":
        if ext == "xlsx":
            return [_out("converted", "xml", _sheet_to_xml(data).encode("utf-8"))]
    raise ValidationError(f"Unsupported document conversion: {ext} → {target}")


def _sheet(data: bytes):
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
    return wb.active


def _sheet_to_text(data: bytes, delimiter: str = "\t") -> str:
    ws = _sheet(data)
    lines = []
    for row in ws.iter_rows(values_only=True):
        lines.append(delimiter.join("" if v is None else str(v) for v in row))
    return "\n".join(lines)


def _sheet_to_html(data: bytes) -> str:
    ws = _sheet(data)
    rows = ["<table>"]
    for row in ws.iter_rows(values_only=True):
        cells = "".join(f"<td>{'' if v is None else v}</td>" for v in row)
        rows.append(f"<tr>{cells}</tr>")
    rows.append("</table>")
    return "\n".join(rows)


def _sheet_to_json(data: bytes) -> str:
    ws = _sheet(data)
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return "[]"
    headers = [str(h) for h in rows[0]]
    out = [dict(zip(headers, row)) for row in rows[1:]]
    return json.dumps(out, default=str)


def _sheet_to_xml(data: bytes) -> str:
    ws = _sheet(data)
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return "<rows/>"
    headers = [str(h) for h in rows[0]]
    parts = ["<rows>"]
    for row in rows[1:]:
        parts.append("<row>" + "".join(
            f"<{h}>{'' if v is None else v}</{h}>" for h, v in zip(headers, row)
        ) + "</row>")
    parts.append("</rows>")
    return "\n".join(parts)


def _csv_to_xlsx(data: bytes, delimiter: str = ",") -> bytes:
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    for row in csv.reader(io.StringIO(data.decode("utf-8", "replace")),
                          delimiter=delimiter):
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _csv_to_pdf(data: bytes) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle
    from reportlab.lib import colors
    rows = list(csv.reader(io.StringIO(data.decode("utf-8", "replace"))))
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4)
    table = Table(rows or [[""]])
    table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey)]))
    doc.build([table])
    return buf.getvalue()


def _json_to_xlsx(data: bytes) -> bytes:
    import openpyxl
    records = json.loads(data.decode("utf-8", "replace"))
    if isinstance(records, dict):
        records = [records]
    wb = openpyxl.Workbook()
    ws = wb.active
    if records:
        ws.append(list(records[0].keys()))
        for r in records:
            ws.append([r.get(k) for k in records[0].keys()])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _xml_to_xlsx(data: bytes) -> bytes:
    import xml.etree.ElementTree as ET
    import openpyxl
    root = ET.fromstring(data.decode("utf-8", "replace"))
    wb = openpyxl.Workbook()
    ws = wb.active
    rows = list(root)
    if rows:
        ws.append([c.tag for c in rows[0]])
        for r in rows:
            ws.append([c.text for c in r])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _xls_to_xlsx(data: bytes) -> bytes:
    import xlrd
    import openpyxl
    book = xlrd.open_workbook(file_contents=data)
    sheet = book.sheet_by_index(0)
    wb = openpyxl.Workbook()
    ws = wb.active
    for r in range(sheet.nrows):
        ws.append([sheet.cell_value(r, c) for c in range(sheet.ncols)])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# --------------------------------------------------------------------------
# Archives
# --------------------------------------------------------------------------
def _safe_member(name: str) -> str:
    name = name.replace("\\", "/").lstrip("/")
    parts = [p for p in name.split("/") if p not in ("", ".", "..")]
    return "/".join(parts)


def process_archive(data: bytes, filename: str, target: str,
                    tmpdir: str) -> list[dict]:
    """Archive create / convert / extract via stdlib + py7zr."""
    ext = _extension(filename)
    if target == "extract":
        return _extract_archive(data, ext, tmpdir)
    if ext in ("zip", "tar", "gz", "tar.gz", "7z") and target in (
            "zip", "tar", "gz", "tar.gz", "7z"):
        # convert: extract to tmpdir, then re-archive
        members = _extract_archive(data, ext, tmpdir)
        return [_archive_members(members, target, tmpdir)]
    if ext not in ("zip", "tar", "gz", "tar.gz", "7z"):
        # wrap a single file in an archive
        return [_archive_members(
            [{"label": os.path.basename(filename), "data": data}], target,
            tmpdir)]
    raise ValidationError(f"Unsupported archive conversion: {ext} → {target}")


def _extract_archive(data: bytes, ext: str, tmpdir: str) -> list[dict]:
    path = os.path.join(tmpdir, f"input.{ext}")
    with open(path, "wb") as fh:
        fh.write(data)
    outputs: list[dict] = []
    if ext == "zip":
        with zipfile.ZipFile(path) as zf:
            for info in zf.infolist():
                if info.is_dir() or len(outputs) >= MAX_ARCHIVE_MEMBERS:
                    continue
                name = _safe_member(info.filename)
                if not name:
                    continue
                outputs.append({"label": name,
                                "data": zf.read(info.filename)})
    elif ext in ("tar", "tar.gz", "gz"):
        mode = "r:gz" if ext in ("tar.gz", "gz") else "r:"
        with tarfile.open(path, mode) as tf:
            for member in tf.getmembers():
                if not member.isfile() or len(outputs) >= MAX_ARCHIVE_MEMBERS:
                    continue
                name = _safe_member(member.name)
                if not name:
                    continue
                fh = tf.extractfile(member)
                if fh:
                    outputs.append({"label": name, "data": fh.read()})
    elif ext == "7z":
        import py7zr
        with py7zr.SevenZipFile(path, "r") as zf:
            for name, bio in zf.readall().items():
                if len(outputs) >= MAX_ARCHIVE_MEMBERS:
                    break
                safe = _safe_member(name)
                if safe:
                    outputs.append({"label": safe, "data": bio.read()})
    else:
        raise ValidationError(f"Cannot extract .{ext} archives")
    if not outputs:
        raise ValidationError("Archive is empty or contains no files")
    return outputs


def _archive_members(members: list[dict], target: str, tmpdir: str) -> dict:
    out_path = os.path.join(tmpdir, f"archive.{target}")
    if target == "zip":
        with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for m in members:
                zf.writestr(_safe_member(m["label"]) or "file",
                            m["data"] if isinstance(m["data"], bytes)
                            else b"")
    elif target == "tar":
        with tarfile.open(out_path, "w") as tf:
            for m in members:
                info = tarfile.TarInfo(_safe_member(m["label"]) or "file")
                payload = m["data"] if isinstance(m["data"], bytes) else b""
                info.size = len(payload)
                tf.addfile(info, io.BytesIO(payload))
    elif target in ("gz", "tar.gz"):
        with tarfile.open(out_path, "w:gz") as tf:
            for m in members:
                info = tarfile.TarInfo(_safe_member(m["label"]) or "file")
                payload = m["data"] if isinstance(m["data"], bytes) else b""
                info.size = len(payload)
                tf.addfile(info, io.BytesIO(payload))
    elif target == "7z":
        import py7zr
        with py7zr.SevenZipFile(out_path, "w") as zf:
            for m in members:
                zf.writestr(m["data"] if isinstance(m["data"], bytes) else b"",
                            _safe_member(m["label"]) or "file")
    else:
        raise ValidationError(f"Cannot create .{target} archives")
    with open(out_path, "rb") as fh:
        return _out("converted", target, fh.read())


# --------------------------------------------------------------------------
# Dispatch
# --------------------------------------------------------------------------
def run_conversion(data: bytes, filename: str, conversion: dict,
                   tmpdir: str) -> list[dict]:
    """Run one supported conversion. Returns process_image-style outputs."""
    category = conversion["category"]
    target = conversion["target"]
    params = conversion.get("params") or {}
    source = _extension(filename)
    entry = find_conversion(category, source, target)
    if entry is None:
        # Generic family sources ("image" → grayscale, "video" → 720p,
        # "file" → zip) are registered under the kind, not the extension.
        from shared.validation import media_type
        kind = media_type(filename)
        entry = find_conversion(category, kind, target) if kind else None
        if entry is None:
            entry = find_conversion(category, "file", target)
    if entry is None:
        raise ValidationError(
            f"No such conversion: {source} → {target} in {category}")
    if entry["status"] != "supported":
        raise ValidationError(
            f"{source} → {target} is not available yet: {entry['note']}")

    if category in ("images", "image_to_doc"):
        return convert_image(data, target, params)
    if category in ("video", "video_edit"):
        return convert_video(data, filename, target, params, tmpdir)
    if category == "audio":
        return convert_audio(data, filename, target, params, tmpdir)
    if category == "pdf":
        return process_pdf(data, target, params)
    if category in ("documents", "spreadsheets"):
        return convert_document(data, filename, target, params)
    if category == "presentations":
        return convert_presentation(data, filename, target, params)
    if category == "archives":
        return process_archive(data, filename, target, tmpdir)
    raise ValidationError(f"Unsupported conversion category: {category}")
