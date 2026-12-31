#!/usr/bin/env python3
"""Check reachability of today's article URLs collected from newspaper feeds.

This is a technical reachability check only. A successful HTTP response does not
prove that the URL is the original article, that the article is accurate, or
that its content is accessible in full.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Kathmandu")
TIMEOUT = 12
MAX_LINKS = 500  # Safety ceiling; exceeding it fails the stage instead of claiming all links were checked.
USER_AGENT = "LoksewaNewspaperLinkChecker/1.0 (+https://github.com/dineshpanday7799-hue/News-)"


def safe_url(value: str) -> bool:
    try:
        parsed = urlparse(value)
        return parsed.scheme in {"http", "https"} and bool(parsed.netloc)
    except ValueError:
        return False


def check_url(item: dict) -> dict:
    url = item.get("url") or ""
    result = {
        "title": item.get("title"),
        "url": url,
        "status": "invalid_url",
        "http_status": None,
        "final_url": None,
        "redirected": False,
        "error": None,
        "check_method": None,
    }
    if not safe_url(url):
        result["error"] = "Missing or invalid HTTP(S) URL"
        return result

    for method in ("HEAD", "GET"):
        request = urllib.request.Request(
            url,
            method=method,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
                **({"Range": "bytes=0-2047"} if method == "GET" else {}),
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                result.update({
                    "status": "reachable",
                    "http_status": response.status,
                    "final_url": response.geturl(),
                    "redirected": response.geturl().rstrip("/") != url.rstrip("/"),
                    "check_method": method,
                })
                return result
        except urllib.error.HTTPError as exc:
            # Some sites reject HEAD but allow GET. Retry those with GET.
            if method == "HEAD" and exc.code in {403, 405, 501}:
                continue
            result.update({
                "status": "unreachable",
                "http_status": exc.code,
                "final_url": exc.geturl(),
                "error": f"HTTP {exc.code}",
                "check_method": method,
            })
            return result
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            if method == "HEAD":
                continue
            result.update({
                "status": "unreachable",
                "error": f"{type(exc).__name__}: {exc}",
                "check_method": method,
            })
            return result
    result["status"] = "unreachable"
    result["error"] = "HEAD and GET checks failed"
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("collection_json", type=Path)
    args = parser.parse_args()
    if not args.collection_json.is_file():
        print(f"Collection file not found: {args.collection_json}", file=sys.stderr)
        return 2

    collection = json.loads(args.collection_json.read_text(encoding="utf-8"))
    run_date = collection.get("run_date_nepal")
    candidates = []
    seen = set()
    for source in collection.get("sources", []):
        if source.get("status") != "ok":
            continue
        for item in source.get("items", []):
            if item.get("published_nepal_date") != run_date:
                continue
            url = item.get("url")
            if url and url not in seen:
                seen.add(url)
                candidates.append(item)

    truncated = len(candidates) > MAX_LINKS
    candidates = candidates[:MAX_LINKS]
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        checks = list(pool.map(check_url, candidates))

    report = {
        "schema_version": 1,
        "stage": "article_url_reachability_only",
        "run_date_nepal": run_date,
        "checked_at_nepal": dt.datetime.now(TZ).isoformat(),
        "candidate_count_today": len(seen),
        "checked_count": len(checks),
        "not_checked_due_to_limit": max(0, len(seen) - len(checks)),
        "truncated": truncated,
        "reachable_count": sum(x["status"] == "reachable" for x in checks),
        "unreachable_count": sum(x["status"] != "reachable" for x in checks),
        "checks": checks,
        "limitations": [
            "Reachability is not proof that a URL is the original article page.",
            "HTTP success does not prove full article text is accessible or accurate.",
            "A redirect is recorded but not automatically treated as an invalid link.",
            "Only feed entries dated today in Nepal time are checked, up to the configured limit.",
        ],
    }
    out = Path("collection-output") / f"link-check-{run_date}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "report": str(out),
        "candidate_count_today": report["candidate_count_today"],
        "checked_count": report["checked_count"],
        "reachable_count": report["reachable_count"],
        "unreachable_count": report["unreachable_count"],
        "truncated": report["truncated"],
    }, indent=2))
    # A link failure is recorded for review; it does not invalidate collection.
    return 1 if report["truncated"] else 0


if __name__ == "__main__":
    sys.exit(main())
