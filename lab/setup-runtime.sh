#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .runtime/debs .runtime/system
(
  cd .runtime/debs
  apt-get download \
    tesseract-ocr tesseract-ocr-eng tesseract-ocr-osd libtesseract5 liblept5 \
    libgif7 libjpeg-turbo8 libopenjp2-7 libtiff6 libwebp7 libwebpmux3 \
    libjbig0 liblerc4 libdeflate0
)
for package in .runtime/debs/*.deb; do
  dpkg-deb -x "$package" .runtime/system
done
bash lab/run-local.sh -c '
import os
import subprocess
command = [os.environ["TESSERACT_BIN"], "--list-langs"]
assert set(subprocess.check_output(command, text=True).splitlines()[1:]) >= {"eng", "osd"}
'
/usr/bin/python3 -B lab/setup_runtime.py
