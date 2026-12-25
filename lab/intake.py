"""Extract a reviewable failure candidate from one public GitHub issue."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess

from matcher import MODEL, Matcher

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("url", help="Public GitHub issue URL")
parser.add_argument("--issue-json", type=Path, help="Read previously captured issue JSON offline")
args = parser.parse_args()
match = re.fullmatch(r"https://github\.com/([\w.-]+/[\w.-]+)/issues/(\d+)", args.url)
if not match:
    parser.error("expected https://github.com/owner/repo/issues/123")
repo, number = match.groups()
endpoint = f"repos/{repo}/issues/{number}"
if args.issue_json:
    issue = json.loads(args.issue_json.read_text())
elif os.environ.get("GH_TOKEN"):
    issue = json.loads(subprocess.check_output(["gh", "api", endpoint], timeout=30))
else:
    issue = json.loads(subprocess.check_output([
        "curl", "-fsSL", "--max-time", "30", f"https://api.github.com/{endpoint}"
    ]))
if issue["html_url"].lower() != args.url.lower() or "pull_request" in issue:
    parser.error("the response does not match the requested GitHub issue")
body = issue.get("body") or ""
body = re.sub(r"(?s)```.*?```|<!--.*?-->|!\[[^\]]*\]\([^)]*\)|https?://\S+", " ", body)
segments = [" ".join(line.split()) for line in re.split(r"\n+|(?<=[.!?])\s+", body)]
segments = [line[:400] for line in segments if len(line) >= 25 and not line.startswith("#")][:35]
segments.insert(0, issue["title"])
matcher = Matcher()
failure_queries = [
    "The actual failure or error observed while testing document OCR.",
    "Recognition badly misread the text, returned no output, crashed, or ran out of memory.",
    "A reproducible condition triggers incorrect layout, slow OCR or low recognition accuracy.",
]
vectors = matcher.encode(failure_queries + segments)
scores = (vectors[3:] @ vectors[:3].T).max(axis=1)
selected = sorted(range(len(segments)), key=lambda index: (-scores[index], index))[:3]
evidence = [{"text": segments[i], "similarity": round(float(scores[i]), 5)} for i in selected]
rank = matcher.rank([issue["title"] + ". " + evidence[0]["text"]])[0]
print(json.dumps({
    "status": "needs_review", "source": args.url, "date": issue["created_at"][:10],
    "title": issue["title"], "evidence_candidates": evidence, "alternatives": rank[:3],
    "model": MODEL,
}, ensure_ascii=False, indent=2))
