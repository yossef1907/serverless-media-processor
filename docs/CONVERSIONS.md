# Conversion Catalog

Every conversion the product offers, with an honest status. 
This table is generated from `backend/shared/conversions.py` 
(the same registry `GET /conversions` serves), so the UI, the 
backend and this document cannot drift apart.

## Statuses

- **supported** — runs today in the Lambda stack (Pillow, ffmpeg, PyMuPDF, python-docx, reportlab, py7zr, openpyxl, stdlib).

- **needs_engine** — architecturally supported, but the engine is not installed (LibreOffice, Tesseract, rembg, Polly, Transcribe, GPU AI models, unrar, pillow-heif, CairoSVG, rawpy, psd-tools).

- **planned** — the engine exists, but the feature needs multi-file jobs (merge, replace-audio, files-to-archive).

## Limits (Lambda)

- Max file: 50 MB · max video: 60 s · max image: 10 MB

- PDF to images: max 20 pages · frames extracted: max 30 · Lambda timeout: 300 s

- Upscaling from a low resolution (e.g. 240p to 720p) does not restore detail that was never in the original file. Real improvement needs AI upscaling, and the result is an estimate, not a guaranteed restoration of the original detail. رفع الدقة لا يعيد التفاصيل الأصلية المفقودة تلقائيًا؛ التحسين الحقيقي يحتاج AI Upscaling، وقد تكون النتيجة تقديرية.

## Totals: 317 conversions — 205 supported, 105 need an engine, 7 planned

## Documents

| Source | Target | Status | Engine | Note |
|---|---|---|---|---|
| doc | docx | needs_engine | libreoffice | Legacy Word needs the LibreOffice engine. |
| docx | doc | needs_engine | libreoffice | Legacy Word needs the LibreOffice engine. |
| docx | pdf | needs_engine | libreoffice | Rendered PDF needs the LibreOffice engine. |
| pdf | docx | needs_engine | libreoffice | Rebuilding a Word file from PDF needs the LibreOffice engine. |
| pdf | doc | needs_engine | libreoffice | Rebuilding a Word file from PDF needs the LibreOffice engine. |
| docx | txt | supported | python-docx | Text extracted, formatting is lost. |
| doc | txt | needs_engine | libreoffice | Legacy Word needs the LibreOffice engine. |
| txt | docx | supported | python-docx | Plain text wrapped in a Word document. |
| txt | pdf | supported | reportlab | Plain text laid out as a PDF. |
| pdf | txt | supported | pymupdf | Text layer extracted page by page. |
| docx | html | supported | python-docx | Simple HTML; complex styles are simplified. |
| html | docx | supported | python-docx | Basic tags (headings, paragraphs, lists). |
| html | pdf | supported | pymupdf | Basic HTML via the PyMuPDF story renderer. |
| pdf | html | supported | pymupdf | Text with positions; not a pixel-perfect page. |
| docx | rtf | needs_engine | libreoffice | RTF output needs the LibreOffice engine. |
| rtf | docx | supported | python-docx | RTF stripped to text, then wrapped in DOCX. |
| rtf | pdf | supported | reportlab | RTF stripped to text, then laid out as PDF. |
| pdf | rtf | needs_engine | libreoffice | RTF output needs the LibreOffice engine. |
| odt | docx | needs_engine | libreoffice | OpenDocument needs the LibreOffice engine. |
| docx | odt | needs_engine | libreoffice | OpenDocument needs the LibreOffice engine. |
| odt | pdf | needs_engine | libreoffice | Rendered PDF needs the LibreOffice engine. |
| pdf | odt | needs_engine | libreoffice | OpenDocument needs the LibreOffice engine. |
| pdf | epub | needs_engine | libreoffice | E-book output needs the LibreOffice engine. |
| epub | pdf | needs_engine | libreoffice | E-book input needs the LibreOffice engine. |
| epub | docx | needs_engine | libreoffice | E-book input needs the LibreOffice engine. |
| docx | epub | needs_engine | libreoffice | E-book output needs the LibreOffice engine. |

## Images

| Source | Target | Status | Engine | Note |
|---|---|---|---|---|
| jpg | png | supported | pillow | — |
| png | jpg | supported | pillow | Transparency is flattened onto white. |
| jpg | webp | supported | pillow | — |
| webp | jpg | supported | pillow | — |
| png | webp | supported | pillow | — |
| webp | png | supported | pillow | — |
| jpg | avif | supported | pillow | AVIF needs Pillow with libavif (present in the Lambda build). |
| avif | jpg | supported | pillow | — |
| png | avif | supported | pillow | — |
| avif | png | supported | pillow | — |
| jpg | bmp | supported | pillow | BMP is uncompressed — the result is much larger. |
| bmp | jpg | supported | pillow | — |
| png | bmp | supported | pillow | — |
| bmp | png | supported | pillow | — |
| jpg | tiff | supported | pillow | — |
| tiff | jpg | supported | pillow | Multi-page TIFF converts the first page. |
| png | tiff | supported | pillow | — |
| tiff | png | supported | pillow | Multi-page TIFF converts the first page. |
| heic | jpg | needs_engine | pillow-heif | HEIC needs the pillow-heif layer. |
| heic | png | needs_engine | pillow-heif | HEIC needs the pillow-heif layer. |
| heic | webp | needs_engine | pillow-heif | HEIC needs the pillow-heif layer. |
| webp | heic | needs_engine | pillow-heif | HEIC needs the pillow-heif layer. |
| svg | png | needs_engine | cairosvg | Vector rendering needs the CairoSVG engine. |
| svg | jpg | needs_engine | cairosvg | Vector rendering needs the CairoSVG engine. |
| svg | webp | needs_engine | cairosvg | Vector rendering needs the CairoSVG engine. |
| png | svg | needs_engine | potrace | Raster-to-vector tracing needs the potrace engine. |
| ico | png | supported | pillow | Largest icon size is used. |
| png | ico | supported | pillow | — |
| gif | png | supported | pillow | First frame only; animation is lost. |
| gif | jpg | supported | pillow | First frame only; animation is lost. |
| raw | jpg | needs_engine | rawpy | Camera RAW needs the rawpy engine. |
| raw | png | needs_engine | rawpy | Camera RAW needs the rawpy engine. |
| psd | jpg | needs_engine | psd-tools | Photoshop files need the psd-tools engine. |
| psd | png | needs_engine | psd-tools | Photoshop files need the psd-tools engine. |
| psd | pdf | needs_engine | psd-tools | Photoshop files need the psd-tools engine. |
| image | upscale | supported | pillow | Lanczos resampling. Upscaling cannot restore detail that was never in the file. |
| image | downscale | supported | pillow | Lanczos resampling to a smaller size. |
| image | super-resolution | needs_engine | gpu-ai | True super-resolution needs a GPU AI model (e.g. Real-ESRGAN). |
| image | ai-enhance | needs_engine | gpu-ai | AI enhancement needs a GPU AI model. |
| image | restore | needs_engine | gpu-ai | Restoration needs a GPU AI model. |
| image | sharpen | supported | pillow | Unsharp-mask sharpening. |
| image | denoise | supported | pillow | Median-filter denoise (basic). |
| image | deblur | needs_engine | gpu-ai | Deblurring needs a GPU AI model. |
| image | color-enhance | supported | pillow | Saturation, brightness and contrast controls. |
| image | compress | supported | pillow | Quality / optimisation controls. |
| image | remove-background | needs_engine | rembg | Background removal needs the rembg model. |
| image | colorize | needs_engine | gpu-ai | Colourising black-and-white needs a GPU AI model. |
| image | grayscale | supported | pillow | — |

## Image to Document

| Source | Target | Status | Engine | Note |
|---|---|---|---|---|
| jpg | pdf | supported | pillow | One image per page. |
| png | pdf | supported | pillow | One image per page. |
| webp | pdf | supported | pillow | One image per page. |
| bmp | pdf | supported | pillow | One image per page. |
| tiff | pdf | supported | pillow | One image per page. |
| heic | pdf | needs_engine | pillow-heif | HEIC needs the pillow-heif layer. |
| svg | pdf | needs_engine | cairosvg | Vector rendering needs the CairoSVG engine. |
| gif | pdf | supported | pillow | First frame only. |
| pdf | jpg | supported | pymupdf | One image per page (max 20 pages). |
| pdf | png | supported | pymupdf | One image per page (max 20 pages). |
| pdf | webp | supported | pymupdf | One image per page (max 20 pages). |
| pdf | tiff | supported | pymupdf | One image per page (max 20 pages). |
| pdf | bmp | supported | pymupdf | One image per page (max 20 pages). |
| image | docx | needs_engine | tesseract | Image-to-Word needs OCR (Tesseract engine). |
| image | xlsx | needs_engine | tesseract | Image-to-Excel needs OCR (Tesseract engine). |
| image | txt | needs_engine | tesseract | Image-to-text needs OCR (Tesseract engine). |
| image | csv | needs_engine | tesseract | Image-to-CSV needs OCR (Tesseract engine). |
| image | html | needs_engine | tesseract | Image-to-HTML needs OCR (Tesseract engine). |
| image | searchable-pdf | needs_engine | tesseract | Searchable PDF needs OCR (Tesseract engine). |

## PDF

| Source | Target | Status | Engine | Note |
|---|---|---|---|---|
| pdf | docx | needs_engine | libreoffice | Rebuilding a Word file from PDF needs the LibreOffice engine. |
| pdf | xlsx | supported | pymupdf | Tables detected on each page; layout is approximate. |
| pdf | pptx | needs_engine | libreoffice | Rebuilding slides from PDF needs the LibreOffice engine. |
| pdf | jpg | supported | pymupdf | One image per page (max 20 pages). |
| pdf | png | supported | pymupdf | One image per page (max 20 pages). |
| pdf | tiff | supported | pymupdf | One image per page (max 20 pages). |
| pdf | txt | supported | pymupdf | Text layer extracted page by page. |
| pdf | html | supported | pymupdf | Text with positions; not a pixel-perfect page. |
| pdf | epub | needs_engine | libreoffice | E-book output needs the LibreOffice engine. |
| pdf | pdfa | supported | pymupdf | Saved with PDF/A-friendly options; full validation is not run. |
| pdf | searchable-pdf | needs_engine | tesseract | Searchable PDF needs OCR (Tesseract engine). |
| pdf | grayscale-pdf | supported | pymupdf | Pages re-rendered in greyscale. |
| pdf | compressed-pdf | supported | pymupdf | Garbage collection + object deflate. |
| pdf | small-pdf | supported | pymupdf | Garbage collection + deflate + image downsampling. |
| pdf | editable-pdf | needs_engine | tesseract | Scanned pages need OCR before they are editable. |
| pdf | merge | planned | pymupdf | Needs a multi-file job (upload several PDFs at once). |
| pdf | split | supported | pymupdf | One output file per page range. |
| pdf | compress | supported | pymupdf | Garbage collection + object deflate. |
| pdf | unlock | supported | pymupdf | Needs the owner/user password in the request. |
| pdf | protect | supported | pymupdf | AES-256 password protection. |
| pdf | rotate | supported | pymupdf | 90/180/270 degrees, all pages or a range. |
| pdf | crop | supported | pymupdf | Crop box in points. |
| pdf | repair | supported | pymupdf | Clean + rebuild of the file structure. |
| pdf | flatten | supported | pymupdf | Annotations and form fields baked into the page. |
| pdf | delete-pages | supported | pymupdf | Remove pages by number. |
| pdf | extract-pages | supported | pymupdf | Keep only the listed pages. |
| pdf | reorder-pages | supported | pymupdf | Pages in the order you list. |
| pdf | duplicate-pages | supported | pymupdf | Copy listed pages after themselves. |
| pdf | watermark | supported | pymupdf | Diagonal text watermark on every page. |
| pdf | remove-watermark | needs_engine | gpu-ai | Removing a baked-in watermark needs image inpainting. |
| pdf | page-numbers | supported | pymupdf | Page numbers stamped in the footer. |
| pdf | header-footer | supported | pymupdf | Header and footer text on every page. |
| pdf | signature | supported | pymupdf | Visual signature stamp (not a certified digital signature). |
| pdf | remove-metadata | supported | pymupdf | All document metadata cleared. |
| pdf | extract-images | supported | pymupdf | Embedded images saved as separate files. |
| pdf | extract-tables | supported | pymupdf | Detected tables exported as CSV. |
| pdf | extract-text | supported | pymupdf | Full text layer as a .txt file. |
| pdf | booklet | supported | pymupdf | Pages reordered into booklet imposition. |

## Spreadsheets

| Source | Target | Status | Engine | Note |
|---|---|---|---|---|
| xls | xlsx | supported | openpyxl | Legacy .xls read with xlrd, written with openpyxl. |
| xlsx | xls | needs_engine | libreoffice | Legacy .xls output needs the LibreOffice engine. |
| xlsx | pdf | needs_engine | libreoffice | Rendered PDF needs the LibreOffice engine. |
| pdf | xlsx | supported | pymupdf | Tables detected on each page; layout is approximate. |
| xlsx | csv | supported | openpyxl | First sheet, or the sheet you name. |
| csv | xlsx | supported | openpyxl | — |
| csv | pdf | supported | reportlab | CSV laid out as a simple table PDF. |
| pdf | csv | supported | pymupdf | Detected tables exported as CSV. |
| xlsx | html | supported | openpyxl | Simple HTML table. |
| html | xlsx | supported | openpyxl | First HTML table on the page. |
| xlsx | txt | supported | openpyxl | Tab-separated values. |
| txt | xlsx | supported | openpyxl | Tab- or comma-separated values. |
| ods | xlsx | needs_engine | libreoffice | OpenDocument sheets need the LibreOffice engine. |
| xlsx | ods | needs_engine | libreoffice | OpenDocument sheets need the LibreOffice engine. |
| xlsx | json | supported | openpyxl | Rows as JSON objects. |
| json | xlsx | supported | openpyxl | JSON array of objects. |
| xml | xlsx | supported | openpyxl | Flat XML records. |
| xlsx | xml | supported | openpyxl | Rows as XML records. |

## Presentations

| Source | Target | Status | Engine | Note |
|---|---|---|---|---|
| ppt | pptx | needs_engine | libreoffice | PowerPoint needs the LibreOffice engine. |
| pptx | ppt | needs_engine | libreoffice | PowerPoint needs the LibreOffice engine. |
| pptx | pdf | needs_engine | libreoffice | PowerPoint needs the LibreOffice engine. |
| pdf | pptx | needs_engine | libreoffice | PowerPoint needs the LibreOffice engine. |
| pptx | jpg | needs_engine | libreoffice | Slide rendering needs the LibreOffice engine. |
| pptx | png | needs_engine | libreoffice | Slide rendering needs the LibreOffice engine. |
| pptx | html | supported | python-pptx | Basic text HTML — slide layout and design are not preserved. |
| html | pptx | needs_engine | libreoffice | PowerPoint needs the LibreOffice engine. |
| pptx | mp4 | needs_engine | libreoffice | Slide-to-video needs the LibreOffice engine. |
| pptx | gif | needs_engine | libreoffice | PowerPoint needs the LibreOffice engine. |
| pptx | odp | needs_engine | libreoffice | PowerPoint needs the LibreOffice engine. |
| odp | pptx | needs_engine | libreoffice | PowerPoint needs the LibreOffice engine. |
| pptx | txt | supported | python-pptx | Extracts the text of every slide (no slide rendering). |

## Video

| Source | Target | Status | Engine | Note |
|---|---|---|---|---|
| mp4 | mov | supported | ffmpeg | — |
| mov | mp4 | supported | ffmpeg | — |
| mp4 | avi | supported | ffmpeg | — |
| avi | mp4 | supported | ffmpeg | — |
| mp4 | mkv | supported | ffmpeg | — |
| mkv | mp4 | supported | ffmpeg | — |
| mp4 | webm | supported | ffmpeg | VP9 + Opus; needs the FFmpeg layer build to include libvpx. |
| webm | mp4 | supported | ffmpeg | — |
| mp4 | wmv | supported | ffmpeg | — |
| wmv | mp4 | supported | ffmpeg | — |
| mp4 | flv | supported | ffmpeg | — |
| flv | mp4 | supported | ffmpeg | — |
| mp4 | gif | supported | ffmpeg | Animated GIF, capped at 10 s. |
| gif | mp4 | supported | ffmpeg | — |
| mp4 | mpeg | supported | ffmpeg | — |
| mpeg | mp4 | supported | ffmpeg | — |
| mp4 | 3gp | supported | ffmpeg | — |
| 3gp | mp4 | supported | ffmpeg | — |
| m4v | mp4 | supported | ffmpeg | — |
| mp4 | m4v | supported | ffmpeg | — |
| ts | mp4 | supported | ffmpeg | — |
| mp4 | ts | supported | ffmpeg | — |
| vob | mp4 | supported | ffmpeg | — |
| video | 144p | supported | ffmpeg | Downscale only; upscaling cannot restore lost detail. |
| video | 240p | supported | ffmpeg | Upscaling cannot restore detail that was never in the file. |
| video | 360p | supported | ffmpeg | Upscaling cannot restore detail that was never in the file. |
| video | 480p | supported | ffmpeg | Upscaling cannot restore detail that was never in the file. |
| video | 720p | supported | ffmpeg | Upscaling cannot restore detail that was never in the file. |
| video | 1080p | supported | ffmpeg | Upscaling cannot restore detail that was never in the file. |
| video | 1440p | supported | ffmpeg | Upscaling cannot restore detail that was never in the file. |
| video | 2160p | supported | ffmpeg | 4K output; long videos may exceed the 5-minute Lambda limit. |
| video | 4320p | supported | ffmpeg | 8K output; only short clips fit the 5-minute Lambda limit. |
| video | ai-upscale | needs_engine | gpu-ai | True AI upscaling needs a GPU AI model. |
| video | ai-enhance | needs_engine | gpu-ai | AI enhancement needs a GPU AI model. |
| video | sharpen | supported | ffmpeg | Unsharp filter. |
| video | denoise | supported | ffmpeg | hqdn3d filter. |
| video | deblur | needs_engine | gpu-ai | Deblurring needs a GPU AI model. |
| video | stabilize | supported | ffmpeg | vidstab filters (needs the FFmpeg build to include libvidstab). |
| video | frame-interpolation | supported | ffmpeg | minterpolate filter; doubles the frame rate. |
| video | color-enhance | supported | ffmpeg | eq filter (brightness, contrast, saturation). |
| video | hdr-to-sdr | supported | ffmpeg | tonemap filter (basic). |
| video | sdr-to-hdr | needs_engine | gpu-ai | Inventing HDR detail needs a GPU AI model. |

## Video Editing

| Source | Target | Status | Engine | Note |
|---|---|---|---|---|
| video | compress | supported | ffmpeg | CRF-based compression, max 720p by default. |
| video | trim | supported | ffmpeg | Start/end in seconds. |
| video | cut | supported | ffmpeg | Same as trim: keep one segment. |
| video | merge | planned | ffmpeg | Needs a multi-file job (upload several videos at once). |
| video | split | supported | ffmpeg | Split into equal segments. |
| video | crop | supported | ffmpeg | Crop rectangle in pixels. |
| video | rotate | supported | ffmpeg | 90/180/270 degrees. |
| video | flip | supported | ffmpeg | Horizontal or vertical flip. |
| video | resize | supported | ffmpeg | Width x height, aspect preserved by default. |
| video | change-fps | supported | ffmpeg | Target frames per second. |
| video | change-bitrate | supported | ffmpeg | Target video bitrate. |
| video | change-codec | supported | ffmpeg | H.264, H.265, VP9 or AV1 (if the FFmpeg build includes it). |
| video | extract-audio | supported | ffmpeg | Audio track as MP3/AAC/WAV. |
| video | remove-audio | supported | ffmpeg | Video stream only, no audio. |
| video | replace-audio | planned | ffmpeg | Needs a second file (the new audio track). |
| video | add-audio | planned | ffmpeg | Needs a second file (the audio to add). |
| video | add-subtitles | supported | ffmpeg | Burns in an .srt file (needs the subtitle file in the same job). |
| video | extract-subtitles | supported | ffmpeg | Extracts embedded subtitle streams. |
| video | add-watermark | supported | ffmpeg | Text watermark overlaid on the video. |
| video | remove-watermark | needs_engine | gpu-ai | Removing a baked-in watermark needs image inpainting. |
| video | add-text | supported | ffmpeg | Text overlay (drawtext). |
| video | add-logo | planned | ffmpeg | Needs a second file (the logo image). |
| video | thumbnail | supported | ffmpeg | Frame at 1 s as a JPEG. |
| video | extract-frames | supported | ffmpeg | Frames as images (capped at 30). |
| video | to-image-sequence | supported | ffmpeg | Frames as images (capped at 30). |
| video | image-sequence-to-video | planned | ffmpeg | Needs a multi-file job (the image sequence). |
| video | to-gif | supported | ffmpeg | Animated GIF, capped at 10 s. |
| video | gif-to-video | supported | ffmpeg | — |
| video | to-black-white | supported | ffmpeg | Greyscale conversion. |
| video | to-color | needs_engine | gpu-ai | Colourising needs a GPU AI model. |

## Audio

| Source | Target | Status | Engine | Note |
|---|---|---|---|---|
| mp3 | wav | supported | ffmpeg | — |
| wav | mp3 | supported | ffmpeg | — |
| mp3 | aac | supported | ffmpeg | — |
| aac | mp3 | supported | ffmpeg | — |
| mp3 | flac | supported | ffmpeg | — |
| flac | mp3 | supported | ffmpeg | — |
| wav | flac | supported | ffmpeg | — |
| flac | wav | supported | ffmpeg | — |
| m4a | mp3 | supported | ffmpeg | — |
| mp3 | m4a | supported | ffmpeg | — |
| ogg | mp3 | supported | ffmpeg | — |
| mp3 | ogg | supported | ffmpeg | — |
| wma | mp3 | supported | ffmpeg | — |
| aiff | wav | supported | ffmpeg | — |
| wav | aiff | supported | ffmpeg | — |
| opus | mp3 | supported | ffmpeg | — |
| mp3 | opus | supported | ffmpeg | — |
| amr | mp3 | supported | ffmpeg | — |
| mp3 | amr | supported | ffmpeg | — |
| audio | noise-reduction | supported | ffmpeg | afftdn filter. |
| audio | enhance | supported | ffmpeg | loudnorm + afftdn. |
| audio | normalize | supported | ffmpeg | loudnorm filter. |
| audio | equalize | supported | ffmpeg | equalizer filter. |
| audio | volume-boost | supported | ffmpeg | Volume filter. |
| audio | volume-reduce | supported | ffmpeg | Volume filter. |
| audio | bitrate | supported | ffmpeg | Target audio bitrate. |
| audio | sample-rate | supported | ffmpeg | Target sample rate. |
| audio | mono-to-stereo | supported | ffmpeg | — |
| audio | stereo-to-mono | supported | ffmpeg | — |
| audio | to-text | needs_engine | transcribe | Speech-to-text needs AWS Transcribe (paid beyond the free tier). |
| audio | text-to-speech | needs_engine | polly | Text-to-speech needs AWS Polly (paid beyond the free tier). |
| audio | voice-isolation | needs_engine | gpu-ai | Voice isolation needs a GPU AI model. |
| audio | vocal-removal | needs_engine | gpu-ai | Vocal removal needs a GPU AI model. |
| audio | trim | supported | ffmpeg | Start/end in seconds. |
| audio | merge | planned | ffmpeg | Needs a multi-file job. |
| audio | split | supported | ffmpeg | Split into equal parts. |

## Archives

| Source | Target | Status | Engine | Note |
|---|---|---|---|---|
| zip | 7z | supported | py7zr | — |
| 7z | zip | supported | py7zr | — |
| zip | tar | supported | stdlib | — |
| tar | zip | supported | stdlib | — |
| rar | zip | needs_engine | unrar | RAR extraction needs the unrar binary. |
| zip | rar | needs_engine | unrar | RAR creation needs the unrar binary. |
| tar | gz | supported | stdlib | — |
| gz | tar | supported | stdlib | — |
| tar.gz | zip | supported | stdlib | — |
| zip | tar.gz | supported | stdlib | — |
| file | zip | supported | stdlib | Wrap one file in a ZIP. |
| file | 7z | supported | py7zr | Wrap one file in a 7Z. |
| file | tar | supported | stdlib | Wrap one file in a TAR. |
| zip | extract | supported | stdlib | Each entry becomes a separate output file. |
| rar | extract | needs_engine | unrar | RAR extraction needs the unrar binary. |
| 7z | extract | supported | py7zr | Each entry becomes a separate output file. |
| tar | extract | supported | stdlib | Each entry becomes a separate output file. |
| gz | extract | supported | stdlib | — |
| tar.gz | extract | supported | stdlib | Each entry becomes a separate output file. |

## AI-Powered

| Source | Target | Status | Engine | Note |
|---|---|---|---|---|
| image | text | needs_engine | tesseract | OCR needs the Tesseract engine. |
| image | word | needs_engine | tesseract | OCR needs the Tesseract engine. |
| image | excel | needs_engine | tesseract | OCR needs the Tesseract engine. |
| image | csv | needs_engine | tesseract | OCR needs the Tesseract engine. |
| image | pdf | needs_engine | tesseract | OCR needs the Tesseract engine. |
| handwriting | text | needs_engine | tesseract | Handwriting OCR needs the Tesseract engine. |
| handwriting | word | needs_engine | tesseract | Handwriting OCR needs the Tesseract engine. |
| pdf | word | needs_engine | tesseract | Scanned PDF needs OCR (Tesseract engine). |
| pdf | excel | needs_engine | tesseract | Scanned PDF needs OCR (Tesseract engine). |
| pdf | searchable-pdf | needs_engine | tesseract | Searchable PDF needs OCR (Tesseract engine). |
| document | summary | needs_engine | llm | Summarisation needs a language-model service. |
| pdf | summary | needs_engine | llm | Summarisation needs a language-model service. |
| word | summary | needs_engine | llm | Summarisation needs a language-model service. |
| image | translation | needs_engine | llm | Translation needs a language-model service. |
| pdf | translation | needs_engine | llm | Translation needs a language-model service. |
| word | translation | needs_engine | llm | Translation needs a language-model service. |
| audio | text | needs_engine | transcribe | Speech-to-text needs AWS Transcribe (paid beyond the free tier). |
| video | text | needs_engine | transcribe | Speech-to-text needs AWS Transcribe (paid beyond the free tier). |
| video | subtitles | needs_engine | transcribe | Subtitles need AWS Transcribe (paid beyond the free tier). |
| audio | subtitles | needs_engine | transcribe | Subtitles need AWS Transcribe (paid beyond the free tier). |
| speech | text | needs_engine | transcribe | Speech-to-text needs AWS Transcribe (paid beyond the free tier). |
| text | speech | needs_engine | polly | Text-to-speech needs AWS Polly (paid beyond the free tier). |
| text | image | needs_engine | gpu-ai | Text-to-image needs a GPU image model. |
| image | image | needs_engine | gpu-ai | Image-to-image needs a GPU image model. |
| image | remove-background | needs_engine | rembg | Background removal needs the rembg model. |
| image | upscale | needs_engine | gpu-ai | AI upscaling needs a GPU model (e.g. Real-ESRGAN). |
| video | upscale | needs_engine | gpu-ai | AI upscaling needs a GPU model. |
| audio | enhance | needs_engine | gpu-ai | AI audio enhancement needs a GPU model. |
