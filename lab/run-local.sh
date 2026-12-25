#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH="$PWD/.runtime/python"
export LD_LIBRARY_PATH="$PWD/.runtime/system/usr/lib/x86_64-linux-gnu"
export TESSERACT_BIN="$PWD/.runtime/system/usr/bin/tesseract"
export TESSDATA_PREFIX="$PWD/.runtime/system/usr/share/tesseract-ocr/5/tessdata"
export OMP_THREAD_LIMIT=1 OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
exec /usr/bin/python3 -B "$@"
