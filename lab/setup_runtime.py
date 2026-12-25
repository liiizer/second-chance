"""Lay out the pinned Ubuntu packages, Python wheels, and model in the project runtime."""
import hashlib
import io
import json
from pathlib import Path
import subprocess
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / ".runtime"

for asset in json.loads((ROOT / "lab/runtime-lock.json").read_text()):
    target = RUNTIME / "downloads" / asset["name"]
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        data = target.read_bytes()
    else:
        print(f"Fetching {target.name}", flush=True)
        data = subprocess.check_output(["curl", "-fsSL", "--max-time", "90", asset["url"]])
    if hashlib.sha256(data).hexdigest() != asset["sha256"]:
        raise ValueError(f"Dependency checksum mismatch: {target.name}")
    if not target.exists():
        target.write_bytes(data)
    if target.suffix == ".whl":
        with ZipFile(io.BytesIO(data)) as wheel:
            wheel.extractall(RUNTIME / "python")
    if target.suffix == ".deb":
        subprocess.run(["dpkg-deb", "-x", str(target), str(RUNTIME / "system")], check=True)
