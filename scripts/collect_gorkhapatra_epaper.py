#!/usr/bin/env python3
"""Download and extract the latest Wednesday Gorkhapatra print e-paper."""
from __future__ import annotations
import datetime as dt
import json
import re
import sys
import urllib.request
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlparse
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Kathmandu")
LISTING = "https://epaper.gorkhapatraonline.com/single/gorkhapatra"
UA = "LoksewaGorkhapatraEpaperCollector/1.0 (+https://github.com/dineshpanday7799-hue/News-)"
MAX_HTML = 3_000_000
MAX_PDF = 35_000_000

class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.current = None
    def handle_starttag(self, tag, attrs):
        if tag.lower() == "a":
            href = dict(attrs).get("href", "")
            if href:
                self.current = {"href": href, "parts": []}
    def handle_data(self, data):
        if self.current is not None:
            value = re.sub(r"\s+", " ", data).strip()
            if value:
                self.current["parts"].append(value)
    def handle_endtag(self, tag):
        if tag.lower() == "a" and self.current is not None:
            self.current["label"] = " ".join(self.current["parts"])
            self.links.append(self.current)
            self.current = None

def fetch(url: str, accept: str, limit: int):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
    with urllib.request.urlopen(req, timeout=30) as response:
        data = response.read(limit + 1)
        if len(data) > limit:
            raise ValueError("Response exceeded configured size limit")
        return data, response.status, response.geturl(), response.headers.get("Content-Type", "")

def find_latest_issue(page: str) -> dict:
    parser = LinkParser()
    parser.feed(page)
    links = []
    for item in parser.links:
        url = urljoin(LISTING, item["href"])
        parsed = urlparse(url)
        if parsed.hostname == "epaper.gorkhapatraonline.com" and "/pdf/" in parsed.path:
            links.append({"url": url, "label": item.get("label", "")})
    if not links:
        raise ValueError("No dated PDF issue link found on official Gorkhapatra e-paper listing")
    latest = links[0]
    if "बुधवार" not in latest["label"]:
        raise ValueError("Newest listed issue is not Wednesday; refusing to fall back to an older issue")
    match = re.search(r"([०-९0-9]{4}\s+(?:बैशाख|वैशाख|जेठ|असार|साउन|श्रावण|भदौ|भाद्र|असोज|आश्विन|कात्तिक|कार्तिक|मङ्सिर|मंसिर|पुस|पौष|पुष|माघ|फागुन|फाल्गुन|चैत|चैत्र)\s+[०-९0-9]{1,2}\s+बुधवार)", latest["label"])
    if not match:
        raise ValueError("Newest Wednesday issue link has no complete readable Bikram Sambat date")
    return {"issue_date_nepali": match.group(1), "pdf_url": latest["url"], "listing_label": latest["label"]}

def resolve_pdf_download_url(viewer_url: str) -> str:
    """Use the direct PDF path in the viewer's file= parameter when present."""
    query = parse_qs(urlparse(viewer_url).query)
    file_path = query.get("file", [None])[0]
    if file_path and file_path.lower().endswith(".pdf"):
        return urljoin(LISTING, file_path)
    return viewer_url

def classify_text_layer(text: str) -> tuple[str, float, int]:
    """Reject legacy-font output that looks non-Devanagari despite a large text layer."""
    letters = [char for char in text if char.isalpha()]
    devanagari = [char for char in letters if 0x0900 <= ord(char) <= 0x097f]
    ratio = len(devanagari) / max(1, len(letters))
    if len(text.strip()) < 1000:
        return "image_only_or_thin_text_requires_manual_review", ratio, len(text)
    if ratio < 0.20:
        return "legacy_font_encoding_unreadable_requires_manual_review", ratio, len(text)
    return "extracted", ratio, len(text)


def extract_pdf(pdf: bytes):
    try:
        from pypdf import PdfReader
    except ImportError:
        return 0, [], "pypdf_unavailable", 0.0, 0
    reader = PdfReader(BytesIO(pdf))
    raw_pages = [page.extract_text() or "" for page in reader.pages]
    raw_text = "\n\n".join(f"--- Page {i + 1} ---\n{value}" for i, value in enumerate(raw_pages))
    status, ratio, char_count = classify_text_layer(raw_text)
    pages = raw_pages if status == "extracted" else []
    return len(reader.pages), pages, status, ratio, char_count


def main() -> int:
    now = dt.datetime.now(TZ)
    date = now.date().isoformat()
    out = Path("collection-output")
    out.mkdir(parents=True, exist_ok=True)
    report = {
        "schema_version": 1, "stage": "gorkhapatra_wednesday_print_epaper",
        "run_date_nepal": date, "checked_at_nepal": now.isoformat(),
        "listing_url": LISTING, "status": "not_scheduled",
        "issue_date_nepali": None, "pdf_url": None, "pdf_path": None,
        "page_count": 0, "text": "", "page_texts": [],
        "extraction_status": "not_run", "warnings": [], "published": False,
    }
    if now.weekday() != 2:
        report["note"] = "The printed Gorkhapatra e-paper is collected on Wednesdays only."
    else:
        try:
            page, listing_status, listing_final, _ = fetch(LISTING, "text/html,application/xhtml+xml", MAX_HTML)
            issue = find_latest_issue(page.decode("utf-8", errors="replace"))
            report.update(issue)
            report["listing_http_status"] = listing_status
            report["listing_final_url"] = listing_final
            download_url = resolve_pdf_download_url(issue["pdf_url"])
            report["pdf_download_url"] = download_url
            pdf, pdf_status, pdf_final, pdf_type = fetch(download_url, "application/pdf,*/*", MAX_PDF)
            if not pdf.startswith(b"%PDF"):
                raise ValueError(f"Downloaded file is not a PDF (content type {pdf_type})")
            pdf_path = out / f"gorkhapatra-epaper-{date}.pdf"
            pdf_path.write_bytes(pdf)
            page_count, page_texts, extraction_status, devanagari_ratio, raw_text_characters = extract_pdf(pdf)
            report.update({
                "status": "downloaded", "pdf_http_status": pdf_status,
                "pdf_final_url": pdf_final, "pdf_content_type": pdf_type,
                "pdf_bytes": len(pdf), "pdf_path": str(pdf_path),
                "page_count": page_count, "page_texts": page_texts,
                "text": "\n\n".join(f"--- Page {i + 1} ---\n{value}" for i, value in enumerate(page_texts)),
                "extraction_status": extraction_status,
                "devanagari_character_ratio": round(devanagari_ratio, 4),
                "raw_text_layer_character_count": raw_text_characters,
            })
            if extraction_status == "legacy_font_encoding_unreadable_requires_manual_review":
                report["warnings"].append("The PDF contains a large text layer, but its legacy font encoding is not readable Nepali Unicode. The text was withheld from the ChatGPT packet; use the preserved original PDF for visual review or OCR.")
            elif extraction_status != "extracted":
                report["warnings"].append("PDF downloaded, but its searchable text is thin or unavailable. The original PDF is preserved for manual page review/OCR.")
        except Exception as exc:
            report["status"] = "failed"
            report["extraction_status"] = "failed"
            report["warnings"].append(f"{type(exc).__name__}: {exc}")
    (out / f"gorkhapatra-epaper-{date}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("status", "issue_date_nepali", "page_count", "extraction_status", "pdf_path", "warnings")}, ensure_ascii=False, indent=2))
    return 1 if now.weekday() == 2 and report["status"] != "downloaded" else 0

if __name__ == "__main__":
    sys.exit(main())
