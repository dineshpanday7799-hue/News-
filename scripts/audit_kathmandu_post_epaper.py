#!/usr/bin/env python3
"""Extract a user-supplied, lawfully obtained Kathmandu Post e-paper PDF.

The publisher's e-paper terms restrict automated/non-human access and systematic
retrieval without permission. This script therefore never downloads the e-paper.
"""
from __future__ import annotations
import argparse, datetime as dt, json, shutil, subprocess, tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

def audit(date: str, pdf_path: Path | None) -> dict:
    source_url = f"https://epaper.ekantipur.com/kathmandupost/download/{date}"
    if pdf_path is None:
        return {"date_nepal": date, "publisher": "The Kathmandu Post",
                "status": "manual_access_required", "source_url": source_url,
                "headline_reconciliation": "blocked",
                "note": "No automated request was made. Supply a lawfully obtained e-paper PDF or obtain written publisher permission for automated access.",
                "full_text": ""}
    if not pdf_path.is_file():
        return {"date_nepal": date, "publisher": "The Kathmandu Post",
                "status": "pdf_not_found", "source_url": source_url,
                "headline_reconciliation": "blocked", "full_text": "",
                "error": f"PDF file not found: {pdf_path}"}
    data = pdf_path.read_bytes()
    if not data.startswith(b"%PDF-"):
        return {"date_nepal": date, "publisher": "The Kathmandu Post",
                "status": "invalid_pdf", "source_url": source_url,
                "headline_reconciliation": "blocked", "full_text": "",
                "error": "Supplied file is not a valid PDF"}
    if len(data) > 100_000_000:
        return {"date_nepal": date, "publisher": "The Kathmandu Post",
                "status": "pdf_too_large", "source_url": source_url,
                "headline_reconciliation": "blocked", "full_text": "",
                "error": "PDF exceeds the 100 MB safety limit"}
    if not shutil.which("pdfinfo") or not shutil.which("pdftotext"):
        return {"date_nepal": date, "publisher": "The Kathmandu Post",
                "status": "pdf_tools_unavailable", "source_url": source_url,
                "headline_reconciliation": "blocked", "full_text": "",
                "error": "Install Poppler pdfinfo/pdftotext utilities"}
    with tempfile.TemporaryDirectory() as temp:
        pdf = Path(temp) / "kathmandu-post.pdf"
        txt = Path(temp) / "kathmandu-post.txt"
        pdf.write_bytes(data)
        info = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True, timeout=30, check=True).stdout
        subprocess.run(["pdftotext", "-layout", str(pdf), str(txt)], capture_output=True, text=True, timeout=60, check=True)
        text = txt.read_text(encoding="utf-8", errors="replace")
    page_count = next((int(line.split(":",1)[1].strip()) for line in info.splitlines() if line.lower().startswith("pages:")), 0)
    if not text.strip() or not page_count:
        return {"date_nepal": date, "publisher": "The Kathmandu Post",
                "status": "pdf_text_extraction_failed", "source_url": source_url,
                "headline_reconciliation": "blocked", "full_text": "",
                "error": "PDF returned but page count or extractable text is missing"}
    page_texts = [part.strip() for part in text.split(chr(12))]
    while page_texts and not page_texts[-1]:
        page_texts.pop()
    labelled_text = (chr(10) + chr(10)).join(
        f"========== PRINT PAGE {index} ==========" + (chr(10) + page if page else chr(10) + "[No extractable text on this page]")
        for index, page in enumerate(page_texts, 1)
    )
    return {"date_nepal": date, "publisher": "The Kathmandu Post",
            "status": "extracted", "source_url": source_url,
            "pdf_filename": pdf_path.name, "pdf_bytes": len(data),
            "page_count": page_count, "extracted_page_text_count": len(page_texts),
            "page_texts": page_texts, "full_text": labelled_text,
            "headline_reconciliation": "required_manual_editorial_cross_check",
            "note": "Extraction is not reconciliation. Every page headline/story must be checked against the online candidate register."}

def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--date", default=dt.datetime.now(ZoneInfo("Asia/Kathmandu")).date().isoformat())
    p.add_argument("--pdf", type=Path, help="Lawfully obtained local Kathmandu Post e-paper PDF")
    p.add_argument("--output", type=Path, default=Path("collection-output"))
    a = p.parse_args()
    report = audit(a.date, a.pdf)
    a.output.mkdir(parents=True, exist_ok=True)
    target = a.output / f"kathmandu-post-epaper-{a.date}.json"
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + chr(10), encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k not in {"full_text","page_texts"}}, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "extracted" else 1

if __name__ == "__main__":
    raise SystemExit(main())
