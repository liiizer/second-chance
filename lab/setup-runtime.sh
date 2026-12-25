#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .runtime/debs .runtime/system
(
  cd .runtime/debs
  apt-get download tesseract-ocr tesseract-ocr-eng tesseract-ocr-osd libtesseract5 liblept5
)
for package in .runtime/debs/*.deb; do
  dpkg-deb -x "$package" .runtime/system
done
/usr/bin/python3 -B lab/setup_runtime.py
