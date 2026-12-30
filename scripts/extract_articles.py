#!/usr/bin/env python3
"""Extract candidate article text from today's collected newspaper URLs.

Extraction is deliberately non-publishing. Each result carries provenance and
quality signals; heuristic extraction must be reviewed before factual analysis.
"""
from __future__ import annotations

import concurrent.futures
import datetime as dt
import html
import json
import re
import sys
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Kathmandu")
TIMEOUT = 20
MAX_BYTES = 2_500_000
MAX_ARTICLES = 60
USER_AGENT = "LoksewaNewspaperExtractor/1.0 (+https://github.com/dineshpanday7799-hue/News-)"


class ArticleParser(HTMLParser):
    """Collect title/meta, canonical URL and text inside article/main containers."""

    BLOCKS = {"p", "h1", "h2", "h3", "li", "blockquote"}
    SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "header", "form"}

    def __init__(self, base_url: str):
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.title_parts: list[str] = []
        self.in_title = False
        self.meta: dict[str, str] = {}
        self.canonical: str | None = None
        self.blocks: list[str] = []
        self.current: list[str] = []
        self.capture_depth = 0
        self.skip_depth = 0
        self.capture_stack: list[bool] = []
        self.skip_stack: list[bool] = []

    def handle_starttag(self, tag: str, attrs):
        attrs = {k.lower(): (v or "") for k, v in attrs}
        if tag == "title":
            self.in_title = True
        if tag == "meta":
            key = (attrs.get("property") or attrs.get("name") or "").lower()
            value = attrs.get("content", "").strip()
            if key and value:
                self.meta[key] = value
        if tag == "link" and "canonical" in attrs.get("rel", "").lower():
            href = attrs.get("href")
            if href:
                self.canonical = urljoin(self.base_url, href)

        parent_capture = self.capture_depth > 0
        parent_skip = self.skip_depth > 0
        is_capture = tag in {"article", "main"} and not parent_skip
        is_skip = tag in self.SKIP
        self.capture_stack.append(is_capture)
        self.skip_stack.append(is_skip)
        if is_capture:
            self.capture_depth += 1
        if is_skip:
            self.skip_depth += 1

        if self.capture_depth and not self.skip_depth and tag in self.BLOCKS:
            if self.current:
                self._flush()
        if self.capture_depth and not self.skip_depth and tag == "br":
            self._flush()

    def handle_endtag(self, tag: str):
        if tag == "title":
            self.in_title = False
        if self.capture_depth and not self.skip_depth and tag in self.BLOCKS:
            self._flush()
        if self.capture_stack:
            was_capture = self.capture_stack.pop()
            was_skip = self.skip_stack.pop()
            if was_capture:
                self.capture_depth = max(0, self.capture_depth - 1)
            if was_skip:
                self.skip_depth = max(0, self.skip_depth - 1)

    def handle_data(self, data: str):
        value = re.sub(r"\s+", " ", data).strip()
        if not value:
            return
        if self.in_title:
            self.title_parts.append(value)
        if self.capture_depth and not self.skip_depth:
            self.current.append(value)

    def _flush(self):
        value = re.sub(r"\s+", " ", " ".join(self.current)).strip()
        if value and (not self.blocks or value != self.blocks[-1]):
            self.blocks.append(value)
        self.current = []


def clean_text(value: str) -> str:
    value = html.unescape(value or "")
    return re.sub(r"\s+", " ", value).strip()


def extract_one(item: dict) -> dict:
    url = item.get("url", "")
    result = {
        "title_from_feed": item.get("title"),
        "source_url": url,
        "final_url": None,
        "canonical_url": None,
        "page_title": None,
        "description": None,
        "published_nepal_date": item.get("published_nepal_date"),
        "extraction_status": "failed",
        "quality": "needs_review",
        "word_count": 0,
        "text": "",
        "error": None,
    }
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        result["error"] = "Invalid source URL"
        return result
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"},
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            content_type = response.headers.get("Content-Type", "")
            if "html" not in content_type.lower():
                raise ValueError(f"Non-HTML response: {content_type}")
            raw = response.read(MAX_BYTES + 1)
            result["final_url"] = response.geturl()
        if len(raw) > MAX_BYTES:
            raise ValueError(f"Article page exceeded {MAX_BYTES} byte safety limit")
        charset_match = re.search(br"charset\s*=\s*['\"]?([\w.-]+)", raw[:4096], re.I)
        charset = charset_match.group(1).decode("ascii", "ignore") if charset_match else "utf-8"
        try:
            source = raw.decode(charset, errors="replace")
        except LookupError:
            source = raw.decode("utf-8", errors="replace")
        parser = ArticleParser(result["final_url"] or url)
        parser.feed(source)
        parser.close()
        result["canonical_url"] = parser.canonical
        result["page_title"] = clean_text(" ".join(parser.title_parts)) or parser.meta.get("og:title")
        result["description"] = parser.meta.get("description") or parser.meta.get("og:description")
        text = "\n\n".join(parser.blocks)
        words = re.findall(r"\b[\w’'-]+\b", text, flags=re.UNICODE)
        result["text"] = text
        result["word_count"] = len(words)
        if len(text) < 250 or len(words) < 40:
            result["extraction_status"] = "thin_or_blocked"
            result["error"] = "Page returned too little article text; manual/source-specific extraction required"
        else:
            result["extraction_status"] = "extracted"
            result["quality"] = "heuristic_review_required"
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    except Exception as exc:
        result["error"] = f"Parser error: {type(exc).__name__}: {exc}"
    return result


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: extract_articles.py collection-output/collection-YYYY-MM-DD.json", file=sys.stderr)
        return 2
    input_path = Path(sys.argv[1])
    if not input_path.is_file():
        print(f"Collection file not found: {input_path}", file=sys.stderr)
        return 2
    collection = json.loads(input_path.read_text(encoding="utf-8"))
    run_date = collection.get("run_date_nepal")
    items, seen = [], set()
    for source in collection.get("sources", []):
        if source.get("status") != "ok":
            continue
        for item in source.get("items", []):
            if item.get("published_nepal_date") == run_date and item.get("url") not in seen:
                seen.add(item.get("url"))
                items.append(item)
    truncated = len(items) > MAX_ARTICLES
    items = items[:MAX_ARTICLES]
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(extract_one, items))
    report = {
        "schema_version": 1,
        "stage": "heuristic_article_extraction",
        "run_date_nepal": run_date,
        "created_at_nepal": dt.datetime.now(TZ).isoformat(),
        "candidate_count_today": len(seen),
        "attempted_count": len(results),
        "not_attempted_due_to_limit": max(0, len(seen) - len(results)),
        "truncated": truncated,
        "extracted_count": sum(x["extraction_status"] == "extracted" for x in results),
        "thin_or_blocked_count": sum(x["extraction_status"] == "thin_or_blocked" for x in results),
        "failed_count": sum(x["extraction_status"] == "failed" for x in results),
        "articles": results,
        "limitations": [
            "Generic HTML extraction is heuristic and may include page furniture or miss article paragraphs.",
            "No fact-checking, relevance screening, syllabus mapping, or AI analysis is performed.",
            "Canonical URLs and redirects are recorded but not certified as original article links.",
            "All extracted text must be reviewed against the original page before publication.",
        ],
    }
    output = Path("collection-output") / f"extraction-{run_date}.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "report": str(output),
        "candidate_count_today": report["candidate_count_today"],
        "attempted_count": report["attempted_count"],
        "extracted_count": report["extracted_count"],
        "thin_or_blocked_count": report["thin_or_blocked_count"],
        "failed_count": report["failed_count"],
        "truncated": report["truncated"],
    }, indent=2))
    # Extraction failures are retained as review items; they do not publish.
    return 0


if __name__ == "__main__":
    sys.exit(main())
