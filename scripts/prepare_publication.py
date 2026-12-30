#!/usr/bin/env python3
"""Turn quality-gated private HTML previews into versioned production pages."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


def prepare(main_preview: Path, special_preview: Path, date: str, root: Path) -> dict:
    main = main_preview.read_text(encoding="utf-8")
    special = special_preview.read_text(encoding="utf-8")

    article_count = len(re.findall(r'<article id="a\\d+"', main))
    if article_count < 1:
        raise ValueError("Main preview contains no rendered article cards")
    if "UNPUBLISHED PREVIEW" not in main or "NOT PUBLISHED" not in main:
        raise ValueError("Expected an unpublished preview; refusing an already transformed or unknown file")
    if "यो पनि हेर्नुहोस्" in special or "बाढीमा अमेरिकी नागरिकको खोजी" in special:
        raise ValueError("Gorkhapatra special contains publisher recommendation widgets")
    if "२०. देशभरका सबै भन्सार कार्यालय" not in special:
        raise ValueError("Gorkhapatra objective source appears incomplete: question 20 not found")
    if len(re.findall(r"<tr><td>", special)) < 20:
        raise ValueError("Gorkhapatra objective fact-check table is incomplete")

    main = main.replace(
        '<meta name="robots" content="noindex,nofollow">',
        '<meta name="robots" content="index,follow">',
    )
    main = main.replace(
        f"<title>{date} — Loksewa Daily Preview</title>",
        f"<title>{date} — Loksewa Daily Newspaper Insights</title>",
    )
    main = main.replace("Daily Edition Preview", "Daily Newspaper Insights")
    main = main.replace(
        "Syllabus-first newspaper analysis · Draft for editorial review",
        "Syllabus-first current-affairs analysis · The Kathmandu Post and Wednesday Gorkhapatra Loksewa",
    )
    main = main.replace(
        f"{article_count} ARTICLES · 14-PART ANALYSIS FORMAT · NOT PUBLISHED",
        f"{article_count} ARTICLES · 14-PART ANALYSIS FORMAT",
    )
    main = re.sub(r'<div class="draft">.*?</div>', "", main, flags=re.S)
    main = main.replace(
        "Generated as a private GitHub Actions artifact. This preview is not deployed to GitHub Pages and is not published to Notion.",
        "Published edition. Source links and verification limitations are recorded within each article analysis.",
    )

    special = special.replace(
        '<meta name="robots" content="noindex,nofollow">',
        '<meta name="robots" content="index,follow">',
    )
    special = special.replace(
        "Original Nepali source text preserved. Open each source link to verify the published original.",
        "बुधबारको समर्पित लोकसेवा तयारी सामग्री प्रकाशित। मूल प्रश्नोत्तर र सम्पादकीय तथ्य-जाँच छुट्टाछुट्टै राखिएका छन्।",
    )

    editions_dir = root / "editions"
    specials_dir = root / "specials"
    editions_dir.mkdir(parents=True, exist_ok=True)
    specials_dir.mkdir(parents=True, exist_ok=True)
    main_out = editions_dir / f"{date}-complete.html"
    special_out = specials_dir / f"gorkhapatra-loksewa-{date}.html"
    main_out.write_text(main, encoding="utf-8")
    special_out.write_text(special, encoding="utf-8")

    index = root / "index.html"
    index_text = index.read_text(encoding="utf-8")
    old_link = f'"{date}":"./editions/{date}.html"'
    new_link = f'"{date}":"./editions/{date}-complete.html"'
    if old_link in index_text:
        index_text = index_text.replace(old_link, new_link, 1)
    elif new_link not in index_text:
        raise ValueError(f"Calendar does not contain the expected {date} edition entry")
    index.write_text(index_text, encoding="utf-8")

    record = {
        "schema_version": 1,
        "edition_date": date,
        "published_article_count": article_count,
        "main_page": str(main_out.relative_to(root)),
        "gorkhapatra_special": str(special_out.relative_to(root)),
        "calendar_updated": True,
        "previous_edition_preserved": (editions_dir / f"{date}.html").is_file(),
        "publication_mode": "versioned_static_site_deployment",
        "note": "The previous edition file was not overwritten. Gorkhapatra includes only its dedicated Loksewa objective/subjective material.",
    }
    record_path = root / "publication" / f"{date}-publication-record.json"
    record_path.parent.mkdir(parents=True, exist_ok=True)
    record_path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return record


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", required=True)
    parser.add_argument("--preview", type=Path, required=True)
    parser.add_argument("--special", type=Path, required=True)
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    record = prepare(args.preview, args.special, args.date, args.root)
    print(json.dumps(record, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
