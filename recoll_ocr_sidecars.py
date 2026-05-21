#!/usr/bin/env python3
"""
recoll_ocr_sidecars.py

Extracts embedded images from document formats and OCRs them,
writing sidecar .txt files that Recoll can index naturally.

Supported formats:
  .docx, .pptx, .xlsx  — Office Open XML (zip-based)
  .odt, .odp, .ods     — LibreOffice (zip-based)
  .eml                 — Email with image attachments
  .pdf                 — PDF with embedded raster images (requires pdfimages)

Sidecar naming:
  test-embed.docx  ->  test-embed.docx.img_image1.txt
  test-embed.eml   ->  test-embed.eml.img_screenshot.txt

Skips sidecar if it already exists and is newer than the source file.
Run this before recollindex.

Usage:
  python3 recoll_ocr_sidecars.py [--force] [directory ...]

  --force     Regenerate all sidecars even if up to date
  directory   One or more directories to scan (recursive)
              Defaults to topdirs in ~/.recoll/recoll.conf
"""

import argparse
import email
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

DEFAULT_CONF = Path.home() / ".recoll" / "recoll.conf"

# Zip-based formats and the directory prefix where their images live
ZIP_FORMATS = {
    ".docx": "word/media/",
    ".pptx": "ppt/media/",
    ".xlsx": "xl/media/",
    ".odt":  "Pictures/",
    ".odp":  "Pictures/",
    ".ods":  "Pictures/",
}

# Zip members to skip regardless of format (thumbnails, previews)
ZIP_SKIP_PREFIXES = ("Thumbnails/",)

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".tiff", ".tif", ".gif", ".bmp", ".jp2"}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def log(msg):
    print(msg, flush=True)


def is_image_member(member_name):
    return Path(member_name).suffix.lower() in IMAGE_EXTENSIONS


def ocr_image_bytes(image_bytes, suffix=".png"):
    """Run tesseract on raw image bytes, return extracted text or empty string."""
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(image_bytes)
        tmp_path = tmp.name
    try:
        result = subprocess.run(
            ["tesseract", tmp_path, "stdout", "-l", "eng", "--psm", "3"],
            capture_output=True, text=True, timeout=60
        )
        return result.stdout.strip()
    except Exception as e:
        log(f"  WARNING: tesseract failed: {e}")
        return ""
    finally:
        os.unlink(tmp_path)


def ocr_image_file(image_path):
    """Run tesseract on an image file, return extracted text or empty string."""
    try:
        result = subprocess.run(
            ["tesseract", str(image_path), "stdout", "-l", "eng", "--psm", "3"],
            capture_output=True, text=True, timeout=60
        )
        return result.stdout.strip()
    except Exception as e:
        log(f"  WARNING: tesseract failed: {e}")
        return ""


def sidecar_path(source_path, image_name):
    """
    Build a sidecar path next to the source file.
    e.g. /path/to/test-embed.docx + image1.png -> /path/to/test-embed.docx.img_image1.txt
    """
    stem = Path(image_name).stem
    safe = re.sub(r"[^a-zA-Z0-9_\-]", "_", stem)
    return Path(str(source_path) + f".img_{safe}.txt")


def should_skip(source_path, sidecar):
    """Return True if sidecar exists and is newer than source."""
    if not sidecar.exists():
        return False
    return sidecar.stat().st_mtime >= source_path.stat().st_mtime


def write_sidecar(sidecar, text):
    sidecar.write_text(text, encoding="utf-8")
    log(f"  Written: {sidecar.name}")


# ---------------------------------------------------------------------------
# Per-format processors
# ---------------------------------------------------------------------------

def process_zip_format(path, media_prefix, force):
    """Handle docx, pptx, xlsx, odt, odp, ods — all zip-based."""
    if not zipfile.is_zipfile(path):
        log(f"  SKIP: not a valid zip: {path.name}")
        return

    with zipfile.ZipFile(path) as z:
        members = [
            n for n in z.namelist()
            if n.startswith(media_prefix)
            and is_image_member(n)
            and not any(n.startswith(skip) for skip in ZIP_SKIP_PREFIXES)
        ]
        if not members:
            return

        for member in members:
            image_name = Path(member).name
            suffix = Path(member).suffix.lower() or ".png"
            sidecar = sidecar_path(path, image_name)

            if not force and should_skip(path, sidecar):
                log(f"  Up to date: {sidecar.name}")
                continue

            log(f"  OCR: {member}")
            image_bytes = z.read(member)
            text = ocr_image_bytes(image_bytes, suffix=suffix)

            if text:
                write_sidecar(sidecar, text)
            else:
                log(f"  WARNING: no text extracted from {member}")


def process_eml(path, force):
    """Handle .eml — walk MIME parts for image attachments."""
    try:
        msg = email.message_from_file(open(path, errors="replace"))
    except Exception as e:
        log(f"  ERROR reading eml: {e}")
        return

    for part in msg.walk():
        mime_type = part.get_content_type()
        if not mime_type.startswith("image/"):
            continue

        filename = part.get_filename() or f"attachment{path.stem}.png"
        suffix = Path(filename).suffix.lower() or ".png"
        sidecar = sidecar_path(path, filename)

        if not force and should_skip(path, sidecar):
            log(f"  Up to date: {sidecar.name}")
            continue

        log(f"  OCR: {filename} ({mime_type})")
        image_bytes = part.get_payload(decode=True)
        if not image_bytes:
            log(f"  WARNING: empty payload for {filename}")
            continue

        text = ocr_image_bytes(image_bytes, suffix=suffix)
        if text:
            write_sidecar(sidecar, text)
        else:
            log(f"  WARNING: no text extracted from {filename}")


def process_pdf(path, force):
    """Handle .pdf — extract embedded raster images via pdfimages, then OCR."""
    with tempfile.TemporaryDirectory() as tmpdir:
        # Extract all images from the PDF
        result = subprocess.run(
            ["pdfimages", "-png", str(path), os.path.join(tmpdir, "img")],
            capture_output=True, text=True
        )
        if result.returncode != 0:
            log(f"  WARNING: pdfimages failed: {result.stderr.strip()}")
            return

        image_files = sorted(Path(tmpdir).glob("img-*.png"))
        if not image_files:
            return

        for img_file in image_files:
            sidecar = sidecar_path(path, img_file.name)

            if not force and should_skip(path, sidecar):
                log(f"  Up to date: {sidecar.name}")
                continue

            log(f"  OCR: {img_file.name}")
            text = ocr_image_file(img_file)

            if text:
                write_sidecar(sidecar, text)
            else:
                log(f"  WARNING: no text extracted from {img_file.name}")


# ---------------------------------------------------------------------------
# Per-format processors (continued)
# ---------------------------------------------------------------------------

def process_msg(path, force):
    """Convert .msg to .eml using msgconvert. The .eml is then indexed by Recoll
    natively, and will be picked up by process_eml on the next script run."""
    eml_path = path.with_suffix(".eml")

    if not force and eml_path.exists() and eml_path.stat().st_mtime >= path.stat().st_mtime:
        log(f"  Up to date: {eml_path.name}")
        return

    result = subprocess.run(
        ["msgconvert", str(path)],
        capture_output=True, text=True,
        cwd=path.parent
    )
    if result.returncode != 0:
        log(f"  WARNING: msgconvert failed: {result.stderr.strip()}")
        return

    if eml_path.exists():
        log(f"  Written: {eml_path.name}")
        # Now process the freshly generated eml for embedded images
        process_eml(eml_path, force)
    else:
        log(f"  WARNING: msgconvert ran but {eml_path.name} not found")


# ---------------------------------------------------------------------------
# Dispatch table
# ---------------------------------------------------------------------------

def process_file(path, force):
    ext = path.suffix.lower()
    if ext in ZIP_FORMATS:
        process_zip_format(path, ZIP_FORMATS[ext], force)
    elif ext == ".eml":
        process_eml(path, force)
    elif ext == ".pdf":
        process_pdf(path, force)
    elif ext == ".msg":
        process_msg(path, force)


HANDLED_EXTENSIONS = set(ZIP_FORMATS.keys()) | {".eml", ".pdf", ".msg"}


# ---------------------------------------------------------------------------
# Directory scanning
# ---------------------------------------------------------------------------

def scan_directory(directory, force):
    directory = Path(directory).expanduser().resolve()
    if not directory.is_dir():
        log(f"WARNING: not a directory, skipping: {directory}")
        return

    log(f"\nScanning: {directory}")
    for root, dirs, files in os.walk(directory):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for filename in files:
            path = Path(root) / filename
            if path.suffix.lower() in HANDLED_EXTENSIONS:
                log(f"Processing {path.suffix.lower()[1:]}: {path.relative_to(directory)}")
                process_file(path, force)


# ---------------------------------------------------------------------------
# Read topdirs from recoll.conf
# ---------------------------------------------------------------------------

def read_topdirs(conf_path):
    topdirs = []
    try:
        for line in conf_path.read_text().splitlines():
            line = line.strip()
            if line.startswith("topdirs"):
                _, _, value = line.partition("=")
                topdirs = value.strip().split()
                break
    except Exception as e:
        log(f"WARNING: could not read {conf_path}: {e}")
    return topdirs


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--force", action="store_true",
                        help="Regenerate all sidecars even if up to date")
    parser.add_argument("directories", nargs="*",
                        help="Directories to scan (default: topdirs from recoll.conf)")
    args = parser.parse_args()

    directories = args.directories
    if not directories:
        directories = read_topdirs(DEFAULT_CONF)
    if not directories:
        log("ERROR: no directories specified and none found in recoll.conf")
        sys.exit(1)

    log(f"recoll_ocr_sidecars.py — force={args.force}")
    log(f"Directories: {directories}")

    for d in directories:
        scan_directory(d, args.force)

    log("\nDone. Now run: recollindex")


if __name__ == "__main__":
    main()
