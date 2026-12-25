#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .runtime/system
/usr/bin/python3 -B lab/setup_runtime.py
bash lab/run-local.sh -c '
import os
import subprocess
command = [os.environ["TESSERACT_BIN"], "--list-langs"]
assert set(subprocess.check_output(command, text=True).splitlines()[1:]) >= {"eng", "osd"}
'
