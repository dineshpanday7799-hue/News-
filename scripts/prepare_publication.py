#!/usr/bin/env python3
"""Turn quality-gated private HTML previews into versioned production pages."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


def prepare(main_preview: Path, special_preview: Path | None, date: str, root: Path) -> dict:
    main = main_preview.read_text(encoding="utf-8")
    special = special_preview.read_text(encoding="utf-8") if special_preview and special_preview.is_file() else None

    article_count = len(re.findall(r'<article id="a\d+"', main))
    if article_count < 1:
        raise ValueError("Main preview contains no rendered article cards")
    if "UNPUBLISHED PREVIEW" not in main or "NOT PUBLISHED" not in main:
        raise ValueError("Expected an unpublished preview; refusing an already transformed or unknown file")

    if special is not None:
        if "यो पनि हेर्नुहोस्" in special or "बाढीमा अमेरिकी नागरिकको खोजी" in special:
            raise ValueError("Gorkhapatra special contains publisher recommendation widgets")
        if "GORKHAPATRA OBJECTIVE" not in special and "वस्तुगत प्रश्न" not in special:
            raise ValueError("Gorkhapatra objective source material is missing")
        if "GORKHAPATRA SUBJECTIVE" not in special and "विषयगत सामग्री" not in special:
            raise ValueError("Gorkhapatra subjective source material is missing")
        if "FACT-CHECKING NOTES" not in special or "<table>" not in special:
            raise ValueError("Gorkhapatra objective fact-check table is missing")
        if len(re.findall(r"<tr><td>", special)) < 1:
            raise ValueError("Gorkhapatra objective fact-check table has no question rows")
        if 'class="source-text"' not in special:
            raise ValueError("Gorkhapatra original Nepali source text is missing")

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

    editions_dir = root / "editions"
    specials_dir = root / "specials"
    editions_dir.mkdir(parents=True, exist_ok=True)
    specials_dir.mkdir(parents=True, exist_ok=True)
    main_out = editions_dir / f"{date}-complete.html"
    main_out.write_text(main, encoding="utf-8")

    special_out = None
    if special is not None:
        special = special.replace(
            '<meta name="robots" content="noindex,nofollow">',
            '<meta name="robots" content="index,follow">',
        )
        special = special.replace(
            "Original Nepali source text preserved. Open each source link to verify the published original.",
            "बुधबारको समर्पित लोकसेवा तयारी सामग्री प्रकाशित। मूल प्रश्नोत्तर र सम्पादकीय तथ्य-जाँच छुट्टाछुट्टै राखिएका छन्।",
        )
        special_out = specials_dir / f"gorkhapatra-loksewa-{date}.html"
        special_out.write_text(special, encoding="utf-8")

    index = root / "index.html"
    index_text = index.read_text(encoding="utf-8")
    key = f'"{date}"'
    new_link = f'"{date}":"./editions/{date}-complete.html"'
    if key in index_text:
        index_text, replacements = re.subn(
            rf'"{re.escape(date)}"\s*:\s*"[^"]+"', new_link, index_text, count=1
        )
        if replacements != 1:
            raise ValueError(f"Calendar entry for {date} exists but could not be updated")
    else:
        match = re.search(r'(const\s+editions\s*=\s*\{)(.*?)(\};)', index_text, flags=re.S)
        if not match:
            raise ValueError("Could not locate the calendar editions registry")
        body = match.group(2).rstrip()
        separator = "," if body.strip() and not body.rstrip().endswith(",") else ""
        index_text = index_text[:match.start()] + match.group(1) + body + separator + "\n  " + new_link + "\n" + match.group(3) + index_text[match.end():]
    index.write_text(index_text, encoding="utf-8")

    record = {
        "schema_version": 1,
        "edition_date": date,
        "published_article_count": article_count,
        "main_page": str(main_out.relative_to(root)),
        "gorkhapatra_special": str(special_out.relative_to(root)) if special_out else None,
        "calendar_updated": True,
        "previous_edition_preserved": any(\n            path.name.endswith("-complete.html") and path.stem[:10] < date\n            for path in editions_dir.iterdir() if path.is_file()\n        ),
        "publication_mode": "versioned_static_site_deployment",
        "note": "Previous editions are preserved. A Gorkhapatra special is included only when a verified Wednesday Loksewa special preview is supplied.",
    }
    record_path = root / "publication" / f"{date}-publication-record.json"
    record_path.parent.mkdir(parents=True, exist_ok=True)
    record_path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return record


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", required=True)
    parser.add_argument("--preview", type=Path, required=True)
    parser.add_argument("--special", type=Path)
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    record = prepare(args.preview, args.special, args.date, args.root)
    print(json.dumps(record, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
