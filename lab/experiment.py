"""Run the predeclared CPU benchmark and publish auditable evidence."""
import argparse
from datetime import datetime, timezone
import hashlib
from itertools import combinations
import json
import math
import os
from pathlib import Path
import platform
import re
import signal
from statistics import median
import subprocess
import sys
from time import monotonic, sleep
import unicodedata

from fixtures import fixture
from matcher import Matcher, METHODS, MODEL, ROOT
from PIL import __version__ as pillow_version

LIMITS = {"cer": .05, "median_s": 3, "peak_mib": 256}
TIMEOUT = 60
SAMPLES = 3


def canonical(data):
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()


def write_json(path, data):
    path.write_bytes(canonical(data))


def chars(text):
    return " ".join(unicodedata.normalize("NFC", text).split())


def edits(ref, observed):
    previous = list(range(len(observed) + 1))
    for i, left in enumerate(ref, start=1):
        current = [i]
        for j, right in enumerate(observed, start=1):
            current.append(min(current[-1] + 1, previous[j] + 1, previous[j - 1] + (left != right)))
        previous = current
    return previous[-1]


def tree_rss(pid):
    procs = [pid]
    pages = 0
    while procs:
        item = procs.pop()
        proc = Path(f"/proc/{item}")
        try:
            pages += int((proc / "statm").read_text().split()[1])
            procs.extend(map(int, (proc / f"task/{item}/children").read_text().split()))
        except (FileNotFoundError, ProcessLookupError, IndexError):
            continue
    return pages * os.sysconf("SC_PAGE_SIZE") / 1048576


def measure(image, method, truth):
    start = monotonic()
    peak = 0.0
    status = "ok"
    with subprocess.Popen(
        [sys.executable, "-B", str(ROOT / "lab/worker.py"), str(image), method],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True,
    ) as process:
        while process.poll() is None:
            peak = max(peak, tree_rss(process.pid))
            if monotonic() - start > TIMEOUT:
                status = "timeout"
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                break
            sleep(.008)
        output, stderr = process.communicate()
        if status == "ok" and process.returncode:
            status = "error"
    transcript = output.decode(errors="replace").strip()
    return {
        "status": status, "seconds": round(monotonic() - start, 4), "peak_mib": round(peak, 2),
        "reference": truth, "recognized": transcript,
        "edits": edits(chars(truth), chars(transcript)) if status == "ok" else None,
        "chars": len(chars(truth)), "error": stderr.decode(errors="replace")[-800:] if status != "ok" else None,
    }


def aggregate(samples):
    if any(sample["status"] != "ok" for sample in samples):
        return None
    return {
        "cer": round(sum(s["edits"] for s in samples) / sum(s["chars"] for s in samples), 6),
        "median_s": median(s["seconds"] for s in samples),
        "peak_mib": max(s["peak_mib"] for s in samples),
    }


def classify(case, base, new):
    if base is None or new is None:
        return "error"
    if any(new[name] > limit for name, limit in LIMITS.items()):
        return "failed"
    if any(base[name] > limit for name, limit in LIMITS.items()):
        return "improved"
    if case["category"] == "资源" and new["peak_mib"] <= base["peak_mib"] * .8 and new["cer"] <= base["cer"] + .01:
        return "improved"
    return "baseline_ok"


def compare(results, order):
    if any(results[case_id]["status"] == "error" for case_id in order):
        return None
    wins = {case_id: int(results[case_id]["status"] == "improved") for case_id in order}
    top_ids = order[:5]
    top_hits = sum(wins[case_id] for case_id in top_ids)
    groups = math.comb(len(order), len(top_ids))
    distribution = [0] * (len(top_ids) + 1)
    for group in combinations(order, len(top_ids)):
        distribution[sum(wins[case_id] for case_id in group)] += 1
    return {
        "eligible": len(order), "improved": sum(wins.values()), "k": len(top_ids),
        "top_ids": top_ids, "top_hits": top_hits, "random_groups": groups,
        "random_expected_hits": round(sum(i * count for i, count in enumerate(distribution)) / groups, 5),
        "p_at_least_top": round(sum(distribution[top_hits:]) / groups, 6),
        "random_histogram": distribution,
    }


def validate_inputs(cases):
    assert len(cases) == len({case["id"] for case in cases}) == len({case["source"] for case in cases}) == 20
    for case in cases:
        assert re.fullmatch(r"SC-\d{2}", case["id"])
        assert re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+/issues/\d+", case["source"])
        assert ("fixture" in case) != ("pending" in case)


def run(run_dir):
    run_dir.mkdir(parents=True, exist_ok=True)
    checkpoints = run_dir / "checkpoints"
    checkpoints.mkdir(exist_ok=True)
    images = run_dir / "fixtures"
    images.mkdir(exist_ok=True)

    def log(message):
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        line = f"{stamp} {message}"
        print(line, flush=True)
        with (run_dir / "progress.log").open("a", encoding="utf-8") as stream:
            stream.write(line + "\n")

    cases = json.loads((ROOT / "data/cases.json").read_text())
    validate_inputs(cases)
    engine = subprocess.check_output([os.environ.get("TESSERACT_BIN", "tesseract"), "--version"], text=True).splitlines()[0]
    identity = {
        "commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "tesseract": engine, "pillow": pillow_version, "model": MODEL,
        "python": platform.python_version(), "architecture": platform.machine(),
        "cpu": next((line.partition(":")[2].strip() for line in Path("/proc/cpuinfo").read_text().splitlines()
                     if line.startswith("model name")), "unknown"),
    }
    signed_paths = [
        *sorted((ROOT / "data").glob("*.json")), *sorted((ROOT / "lab").glob("*.py")),
        ROOT / "lab/runtime-lock.json",
        *(Path(os.environ["TESSDATA_PREFIX"]) / name for name in ("eng.traineddata", "osd.traineddata")),
    ]
    signature = hashlib.sha256(canonical(identity) + b"".join(path.read_bytes() for path in signed_paths)).hexdigest()
    metadata = run_dir / "metadata.json"
    if metadata.exists():
        if json.loads(metadata.read_text())["signature"] != signature:
            raise ValueError("Checkpoint inputs or runner class differ; use a new run directory.")
    else:
        write_json(metadata, {**identity, "signature": signature})
    log(f"Preparing ranking on {engine}, platform {identity['cpu']}")
    matcher = Matcher()
    ranking = dict(zip(
        (case["id"] for case in cases), matcher.rank([case["signal"] for case in cases]), strict=True,
    ))
    order = sorted(
        (case["id"] for case in cases if "fixture" in case),
        key=lambda case_id: (-ranking[case_id][0]["score"], case_id),
    )
    write_json(run_dir / "plan.json", {"score_order": order, "ranking": ranking, "limits": LIMITS, "signature": signature})
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    results = {}
    for case in cases:
        case_id = case["id"]
        candidate = ranking[case_id][0]["method"]
        result = {"matches": ranking[case_id][:3]}
        results[case_id] = result
        if "fixture" not in case:
            result["status"] = "pending"
            continue
        records = {"baseline": [], "candidate": []}
        for index in range(SAMPLES):
            image_file = images / f"{case_id}-{index + 1}.png"
            image, truth = fixture(case["fixture"], index)
            if not image_file.exists():
                image.save(image_file, compress_level=1)
            if index == 0:
                image.thumbnail((660, 460))
                preview = images / f"{case_id}-preview.png"
                if not preview.exists():
                    image.save(preview)
            image_hash = hashlib.sha256(image_file.read_bytes()).hexdigest()
            for role, method in (("baseline", case.get("baseline", "auto")), ("candidate", candidate)):
                journal = checkpoints / f"{case_id}-{index + 1}-{role}.json"
                if journal.exists():
                    entry = json.loads(journal.read_text())
                    if entry["method"] != method or entry["image_sha256"] != image_hash:
                        raise ValueError(f"Checkpoint mismatch: {journal}")
                else:
                    entry = {**measure(image_file, method, truth), "method": method, "image_sha256": image_hash}
                    write_json(journal, entry)
                records[role].append(entry)
        base = aggregate(records["baseline"])
        new = aggregate(records["candidate"])
        result.update({
            "status": classify(case, base, new), "baseline": base, "candidate": new,
            "baseline_method": case.get("baseline", "auto"), "records": records,
        })
        log(f"{case_id} {candidate}: {result['status']}, baseline={base}, candidate={new}")
    report = {
        "schema": 1, "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "identity": identity, "signature": signature, "limits": LIMITS, "samples_per_case": SAMPLES,
        "workflow_url": os.environ.get("BENCHMARK_RUN_URL"), "methods": METHODS,
        "results": results, "comparison": compare(results, order),
    }
    write_json(run_dir / "report.json", report)
    log(f"Completed {len(order)} tested and {len(cases) - len(order)} pending cases. Report: {run_dir / 'report.json'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    args = parser.parse_args()
    run(args.run_dir.resolve())
