#!/usr/bin/env bash
# install.sh — sets up Recoll OCR configuration
# Run from the repo root: bash install.sh

set -e

RECOLL_DIR="$HOME/.recoll"
FILTERS_DIR="$RECOLL_DIR/filters"

echo "Creating directories..."
mkdir -p "$FILTERS_DIR"

echo "Copying recoll_ocr_sidecars.py..."
cp recoll_ocr_sidecars.py "$RECOLL_DIR/recoll_ocr_sidecars.py"

echo "Copying filters/rclimg..."
cp recoll/filters/rclimg "$FILTERS_DIR/rclimg"
chmod +x "$FILTERS_DIR/rclimg"

echo "Copying mimeconf..."
cp recoll/mimeconf "$RECOLL_DIR/mimeconf"

echo ""
echo "NOTE: recoll.conf has NOT been copied automatically."
echo "It contains machine-specific paths (topdirs, filterdirs, preindexcmd)."
echo "Edit recoll/recoll.conf in the repo, replacing YOUR_USERNAME with your"
echo "username and setting topdirs to your index directory, then copy manually:"
echo ""
echo "  cp recoll/recoll.conf $RECOLL_DIR/recoll.conf"
echo ""
echo "Dependencies required:"
echo "  sudo apt install recoll tesseract-ocr poppler-utils"
echo "  pip install --break-system-packages pillow"
echo ""
echo "Optional (for .msg conversion):"
echo "  sudo apt install libemail-outlook-message-perl"
echo ""
echo "Done. After editing recoll.conf, run:"
echo "  recollindex"
