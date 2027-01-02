#!/usr/bin/env python3
"""Render a private, non-publishing HTML preview from quality-gate-passed analyses."""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path


CSS = """
:root{--ink:#18231f;--muted:#63716b;--green:#155b43;--line:#e2e9e5;--paper:#fff;--bg:#f3f6f4;--soft:#edf5f0}
*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.72 Georgia,serif}
header{background:linear-gradient(135deg,#123e31,#1e6a4c);color:white;padding:42px 22px}
.hero,main,footer{max-width:920px;margin:auto}.kicker{font:700 12px Arial,sans-serif;letter-spacing:.13em;color:var(--green)}
h1{font:700 clamp(32px,6vw,52px)/1.1 Arial,sans-serif;margin:15px 0}
.subtitle{font:16px/1.6 Arial,sans-serif;color:#e1eee7}.meta{font:12px Arial,sans-serif;margin-top:20px}
main{padding:24px 16px}.intro,.toc,article{background:white;border:1px solid var(--line);border-radius:15px;padding:24px;margin-bottom:18px;box-shadow:0 5px 22px #183d2b08}
.intro h2,.toc h2{font:700 21px Arial,sans-serif;margin:0 0 12px}.toc ol{padding-left:24px}.toc li{padding:7px 0;border-bottom:1px solid var(--line)}
.toc a{font:700 15px Arial,sans-serif;color:var(--green);text-decoration:none}
article{padding:clamp(22px,5vw,42px);margin:20px 0;scroll-margin-top:14px}
article h2{font:700 clamp(25px,4vw,34px)/1.2 Arial,sans-serif;margin:10px 0 22px;color:#182d24}
article h3{font:700 18px Arial,sans-serif;color:#274b3a;margin:22px 0 8px}
.section-title{font:700 23px Arial,sans-serif;color:#1d3f31;margin:28px 0 12px}
p{margin:0 0 15px}ul,ol{padding-left:24px;margin:6px 0 18px}li{margin:4px 0}
strong{font-family:Arial,sans-serif}em{color:#42574c}a{color:#176548;text-underline-offset:3px}
blockquote{margin:18px 0;padding:15px 18px;border-left:4px solid #398866;background:var(--soft);border-radius:0 9px 9px 0}.syllabus-callout{border-left-width:5px;background:#eef5f0}.callout{margin:18px 0;padding:15px 18px;border-left:5px solid;border-radius:0 9px 9px 0}.callout.green_bg{background:#edf7ef;border-color:#4b9560}.callout.blue_bg{background:#edf4fb;border-color:#4b80b4}.callout.purple_bg{background:#f3effa;border-color:#8565ad}
table{border-collapse:collapse;width:100%;margin:16px 0 22px;font:14px/1.5 Arial,sans-serif;display:block;overflow-x:auto}
th,td{border:1px solid var(--line);padding:10px 12px;text-align:left;vertical-align:top}th{background:#edf3ef}
.draft{background:#fff4dc;border:1px solid #e6c77e;color:#624b16;padding:14px 18px;border-radius:10px;font:14px/1.5 Arial,sans-serif}
.source-text{white-space:pre-wrap;overflow-wrap:anywhere;background:#fbfcfb;border:1px solid var(--line);border-radius:10px;padding:18px;font:15px/1.85 Georgia,serif}
.back{font:13px Arial,sans-serif;border-top:1px solid var(--line);padding-top:15px;margin-top:25px}
footer{padding:0 18px 45px;color:var(--muted);font:13px/1.6 Arial,sans-serif}
@media(max-width:600px){header{padding:32px 20px}main{padding:20px 10px}article,.toc,.intro{padding:19px}body{font-size:15px}}
@media print{body{background:white}header{background:white;color:#111}main{padding:0}.intro,.toc,article{box-shadow:none;break-inside:avoid}.back{display:none}}
"""


def inline(value: str) -> str:
    value = html.escape(value, quote=False)
    value = re.sub(r"\[(.+?)\]\((https?://[^ )]+)\)", r'<a href="\2" target="_self" rel="noopener noreferrer">\1</a>', value)
    value = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", value)
    value = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", value)
    return value


def format_syllabus_connections(source: str) -> str:
    """Normalize every syllabus mapping into the same three-line green callout."""
    def normalize_plain(block: str) -> str:
        lines = [line.strip() for line in block.strip().splitlines() if line.strip()]
        if len(lines) < 2:
            return block.strip()
        first = re.fullmatch(r"\*\*(.*?)\*\*", lines[0])
        if not first:
            return block.strip()
        first_text = first.group(1).strip()
        paper = ""
        code_title = ""
        relevance_index = 1
        combined = re.match(r"^(.*?)\s+—\s+(P[1-4]-[\d.]+)\s+—\s+(.+)$", first_text)
        if combined:
            paper = combined.group(1).strip()
            code_title = f"{combined.group(2).strip()} — {combined.group(3).strip()}"
        elif len(lines) >= 3:
            second = re.fullmatch(r"\*\*(.*?)\*\*", lines[1])
            if second and re.match(r"^P[1-4]-[\d.]+\s+—\s+.+$", second.group(1).strip()):
                paper = first_text
                code_title = second.group(1).strip()
                relevance_index = 2
        if not paper or not code_title or relevance_index >= len(lines):
            return block.strip()
        relevance = " ".join(lines[relevance_index:]).strip()
        if not re.match(r"^Why relevant:", relevance, flags=re.I):
            return block.strip()
        return (
            '<callout color="green_bg">\n'
            f'**{paper}**\n\n'
            f'**{code_title}**\n\n'
            f'{relevance}\n'
            '</callout>'
        )

    # Keep existing callouts intact while still repairing plain mappings in
    # mixed or partially formatted sections.
    parts = re.split(r'(<callout\b[\s\S]*?</callout>)', source)
    normalized = []
    for index, part in enumerate(parts):
        if index % 2:
            normalized.append(part)
            continue
        blocks = [block for block in re.split(r"\n\s*\n", part) if block.strip()]
        normalized.append("\n\n".join(normalize_plain(block) for block in blocks))
    return "\n\n".join(piece for piece in normalized if piece.strip())




def markdown_to_html(source: str) -> str:
    source = source.replace("</callout>", "\n</callout>\n")
    lines = source.replace("\r\n", "\n").split("\n")
    out = []
    paragraph = []
    list_kind = None
    table_rows = []

    def flush_paragraph():
        if paragraph:
            out.append("<p>" + inline(" ".join(paragraph)) + "</p>")
            paragraph.clear()

    def flush_list():
        nonlocal list_kind
        if list_kind:
            out.append(f"</{list_kind}>")
            list_kind = None

    def flush_table():
        if table_rows:
            cells = []
            for row_index, row in enumerate(table_rows):
                parts = [x.strip() for x in row.strip().strip("|").split("|")]
                if all(re.fullmatch(r":?-{3,}:?", x) for x in parts):
                    continue
                tag = "th" if row_index == 0 else "td"
                cells.append("<tr>" + "".join(f"<{tag}>{inline(x)}</{tag}>" for x in parts) + "</tr>")
            if cells:
                out.append("<table>" + "".join(cells) + "</table>")
            table_rows.clear()

    for raw in lines:
        line = raw.strip()
        if not line:
            flush_paragraph(); flush_list(); flush_table()
            continue
        if line.startswith("|") and line.endswith("|"):
            flush_paragraph(); flush_list()
            table_rows.append(line)
            continue
        flush_table()
        if line.startswith("<callout "):
            flush_paragraph(); flush_list()
            match = re.match(r'<callout\s+color="(green_bg|blue_bg|purple_bg)">', line)
            css_class = f"callout {match.group(1)}" if match else "syllabus-callout"
            out.append(f'<blockquote class="{css_class}">')
            remainder = line.split(">", 1)[1].strip() if ">" in line else ""
            if remainder:
                out.append("<p>" + inline(remainder) + "</p>")
        elif line == "</callout>":
            flush_paragraph(); flush_list()
            out.append("</blockquote>")
        elif line.startswith("### "):
            flush_paragraph(); flush_list()
            out.append("<h3>" + inline(line[4:]) + "</h3>")
        elif line.startswith("## "):
            flush_paragraph(); flush_list()
            out.append("<h3>" + inline(line[3:]) + "</h3>")
        elif line.startswith("> "):
            flush_paragraph(); flush_list()
            out.append("<blockquote>" + inline(line[2:]) + "</blockquote>")
        elif re.match(r"^[-*]\s+", line):
            flush_paragraph()
            if list_kind != "ul":
                flush_list(); out.append("<ul>"); list_kind = "ul"
            out.append("<li>" + inline(re.sub(r"^[-*]\s+", "", line)) + "</li>")
        elif re.match(r"^\d+[.)]\s+", line):
            flush_paragraph()
            if list_kind != "ol":
                flush_list(); out.append("<ol>"); list_kind = "ol"
            out.append("<li>" + inline(re.sub(r"^\d+[.)]\s+", "", line)) + "</li>")
        else:
            flush_list()
            paragraph.append(line)
    flush_paragraph(); flush_list(); flush_table()
    return "\n".join(out)


def render(folder: Path, gorkha_source_path: Path | None = None, historical_path: Path | None = None, gorkha_special_url: str | None = None) -> tuple[str, int, list[str]]:
    gate_path = folder / "quality-gate.json"
    if not gate_path.is_file():
        raise ValueError("quality-gate.json is missing; refusing to render preview")
    gate = json.loads(gate_path.read_text(encoding="utf-8"))
    passed = [x for x in gate.get("results", []) if x.get("status") == "passed_nonpublishing_quality_checks"]
    failed = [x.get("file", "unknown") for x in gate.get("results", []) if x.get("status") != "passed_nonpublishing_quality_checks"]
    if not passed:
        raise ValueError("No article passed the automated quality gate; no preview generated")

    docs = [json.loads(Path(x["file"]).read_text(encoding="utf-8")) for x in passed]
    date = folder.name
    nav = []
    articles = []
    for index, doc in enumerate(docs, 1):
        article = doc["article"]
        anchor = f"a{index}"
        headline = article["headline"]
        nav.append(f'<li><a href="#{anchor}">{html.escape(headline)}</a></li>')
        body = [
            f'<article id="{anchor}"><div class="kicker">ARTICLE {index:02d} · {html.escape(article["publisher"].upper())}</div>',
            f'<h2>{html.escape(headline)}</h2>',
            f'<p><strong>Published:</strong> {html.escape(str(article.get("publication_date") or "Date not supplied"))}<br>',
            f'<strong>Original article:</strong> <a href="{html.escape(article["original_url"], quote=True)}" target="_self" rel="noopener noreferrer">Open verified source</a></p>',
        ]
        for section in doc["sections"]:
            body.append(f'<h2 class="section-title">{section["number"]}. {html.escape(section["title"])}</h2>')
            body.append(markdown_to_html(format_syllabus_connections(section["content"]) if section["number"] == 11 else section["content"]))
        body.append('<p class="back"><a href="#contents">Back to contents ↑</a></p></article>')
        articles.append("".join(body))

    excluded_note = f"<p>Automated quality gate excluded {len(failed)} analysis file(s). They are listed in the accompanying quality-gate report.</p>" if failed else ""
    historical_appendix = ""
    if historical_path and historical_path.is_file():
        history_report = json.loads(historical_path.read_text(encoding="utf-8"))
        history_items = []
        for comparison in history_report.get("current_article_comparisons", []):
            headline = html.escape(comparison.get("current_headline") or "Untitled current article")
            candidates = comparison.get("closest_historical_references", [])
            rows = []
            for item in candidates:
                edition = html.escape(str(item.get("edition") or "Unknown edition"))
                old_title = html.escape(item.get("article_title") or "Untitled historical article")
                file_name = html.escape(item.get("source_file") or "")
                score = f"text overlap {item.get('text_overlap', 0):.2f} · title similarity {item.get('title_similarity', 0):.2f}"
                headings = html.escape(" → ".join(x.get("text", "") for x in item.get("heading_sequence", [])))
                rows.append(f'<li><strong>{edition} — {old_title}</strong><br><span>{html.escape(score)}</span><br><small>{file_name}</small><br><small>{headings}</small></li>')
            if not rows:
                rows.append("<li>No historical article reference was found.</li>")
            history_items.append(
                f'<section class="intro"><h3>{headline}</h3>'
                f'<p>Compared against {comparison.get("historical_articles_compared", 0)} historical articles. Similarity is only a shortlist, not proof of factual continuity.</p>'
                f'<ol>{"".join(rows)}</ol></section>'
            )
        if history_items:
            historical_appendix = (
                '<section class="intro"><div class="kicker">EDITORIAL REFERENCE AUDIT</div>'
                '<h2>Historical Edition Comparison</h2>'
                '<p>Every current article was compared against all archived and published edition articles available in this repository. Use matches for presentation patterns only; never reuse historical facts.</p>'
                + "".join(history_items) + '</section>'
            )

    special_link = (
        f'<section class="intro"><div class="kicker">WEDNESDAY SPECIAL</div>'
        f'<h2>Gorkhapatra Loksewa Preparation</h2>'
        f'<p>The dedicated Wednesday Loksewa objective and subjective material is published separately. '
        f'<a href="{html.escape(gorkha_special_url, quote=True)}">Open the Gorkhapatra Loksewa special →</a></p></section>'
        if gorkha_special_url else ""
    )

    html_doc = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>{html.escape(date)} — Loksewa Daily Preview</title>
<style>{CSS}</style></head><body>
<header><div class="hero"><div class="kicker" style="color:#d8eee2">LOKSEWA · DAILY NEWSPAPER INTELLIGENCE</div>
<h1>{html.escape(date)}<br>Daily Edition Preview</h1>
<div class="subtitle">Syllabus-first newspaper analysis · Draft for editorial review</div>
<div class="meta">{len(docs)} ARTICLES · 14-PART ANALYSIS FORMAT · NOT PUBLISHED</div></div></header>
<main><section class="intro"><div class="draft"><strong>UNPUBLISHED PREVIEW.</strong> Automated checks do not prove factual accuracy, completeness, legal correctness or historical-format compliance. Human review and explicit publication approval are still required.</div>
<h2>How to use this preview</h2><p>Open the original article from each verified source link. Check facts, chronology, legal provisions, syllabus connections and the previous editions before approving publication.</p>{excluded_note}</section>
<nav class="toc" id="contents"><h2>Contents · {len(docs)} articles</h2><ol>{"".join(nav)}</ol></nav>
{special_link}
{"".join(articles)}{historical_appendix}</main><footer>Generated as a private GitHub Actions artifact. This preview is not deployed to GitHub Pages and is not published to Notion.</footer>
</body></html>"""
    return html_doc, len(docs), failed


def strip_gorkhapatra_page_furniture(source_text: str) -> str:
    """Keep the article body; discard site furniture and recommendation widgets."""
    markers = ("\n\nयो पनि हेर्नुहोस्", "\n\nताजा समाचार", "\n\nताजा", "\n\nलोकप्रिय")
    positions = [source_text.find(marker) for marker in markers if source_text.find(marker) >= 0]
    if positions:
        source_text = source_text[:min(positions)]
    # The article extractor may include the website's share/font toolbar before
    # the first numbered Loksewa question. The page heading already identifies
    # the source article, so begin at the actual question text.
    first_question = re.search(r"(?m)^१[.)।]?\s*", source_text)
    if first_question:
        source_text = source_text[first_question.start():]
    return source_text.strip()


def render_gorkhapatra_special(
    source_path: Path,
    output_path: Path,
    evidence_dir: Path | None = None,
) -> int:
    report = json.loads(source_path.read_text(encoding="utf-8"))
    exam_items = [
        item for item in report.get("articles", [])
        if any(kind in (item.get("material_type") or "").casefold() for kind in ("objective", "subjective"))
    ]
    if not exam_items:
        return 0
    sections = []
    for index, item in enumerate(exam_items, 1):
        title = html.escape(item.get("title") or item.get("page_title") or "Gorkhapatra Loksewa material")
        url = html.escape(item.get("url") or "", quote=True)
        issue_date = html.escape(item.get("published_date_nepali") or "")
        source_text = html.escape(strip_gorkhapatra_page_furniture(item.get("text") or ""))
        material_type = html.escape(item.get("material_type") or "Loksewa material")
        sections.append(
            f'<section class="intro"><div class="kicker">{material_type.upper()}</div>'
            f'<h2>{index}. {title}</h2>'
            f'<p><strong>Issue date:</strong> {issue_date} · '
            f'<a href="{url}" target="_self" rel="noopener noreferrer">Original Gorkhapatra page</a></p>'
            f'<pre class="source-text">{source_text}</pre></section>'
        )

    audit_sections = []
    if evidence_dir:
        date_key = source_path.stem.replace("gorkhapatra-loksewa-", "")
        objective_path = evidence_dir / "gorkhapatra-objective-verification.json"
        subjective_path = evidence_dir / "gorkhapatra-subjective-verification.json"
        if objective_path.is_file():
            audit = json.loads(objective_path.read_text(encoding="utf-8"))
            rows = []
            for item in audit.get("items", []):
                rows.append(
                    "<tr><td>" + html.escape(str(item.get("question_number", ""))) +
                    "</td><td>" + html.escape(item.get("publisher_answer", "")) +
                    "</td><td>" + html.escape(item.get("verification_status", "")) +
                    "</td><td>" + html.escape(item.get("editorial_note", "")) + "</td></tr>"
                )
            audit_sections.append(
                '<section class="intro"><div class="kicker">FACT-CHECKING NOTES</div>'
                '<h2>वस्तुगत प्रश्न — तथ्य जाँच</h2>'
                '<p>मूल प्रश्न तथा उत्तर यथावत् राखिएका छन्। तलका टिप्पणीले पुष्टि, सुधार वा थप जाँच आवश्यक पर्ने बुँदा छुट्याउँछन्। '
                '<a href="../source-evidence/' + date_key + '/gorkhapatra-objective-verification.json">पूरा २० प्रश्नको स्रोतसहितको जाँच सूची</a></p>'
                '<div class="audit-table"><table><thead><tr><th>प्रश्न</th><th>प्रकाशित उत्तर</th><th>जाँच स्थिति</th><th>सम्पादकीय टिप्पणी</th></tr></thead><tbody>'
                + "".join(rows) + '</tbody></table></div></section>'
            )
        if subjective_path.is_file():
            audit = json.loads(subjective_path.read_text(encoding="utf-8"))
            facts = "".join(
                "<li>" + html.escape(item.get("claim", "")) + "</li>"
                for item in audit.get("verification", {}).get("verified_facts", [])
            )
            caveats = "".join(
                "<li>" + html.escape(item) + "</li>"
                for item in audit.get("verification", {}).get("editorial_caveats", [])
            )
            audit_sections.append(
                '<section class="intro"><div class="kicker">SOURCE CHECK</div>'
                '<h2>विषयगत सामग्री — स्रोत जाँच</h2>'
                '<p>चुरे क्षेत्रसम्बन्धी पहिलो प्रश्नका मुख्य भौगोलिक तथ्य आधिकारिक स्रोतबाट जाँचिएका छन्। अन्य प्रश्नहरूको मूल पाठ जस्ताको तस्तै राखिएको छ; यो जाँचलाई ती सबै उत्तरको प्रमाणीकरण नमान्नुहोस्।</p>'
                '<h3>पुष्टि गरिएका मुख्य तथ्य</h3><ul>' + facts + '</ul>'
                '<h3>ध्यान दिनुपर्ने कुरा</h3><ul>' + caveats + '</ul>'
                '<p><a href="../source-evidence/' + date_key + '/gorkhapatra-subjective-verification.json">पूरा स्रोत जाँच सूची</a></p></section>'
            )

    nepali_date = html.escape(report.get("issue_date_anchor_nepali") or exam_items[0].get("published_date_nepali") or "")
    document = f"""<!doctype html>
<html lang="ne"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>{nepali_date} — गोरखापत्र लोकसेवा विशेष</title>
<style>
:root{{--ink:#18231f;--muted:#63716b;--green:#155b43;--line:#e2e9e5;--bg:#f3f6f4;--soft:#edf5f0}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.72 Georgia,serif}}
header{{background:linear-gradient(135deg,#123e31,#1e6a4c);color:white;padding:42px 22px}}
.hero,main,footer{{max-width:920px;margin:auto}}h1{{font:700 clamp(30px,5vw,48px)/1.12 Arial,sans-serif;margin:14px 0}}
.kicker{{font:700 12px Arial,sans-serif;letter-spacing:.13em;color:#d8eee2}}.subtitle{{font:16px/1.6 Arial,sans-serif;color:#e1eee7}}
main{{padding:24px 16px}}.intro{{background:white;border:1px solid var(--line);border-radius:15px;padding:clamp(20px,4vw,32px);margin:0 0 18px;box-shadow:0 5px 22px #183d2b08}}
h2{{font:700 22px Arial,sans-serif;color:#1d3f31;margin:0 0 12px}}h3{{font:700 17px Arial,sans-serif;color:#274b3a;margin:20px 0 8px}}p{{margin:0 0 14px}}a{{color:#176548;text-underline-offset:3px;font-weight:700}}
.source-text{{white-space:pre-wrap;overflow-wrap:anywhere;background:#fbfcfb;border:1px solid var(--line);border-radius:10px;padding:18px;font:15px/1.85 Georgia,serif}}
.audit-table{{overflow-x:auto}}table{{width:100%;border-collapse:collapse;font:13px/1.55 Arial,sans-serif}}th,td{{border:1px solid var(--line);padding:9px;vertical-align:top;text-align:left}}th{{background:var(--soft)}}ul{{padding-left:22px}}li{{margin:5px 0}}
footer{{padding:0 18px 40px;color:var(--muted);font:13px Arial,sans-serif}}
@media(max-width:600px){{header{{padding:30px 18px}}main{{padding:18px 10px}}.audit-table table{{min-width:760px}}}}
</style></head><body>
<header><div class="hero"><div class="kicker">GORKHAPATRA · WEDNESDAY · LOKSEWA PREPARATION</div>
<h1>गोरखापत्र लोकसेवा विशेष</h1><div class="subtitle">{nepali_date}</div></div></header>
<main><section class="intro"><p>यस पृष्ठमा गोरखापत्रको बुधबार प्रकाशित समर्पित लोकसेवा तयारी सामग्री मात्र समावेश छ—वस्तुगत तथा विषयगत प्रश्नोत्तर। सामान्य समाचार, सिफारिस गरिएका समाचार र पूरा छापा संस्करण समावेश छैनन्।</p></section>
{"".join(sections)}{"".join(audit_sections)}</main><footer>मूल नेपाली प्रश्नोत्तर सुरक्षित राखिएको छ। सम्पादकीय तथ्य-जाँचका टिप्पणी मूल सामग्रीबाट छुट्टै देखाइएको छ।</footer>
</body></html>"""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(document, encoding="utf-8")
    return len(exam_items)


def main() -> int:
    if len(sys.argv) not in {2, 3, 4}:
        print("Usage: render_edition_preview.py analysis-output/YYYY-MM-DD [gorkhapatra-loksewa.json|-] [historical-reference-audit.json]", file=sys.stderr)
        return 2
    folder = Path(sys.argv[1])
    gorkha_path = Path(sys.argv[2]) if len(sys.argv) >= 3 and sys.argv[2] != "-" else None
    historical_path = Path(sys.argv[3]) if len(sys.argv) == 4 and sys.argv[3] != "-" else None
    document, count, failed = render(folder, gorkha_path, historical_path, f"../specials/gorkhapatra-loksewa-{folder.name}.html" if gorkha_path else None)
    output = Path("preview-output") / f"{folder.name}.html"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(document, encoding="utf-8")
    special_count = 0
    special_output = None
    if gorkha_path and gorkha_path.is_file():
        special_output = Path("preview-output") / "specials" / f"gorkhapatra-loksewa-{folder.name}.html"
        special_count = render_gorkhapatra_special(gorkha_path, special_output, Path("source-evidence") / folder.name)
        if special_count == 0:
            special_output = None
    print(json.dumps({
        "preview": str(output),
        "included_articles": count,
        "excluded_files": len(failed),
        "gorkhapatra_special_material_count": special_count,
        "gorkhapatra_special_preview": str(special_output) if special_output else None,
        "published": False,
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
