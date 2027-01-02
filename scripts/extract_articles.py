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
MAX_ARTICLES = 500  # Safety ceiling; exceeding it fails the stage instead of claiming full coverage.
USER_AGENT = "LoksewaNewspaperExtractor/1.0 (+https://github.com/dineshpanday7799-hue/News-)"


class ArticleParser(HTMLParser):
    """Collect title/meta, canonical URL and text inside article/main containers."""

    BLOCKS = {"p", "h1", "h2", "h3", "li", "blockquote"}
    SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "header", "form"}
    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}

    def __init__(self, base_url: str):
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.title_parts: list[str] = []
        self.in_title = False
        self.meta: dict[str, str] = {}
        self.canonical: str | None = None
        self.blocks: list[str] = []
        self.current: list[str] = []
        self.fallback_blocks: list[str] = []
        self.fallback_current: list[str] = []
        self.body_depth = 0
        self.capture_depth = 0
        self.skip_depth = 0

    def handle_starttag(self, tag: str, attrs):
        attrs = {k.lower(): (v or "") for k, v in attrs}
        if tag == "title":
            self.in_title = True
        if tag == "body":
            self.body_depth += 1
        if tag == "meta":
            key = (attrs.get("property") or attrs.get("name") or "").lower()
            value = attrs.get("content", "").strip()
            if key and value:
                self.meta[key] = value
        if tag == "link" and "canonical" in attrs.get("rel", "").lower():
            href = attrs.get("href")
            if href:
                self.canonical = urljoin(self.base_url, href)
        if tag in self.SKIP:
            self.skip_depth += 1
        elif tag in {"article", "main"} and self.skip_depth == 0:
            self.capture_depth += 1
        if self.capture_depth and self.skip_depth == 0 and tag in self.BLOCKS:
            self._flush()
        elif self.body_depth and self.skip_depth == 0 and tag in self.BLOCKS:
            self._flush_fallback()
        if self.capture_depth and self.skip_depth == 0 and tag == "br":
            self._flush()
        elif self.body_depth and self.skip_depth == 0 and tag == "br":
            self._flush_fallback()

    def handle_startendtag(self, tag: str, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str):
        if tag == "title":
            self.in_title = False
        if self.capture_depth and self.skip_depth == 0 and tag in self.BLOCKS:
            self._flush()
        elif self.body_depth and self.skip_depth == 0 and tag in self.BLOCKS:
            self._flush_fallback()
        if tag in self.SKIP and self.skip_depth:
            self.skip_depth -= 1
        elif tag in {"article", "main"} and self.capture_depth and self.skip_depth == 0:
            self.capture_depth -= 1
        if tag == "body" and self.body_depth:
            self.body_depth -= 1

    def handle_data(self, data: str):
        value = re.sub(r"\s+", " ", data).strip()
        if not value:
            return
        if self.in_title:
            self.title_parts.append(value)
        if self.capture_depth and not self.skip_depth:
            self.current.append(value)
        elif self.body_depth and not self.skip_depth:
            self.fallback_current.append(value)

    def close(self):
        super().close()
        self._flush()
        self._flush_fallback()
        if not self.blocks:
            self.blocks = self.fallback_blocks

    def _flush_fallback(self):
        value = re.sub(r"\s+", " ", " ".join(self.fallback_current)).strip()
        if value and (not self.fallback_blocks or value != self.fallback_blocks[-1]):
            self.fallback_blocks.append(value)
        self.fallback_current = []

    def _flush(self):
        value = re.sub(r"\s+", " ", " ".join(self.current)).strip()
        if value and (not self.blocks or value != self.blocks[-1]):
            self.blocks.append(value)
        self.current = []


def structured_article_data(page: str) -> dict:
    """Read common Schema.org JSON-LD article fields when publishers provide them."""
    found = {}
    for match in re.finditer(
        r'<script\b[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script\s*>',
        page, flags=re.I | re.S
    ):
        raw = html.unescape(match.group(1)).strip()
        try:
            data = json.loads(raw)
        except (ValueError, TypeError):
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            item = stack.pop(0)
            if isinstance(item, list):
                stack.extend(item)
            elif isinstance(item, dict):
                graph = item.get("@graph")
                if isinstance(graph, list):
                    stack.extend(graph)
                types = item.get("@type", [])
                if isinstance(types, str):
                    types = [types]
                if any(str(t).lower() in {"article", "newsarticle", "reportagenewsarticle"} for t in types):
                    for key in ("articleBody", "headline", "datePublished", "dateModified", "description", "url", "mainEntityOfPage"):
                        if key in item and key not in found:
                            found[key] = item[key]
    return found


def canonical_identity(source_url: str, canonical_url: str | None) -> tuple[str, bool | None]:
    """Compare canonical and source hosts without treating foreign canonicals as originals."""
    if not canonical_url:
        return "not_provided", None
    source_host = (urlparse(source_url).hostname or "").lower().removeprefix("www.")
    canonical_host = (urlparse(canonical_url).hostname or "").lower().removeprefix("www.")
    if not source_host or not canonical_host:
        return "invalid_canonical_url", False
    if source_host == canonical_host:
        return "same_publisher_host", True
    return "foreign_or_placeholder_host_review_required", False


def verify_source_identity(source_url: str, final_url: str | None, feed_title: str | None, page_title: str | None) -> tuple[bool, str]:
    """Verify the supplied article URL remains on the publisher and identifies the same story."""
    allowed_hosts = {"kathmandupost.com", "gorkhapatraonline.com"}
    source_host = (urlparse(source_url).hostname or "").lower().removeprefix("www.")
    final_host = (urlparse(final_url).hostname or "").lower().removeprefix("www.") if final_url else ""
    if source_host not in allowed_hosts:
        return False, "unrecognised_source_publisher_host"
    if final_host != source_host:
        return False, "final_url_left_source_publisher_host"
    def normalized(value: str | None) -> str:
        return " ".join(re.findall(r"[\w]+", (value or "").casefold(), flags=re.UNICODE))
    expected = [word for word in normalized(feed_title).split() if word not in {"a", "an", "the"}]
    observed = [word for word in normalized(page_title).split() if word not in {"a", "an", "the"}]
    if not expected or not observed:
        return False, "article_title_missing_for_identity_check"
    if expected != observed:
        return False, "feed_and_page_titles_do_not_match"
    return True, "publisher_host_and_article_title_match"


def clean_text(value: str) -> str:
    value = html.unescape(value or "")
    return re.sub(r"\s+", " ", value).strip()


def extraction_summary(results: list[dict], candidate_count: int, truncated: bool) -> dict:
    extracted = sum(x.get("extraction_status") == "extracted" for x in results)
    thin = sum(x.get("extraction_status") == "thin_or_blocked" for x in results)
    failed = sum(x.get("extraction_status") == "failed" for x in results)
    return {
        "candidate_count_today": candidate_count,
        "attempted_count": len(results),
        "extracted_count": extracted,
        "thin_or_blocked_count": thin,
        "failed_count": failed,
        "truncated": truncated,
        "stage_status": "passed_with_review_items" if extracted else "blocked_no_usable_text",
    }


def extract_one(item: dict) -> dict:
    url = item.get("url", "")
    result = {
        "title_from_feed": item.get("title"),
        "source_url": url,
        "final_url": None,
        "canonical_url": None,
        "canonical_url_status": "not_provided",
        "canonical_matches_source_host": None,
        "source_identity_verified": False,
        "source_identity_status": "not_checked",
        "original_article_url": None,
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
        structured = structured_article_data(source)
        result["canonical_url"] = parser.canonical
        if not result["canonical_url"]:
            entity_page = structured.get("mainEntityOfPage")
            result["canonical_url"] = entity_page if isinstance(entity_page, str) else (
                entity_page.get("@id") if isinstance(entity_page, dict) else None
            )
        result["canonical_url_status"], result["canonical_matches_source_host"] = canonical_identity(
            url, result["canonical_url"]
        )
        result["page_title"] = clean_text(" ".join(parser.title_parts)) or parser.meta.get("og:title") or clean_text(str(structured.get("headline") or ""))
        result["description"] = parser.meta.get("description") or parser.meta.get("og:description") or clean_text(str(structured.get("description") or ""))
        result["source_identity_verified"], result["source_identity_status"] = verify_source_identity(
            url, result["final_url"], result["title_from_feed"], result["page_title"]
        )
        if result["source_identity_verified"]:
            result["original_article_url"] = url
        text = clean_text(str(structured.get("articleBody") or "")) or "\n\n".join(parser.blocks)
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
    counts = extraction_summary(results, len(seen), truncated)
    report = {
        "schema_version": 1,
        "stage": "heuristic_article_extraction",
        "run_date_nepal": run_date,
        "created_at_nepal": dt.datetime.now(TZ).isoformat(),
        **counts,
        "not_attempted_due_to_limit": max(0, len(seen) - len(results)),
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
    # Keep the report for diagnosis, but fail the stage when no article text
    # could be extracted. A green workflow must not mean empty extraction.
    return 1 if counts["extracted_count"] == 0 or counts["truncated"] else 0


if __name__ == "__main__":
    sys.exit(main())
