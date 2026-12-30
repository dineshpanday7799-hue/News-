#!/usr/bin/env python3
"""Read-only readiness checks for the zero-cost ChatGPT-assisted workflow."""
from __future__ import annotations
import datetime as dt
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Kathmandu")
ROOT = Path(".")
OUT = Path("collection-output")
REQUIRED_FILES = {
    "source_collector": "scripts/collect_sources.py",
    "article_extractor": "scripts/extract_articles.py",
    "article_link_checker": "scripts/check_article_links.py",
    "syllabus_candidate_builder": "scripts/map_syllabus_candidates.py",
    "source_evidence_audit": "scripts/audit_analysis_inputs.py",
    "chatgpt_packet_builder": "scripts/build_chatgpt_packet.py",
    "analysis_prompt": "prompts/article_analysis.md",
    "syllabus_registry": "config/syllabus_topics.json",
    "analysis_contract": "config/analysis_contract.json",
    "reference_edition": "archive/2026-12-29.html",
    "current_edition": "editions/2026-12-30.html",
    "website_entry": "index.html",
    "pages_deployment_workflow": ".github/workflows/deploy-pages.yml",
    "source_collection_workflow": ".github/workflows/newspaper-source-collection.yml",
    "gorkhapatra_epaper_collector": "scripts/collect_gorkhapatra_epaper.py",
}

def main() -> int:
    now = dt.datetime.now(TZ)
    checks = {name: (ROOT / path).is_file() for name, path in REQUIRED_FILES.items()}
    failures = [name for name, passed in checks.items() if not passed]
    status = "failed_local_preflight" if failures else "zero_cost_chatgpt_assisted_mode_ready"
    report = {
        "schema_version": 2,
        "stage": "pipeline_preflight",
        "checked_at_nepal": now.isoformat(),
        "status": status,
        "mode": "zero_cost_chatgpt_assisted",
        "local_checks": checks,
        "local_failures": failures,
        "external_credentials": {
            "paid_openai_api_key_required": False,
            "notion_api_secret_required_in_github": False,
            "note": "ChatGPT-assisted analysis is initiated in ChatGPT; the user's ChatGPT connection is separate from GitHub Actions secrets."
        },
        "safety": {"editions_modified": False, "pages_published": False, "notion_modified": False},
        "next_stage": "Run source collection; inspect the dated ChatGPT packet; screen genuine syllabus relevance; complete analysis and source/legal verification; review the HTML edition; deploy Pages; then archive it in Notion.",
        "limitations": [
            "This checks repository files only, not live publisher reachability.",
            "It does not prove article completeness, syllabus relevance, legal correctness or URL validity.",
            "It does not perform ChatGPT analysis, independent source verification, Notion updates or publication.",
            "The workflow is ChatGPT-assisted and reviewed, not an unattended end-to-end publisher."
        ],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "pipeline-preflight.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# Newspaper pipeline preflight", "", f"**Status:** {status}", "",
        "**Mode:** Zero-cost ChatGPT-assisted production", "",
        "## Repository prerequisites", "", "| Check | Result |", "|---|---|",
    ]
    lines.extend(f"| {name} ({REQUIRED_FILES[name]}) | {'PASS' if passed else 'FAIL'} |" for name, passed in checks.items())
    lines += [
        "", "## External services", "",
        "- Paid OpenAI API key: not required and not used.",
        "- Notion API secret in GitHub Actions: not required for the current connected/manual workflow.",
        "- No analysis, Notion write or publication is attempted by this preflight.", "",
        "This checks repository prerequisites only. It is not a daily edition completion certificate."
    ]
    summary = "\n".join(lines) + "\n"
    (OUT / "preflight-summary.md").write_text(summary, encoding="utf-8")
    step_summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if step_summary:
        with open(step_summary, "a", encoding="utf-8") as handle:
            handle.write(summary)
    print(json.dumps({
        "status": status, "local_failures": failures,
        "paid_openai_api_key_required": False,
        "notion_api_secret_required_in_github": False
    }, ensure_ascii=False, indent=2))
    return 1 if failures else 0

if __name__ == "__main__":
    raise SystemExit(main())
