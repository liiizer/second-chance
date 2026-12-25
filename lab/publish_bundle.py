"""Validate run evidence and assemble a static Pages directory."""
import argparse
import json
from pathlib import Path
import shutil

from experiment import compare, validate_inputs

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("run", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
cases_file = root / "data/cases.json"
cases = json.loads(cases_file.read_text())
validate_inputs(cases)
report = json.loads((args.run / "report.json").read_text())
plan = json.loads((args.run / "plan.json").read_text())
assert report["signature"] == plan["signature"]
assert set(report["results"]) == {case["id"] for case in cases}
assert report["comparison"] == compare(report["results"], plan["score_order"])
for case in cases:
    result = report["results"][case["id"]]
    assert (result["status"] == "pending") == ("pending" in case)
    if "fixture" in case:
        assert len(result["records"]["candidate"]) == len(result["records"]["baseline"]) == report["samples_per_case"]

args.output.mkdir(parents=True, exist_ok=True)
assets = args.output / "fixtures"
assets.mkdir(exist_ok=True)
for path in (root / "site").iterdir():
    if path.is_file():
        shutil.copy2(path, args.output / path.name)
for path in [cases_file, args.run / "report.json", args.run / "plan.json", args.run / "progress.log", root / "SPEC.md"]:
    shutil.copy2(path, args.output / path.name)
for preview in (args.run / "fixtures").glob("*-preview.png"):
    shutil.copy2(preview, assets / preview.name)
assert (args.output / "index.html").exists()
assert len(list(assets.glob("*-preview.png"))) == len(plan["score_order"])
print(f"Validated {len(cases)} cases and {len(plan['score_order'])} benchmark previews in {args.output}")
