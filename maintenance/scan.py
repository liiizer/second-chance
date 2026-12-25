"""Scan public historical repositories and persist dated GitHub evidence."""
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from itertools import zip_longest
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

LIMIT = 50
QUERY_GROUPS = {
    "OCR": ("topic:ocr", "ocr in:name,description"),
    "扫描": ('"document scanner" in:name,description', "topic:document-scanner"),
    "PDF 文档": ('ocr in:description topic:pdf', "topic:document-analysis"),
    "文字检测": ('"text detection" in:description', '"document layout" in:description'),
}
RECORD_BRANCH = "research"
REPO = os.environ.get("GITHUB_REPOSITORY", "liiizer/second-chance")
ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / ".runtime/scouting"
DAY = datetime.now(ZoneInfo("Asia/Shanghai")).date()
CUTOFF = (DAY - timedelta(days=730)).isoformat()
RUN_URL = f"https://github.com/{REPO}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
TOKEN = os.environ["GITHUB_TOKEN"]
SIGNALS = {
    "资源": r"out of memory|memory (?:usage|leak|limit)|\boom\b|too slow|takes .*?seconds|latency|performance",
    "图像质量": r"accuracy|low contrast|blurry|poor quality|not recogniz|misread|wrong text|skew",
    "版面": r"table (?:extraction|recognition)|multi.?column|reading order|layout|rotated|rotation|scanned pdf",
    "端侧": r"offline|on.device|mobile|cpu.only|webassembly|low.resource",
    "失败": r"fails? to|crash|empty (?:page|output|result)|timeout|unsupported|does not work|cannot (?:read|detect|recognize)",
}
LOG_PATH = FOLDER / "progress.log"


def api(path, *, query=None, body=None, optional=()):
    url = "https://api.github.com/" + path
    if query:
        url += "?" + urlencode(query)
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {TOKEN}",
        "User-Agent": "second-chance-scouting",
    }
    data = json.dumps(body).encode() if body is not None else None
    if data is not None:
        headers["Content-Type"] = "application/json"
    try:
        request = Request(url, data=data, headers=headers, method="PUT" if data is not None else "GET")
        with urlopen(request, timeout=25) as response:
            return json.load(response)
    except HTTPError as error:
        if error.code in optional:
            return None
        raise RuntimeError(f"GitHub HTTP {error.code} at {path}") from error


def log(message):
    text = f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {message}"
    print(text, flush=True)
    with LOG_PATH.open("a", encoding="utf-8") as log_file:
        log_file.write(text + "\n")


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def dated_file(day):
    return f"repos/{REPO}/contents/maintenance/runs/{day}.json"


def saved_report(day):
    upstream = api(dated_file(day), query={"ref": RECORD_BRANCH}, optional=(404,))
    if not upstream:
        return None, None
    return json.loads(base64.b64decode(upstream["content"])), upstream["sha"]


def discovery(history):
    filters = f"created:<={CUTOFF} stars:3..10000 fork:false is:public"
    categories = {}
    queries = []
    for group, terms in QUERY_GROUPS.items():
        members = {}
        for term in terms:
            expression = f"{term} {filters}"
            result = api("search/repositories", query={"q": expression, "sort": "stars", "per_page": 100})
            queries.append({"query": expression, "returned": len(result["items"]), "total": result["total_count"]})
            for repo in result["items"]:
                if not repo["private"] and not repo["fork"] and repo["created_at"][:10] <= CUTOFF:
                    members[repo["id"]] = {
                        "id": repo["id"], "repo": repo["full_name"], "url": repo["html_url"],
                        "created_at": repo["created_at"][:10], "stars": repo["stargazers_count"],
                        "archived": repo["archived"], "category": group, "issues_enabled": repo["has_issues"],
                    }
        categories[group] = sorted(
            members.values(),
            key=lambda repo: (repo["id"] in history, sha256(f"{DAY}:{repo['id']}".encode()).digest()),
        )
    seen = set()
    candidates = []
    for batch in zip_longest(*categories.values()):
        for repo in batch:
            if repo is None or repo["id"] in seen:
                continue
            seen.add(repo["id"])
            candidates.append(repo)
    candidates.sort(key=lambda repo: repo["id"] in history)
    return queries, candidates


def inspect(repo):
    endpoint = f"repos/{quote(repo['repo'], safe='/')}/issues"
    raw = api(
        endpoint, query={"state": "closed", "sort": "comments", "direction": "desc", "per_page": 40},
        optional=(404, 410),
    ) if repo["issues_enabled"] else None
    eligible = [
        issue for issue in (raw or [])
        if "pull_request" not in issue and issue["created_at"][:10] <= CUTOFF
    ]
    findings = []
    for issue in eligible:
        title = issue["title"]
        source_text = title + "\n" + (issue.get("body") or "")[:3200]
        matched = [name for name, pattern in SIGNALS.items() if re.search(pattern, source_text, flags=re.I)]
        if not matched:
            continue
        score = 2 * len(matched) + ("失败" in matched) + ("资源" in matched)
        findings.append({
            "number": issue["number"], "title": title[:180], "source": issue["html_url"],
            "opened": issue["created_at"][:10], "comments": issue["comments"],
            "signals": matched, "triage_score": score,
        })
    findings.sort(key=lambda item: (-item["triage_score"], -item["comments"], item["number"]))
    return {
        **repo, "issue_read": ("ok" if raw is not None else
                              "disabled" if not repo["issues_enabled"] else "unavailable"),
        "historical_issues_examined": len(eligible), "leads": findings[:2],
    }


def run():
    FOLDER.mkdir(parents=True, exist_ok=True)
    work = FOLDER / "checkpoints"
    work.mkdir(exist_ok=True)
    log(f"Scan log: {LOG_PATH}; date={DAY}; evidence cutoff={CUTOFF}; target={LIMIT}")
    previous, previous_sha = saved_report(DAY)
    if previous and previous["status"] == "complete":
        if previous["scanned"] != LIMIT or len({r["id"] for r in previous["repositories"]}) != LIMIT:
            raise ValueError("Existing complete report does not contain 50 distinct repositories")
        save(FOLDER / "report.json", previous)
        log(f"Reused a verified complete report from {previous['workflow_url']}")
        return
    plan_file = FOLDER / "plan.json"
    if plan_file.exists():
        plan = json.loads(plan_file.read_text())
        if plan["date"] != str(DAY) or plan["commit"] != os.environ.get("GITHUB_SHA"):
            raise ValueError("Resume requires the original date and source commit.")
    else:
        history = set()
        for delta in range(1, 8):
            older, _ = saved_report(DAY - timedelta(days=delta))
            if older:
                history.update(item["id"] for item in older["repositories"])
        queries, candidates = discovery(history)
        plan = {
            "date": str(DAY), "commit": os.environ.get("GITHUB_SHA"),
            "queries": queries, "candidates": candidates, "excluded_if_available": sorted(history),
        }
        save(plan_file, plan)
    if len(plan["candidates"]) < LIMIT:
        log(f"Discovery returned only {len(plan['candidates'])} unique repositories.")

    def scan(repo):
        record = work / f"{repo['id']}.json"
        if record.exists():
            return json.loads(record.read_text())
        result = inspect(repo)
        save(record, result)
        return result

    with ThreadPoolExecutor(max_workers=4) as pool:
        scanned = []
        for repo in pool.map(scan, plan["candidates"][:LIMIT]):
            scanned.append(repo)
            log(f"{len(scanned):02d}/{LIMIT} {repo['repo']} — {repo['issue_read']}, "
                f"{repo['historical_issues_examined']} historical issues, {len(repo['leads'])} leads")
    top = [{**item, "repo": repo["repo"]} for repo in scanned for item in repo["leads"][:1]]
    top.sort(key=lambda item: (-item["triage_score"], -item["comments"], item["repo"]))
    assert len({repo["id"] for repo in scanned}) == len(scanned)
    report = {
        "date": str(DAY), "status": "complete" if len(scanned) == LIMIT else "partial",
        "workflow_url": RUN_URL, "commit": plan["commit"], "target": LIMIT, "scanned": len(scanned),
        "candidate_repositories": len(plan["candidates"]), "cutoff": CUTOFF,
        "repos_with_old_issues": sum(repo["historical_issues_examined"] > 0 for repo in scanned),
        "repos_with_leads": len(top),
        "repos_without_issues_access": sum(repo["issue_read"] != "ok" for repo in scanned),
        "revisited_from_previous_7_days": sum(repo["id"] in set(plan["excluded_if_available"]) for repo in scanned),
        "queries": plan["queries"], "triage_shortlist": top[:10], "repositories": scanned,
    }
    output = FOLDER / "report.json"
    save(output, report)
    payload = {
        "branch": RECORD_BRANCH, "message": f"Record Second Chance scan for {DAY}",
        "content": base64.b64encode(output.read_bytes()).decode("ascii"),
    }
    if previous_sha:
        payload["sha"] = previous_sha
    receipt = api(dated_file(DAY), body=payload)
    log(f"Recorded {len(scanned)}/{LIMIT} repositories in {receipt['commit']['html_url']}")


if __name__ == "__main__":
    run()
