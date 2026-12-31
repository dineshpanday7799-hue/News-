#!/usr/bin/env python3
"""Fetch and text-extract the official Kathmandu Post e-paper for a Nepal-local date.

This is a coverage cross-check, not an automatic editorial decision. The full
page text is preserved in the report so the editorial stage can reconcile
print headlines with the online article register.
"""
from __future__ import annotations
import argparse, datetime as dt, json, shutil, subprocess, tempfile, urllib.error, urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = "https://epaper.ekantipur.com/kathmandupost/download/"
UA = "LoksewaNewspaperEpaperAudit/1.0 (+https://github.com/dineshpanday7799-hue/News-)"

def audit(date: str) -> dict:
    url = BASE + date
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36", "Accept": "application/pdf,text/html,application/xhtml+xml,*/*", "Accept-Language": "en-US,en;q=0.9", "Referer": "https://epaper.ekantipur.com/kathmandupost", "Origin": "https://epaper.ekantipur.com"})
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            data = response.read(50_000_001)
            final_url = response.geturl()
            content_type = response.headers.get("Content-Type", "")
            status = response.status
        if len(data) > 50_000_000:
            raise ValueError("e-paper download exceeded 50 MB safety limit")
        if not data.startswith(b"%PDF-"):
            raise ValueError(f"official endpoint did not return a PDF (content-type={content_type!r}, final_url={final_url})")
        if not shutil.which("pdfinfo") or not shutil.which("pdftotext"):
            raise RuntimeError("Poppler pdfinfo/pdftotext utilities are unavailable")
        with tempfile.TemporaryDirectory() as temp:
            pdf = Path(temp) / "kathmandu-post.pdf"
            txt = Path(temp) / "kathmandu-post.txt"
            pdf.write_bytes(data)
            info = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True, timeout=30, check=True).stdout
            subprocess.run(["pdftotext", "-layout", str(pdf), str(txt)], capture_output=True, text=True, timeout=60, check=True)
            text = txt.read_text(encoding="utf-8", errors="replace")
        pages = None
        for line in info.splitlines():
            if line.lower().startswith("pages:"):
                try: pages = int(line.split(":", 1)[1].strip())
                except ValueError: pass
        if not text.strip() or not pages:
            raise ValueError("PDF returned but page count or extractable text is missing")
        page_texts = [part.strip() for part in text.split(chr(12))]
        while page_texts and not page_texts[-1]:
            page_texts.pop()
        labelled_text = (chr(10) + chr(10)).join(
            f"========== PRINT PAGE {index} ==========" + (chr(10) + page if page else chr(10) + "[No extractable text on this page]")
            for index, page in enumerate(page_texts, 1)
        )
        return {"date_nepal": date, "publisher": "The Kathmandu Post", "status": "extracted",
                "source_url": url, "final_url": final_url, "http_status": status,
                "content_type": content_type, "pdf_bytes": len(data), "page_count": pages,
                "text_char_count": len(text), "extracted_page_text_count": len(page_texts), "page_texts": page_texts, "full_text": labelled_text,
                "headline_reconciliation": "required_manual_editorial_cross_check",
                "note": "All page text is supplied to the editorial stage. Do not claim print coverage complete until every print headline/story has been reconciled against the online register."}
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        return {"date_nepal": date, "publisher": "The Kathmandu Post", "status": "unavailable_or_unextractable",
                "source_url": url, "error": f"{type(exc).__name__}: {exc}",
                "headline_reconciliation": "blocked", "full_text": ""}

def main() -> int:
    p=argparse.ArgumentParser()
    p.add_argument("--date", default=dt.datetime.now(ZoneInfo("Asia/Kathmandu")).date().isoformat())
    p.add_argument("--output", type=Path, default=Path("collection-output"))
    a=p.parse_args()
    report=audit(a.date)
    a.output.mkdir(parents=True, exist_ok=True)
    target=a.output / f"kathmandu-post-epaper-{a.date}.json"
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + chr(10), encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k != "full_text"}, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "extracted" else 1

if __name__ == "__main__":
    raise SystemExit(main())
