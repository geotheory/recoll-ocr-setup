# recoll-ocr-setup

Configuration and scripts to enable full OCR indexing in [Recoll](https://www.lesbonscomptes.com/recoll/) on Lubuntu, including:

- Standalone image files (`.png`, `.jpg`, etc.)
- Images embedded in documents (`.docx`, `.pptx`, `.xlsx`, `.odt`, `.odp`, `.ods`, `.pdf`, `.eml`)

## Background

Recoll's default installation indexes text content but does not OCR images — either standalone image files or images embedded within documents. This setup adds that capability via two mechanisms:

1. **A patched `rclimg` filter** — fixes a protocol bug in Recoll 1.36's bundled filter that prevented standalone image files from being OCR'd.
2. **`recoll_ocr_sidecars.py`** — a pre-indexing script that extracts embedded images from document formats, OCRs them with Tesseract, and writes companion `.txt` sidecar files that Recoll indexes naturally.

## How sidecar files work

When `recoll_ocr_sidecars.py` finds an embedded image, it writes a plain text file alongside the original:

```
test-embed.docx           ← original document
test-embed.docx.img_image1.txt   ← sidecar with OCR text
```

Recoll indexes the sidecar as a normal text file. When you search and find the sidecar, you know exactly which document contains the image.

## Supported formats

| Format | How indexed |
|--------|-------------|
| `.png`, `.jpg`, `.jpeg`, `.tiff`, `.gif` | Direct OCR via patched `rclimg` |
| `.docx` | Sidecar from `word/media/` |
| `.pptx` | Sidecar from `ppt/media/` |
| `.xlsx` | Sidecar from `xl/media/` |
| `.odt`, `.odp`, `.ods` | Sidecar from `Pictures/` (thumbnails skipped) |
| `.pdf` | Sidecar via `pdfimages` extraction |
| `.eml` | Sidecar from MIME image attachments |
| `.msg` | Convert to `.eml` first (see below), then as `.eml` |

## Dependencies

```bash
sudo apt install recoll tesseract-ocr poppler-utils
```

Optional — for `.msg` (Outlook) file conversion:
```bash
sudo apt install libemail-outlook-message-perl
```

## Installation

```bash
git clone https://github.com/YOUR_USERNAME/recoll-ocr-setup.git
cd recoll-ocr-setup
bash install.sh
```

Then edit `~/.recoll/recoll.conf` — set `topdirs` to the directory you want indexed:

```
topdirs = /home/YOUR_USERNAME/Documents
```

## Usage

### Normal indexing (automatic)
`preindexcmd` in `recoll.conf` runs the sidecar script automatically before every index:

```bash
recollindex
```

### Force regeneration of all sidecars
```bash
python3 ~/.recoll/recoll_ocr_sidecars.py --force
recollindex
```

### Handle .msg files
Recoll does not natively handle Outlook `.msg` files. Convert them to `.eml` first,
then reindex:

```bash
find /path/to/your/documents -type f -name "*.msg" -exec msgconvert "{}" \;
recollindex
```

### Full reindex from scratch
```bash
recollindex -z
```

## File structure

```
recoll-ocr-setup/
├── README.md
├── install.sh
├── recoll_ocr_sidecars.py
└── recoll/
    ├── recoll.conf          # Template — edit before use
    ├── mimeconf
    └── filters/
        └── rclimg
```

## What was fixed and why

### rclimg protocol bug
Recoll communicates with external filters using a line-based protocol. The bundled
`rclimg` in Recoll 1.36 was missing a newline after the MIME type declaration:

```python
# Broken
send(f"Mimetype: 9\ntext/html")

# Fixed
send(f"Mimetype: 9\ntext/html\n")
```

This caused the filter to produce malformed output, which Recoll silently ignored,
resulting in image files being present in the index with no searchable content.

### recoll.conf cleanup
The default config used `filterdir` (singular, unrecognised) instead of `filterdirs`
(plural, correct), and `ocrmode = hocr` which caused the filter to hang. Both corrected.
