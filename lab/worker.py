"""Execute one local OCR recipe on one test fixture."""
import argparse
import csv
import io
import os
import subprocess

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("image")
parser.add_argument("method")
args = parser.parse_args()


def recognize(source, psm, *, data=None, config=(), tsv=False):
    command = [
        os.environ.get("TESSERACT_BIN", "tesseract"), source, "stdout",
        "-l", "eng", "--oem", "1", "--psm", str(psm), *config,
    ]
    if tsv:
        command.append("tsv")
    output = subprocess.run(command, input=data, capture_output=True, check=False)
    if output.returncode:
        raise RuntimeError(output.stderr.decode(errors="replace")[-800:])
    return output.stdout.decode("utf-8", errors="replace")


def as_png(image):
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", compress_level=1)
    return buffer.getvalue()


psm = {"auto": 3, "osd": 1, "block": 6, "line": 7, "sparse": 11, "serial": 7}
method = args.method
if method in {"auto", "block", "osd", "line", "serial"}:
    settings = ("-c", "load_system_dawg=0", "-c", "load_freq_dawg=0") if method == "serial" else ()
    print(recognize(args.image, psm[method], config=settings))
else:
    from PIL import Image, ImageChops, ImageFilter, ImageOps, ImageStat

    with Image.open(args.image) as source:
        image = source.convert("L")
    if method == "rotate":
        scored = []
        for angle in (0, 90, 180, 270):
            page = image.rotate(angle, expand=True)
            raw = recognize("stdin", 6, data=as_png(page), tsv=True)
            words = [
                (row["text"], max(0, float(row["conf"])))
                for row in csv.DictReader(io.StringIO(raw), delimiter="\t", quoting=csv.QUOTE_NONE)
                if row["level"] == "5" and row["text"].strip()
            ]
            score = sum(conf * len(word) for word, conf in words) / max(1, sum(len(word) for word, _ in words))
            scored.append((score, " ".join(word for word, _ in words)))
        print(max(scored, key=lambda candidate: candidate[0])[1])
    else:
        if method == "invert":
            if ImageStat.Stat(image).median[0] < 128:
                image = ImageOps.invert(image)
            mode = 7
        elif method == "levels":
            background = image.filter(ImageFilter.GaussianBlur(19))
            image = ImageOps.autocontrast(ImageChops.subtract(image, background, offset=128), cutoff=1)
            mode = 6
        elif method == "resize":
            image.thumbnail((2000, 2000), Image.Resampling.LANCZOS)
            mode = 3
        elif method in {"upscale", "sparse"}:
            factor = 3 if method == "upscale" else 2
            image = image.resize((image.width * factor, image.height * factor), Image.Resampling.LANCZOS)
            image = ImageOps.expand(image, border=20, fill=255)
            mode = 7 if method == "upscale" else 11
        else:
            raise ValueError(f"unknown method {method}")
        print(recognize("stdin", mode, data=as_png(image)))
