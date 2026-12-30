#!/usr/bin/env python3
"""Read-only readiness checks for the Loksewa newspaper pipeline.

Never prints credential values. This stage does not publish or modify editions.
"""
from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Kathmandu")
ROOT = Path(".")
OUT = Path("collection-output")


def main() -> int:
    now = dt.datetime.now(TZ)
    checks = {
        "source_collector": (ROOT / "scripts/collect_sources.py").is_file(),
        "reference_edition": (ROOT / "archive/2026-12-29.html").is_file(),
        "current_edition": (ROOT / "editions/2026-12-30.html").is_file(),
        "website_entry": (ROOT / "index.html").is_file(),
        "pages_deployment_workflow": (ROOT / ".github/workflows/deploy-pages.yml").is_file(),
    }

    credentials = {
        "OPENAI_API_KEY": bool(os.environ.get("OPENAI_API_KEY", "").strip()),
        "NOTION_API_KEY": bool(os.environ.get("NOTION_API_KEY", "").strip()),
        "NOTION_PARENT_PAGE_ID": bool(os.environ.get("NOTION_PARENT_PAGE_ID", "").strip()),
    }
    missing = [name for name, present in credentials.items() if not present]
    local_failures = [name for name, passed in checks.items() if not passed]

    if local_failures:
        status = "failed_local_preflight"
    elif missing:
        status = "waiting_for_external_credentials"
    else:
        status = "local_preflight_passed_credentials_present"

    report = {
        "schema_version": 1,
        "stage": "pipeline_preflight",
        "checked_at_nepal": now.isoformat(),
        "status": status,
        "local_checks": checks,
        "local_failures": local_failures,
        "credential_presence": credentials,
        "missing_credentials": missing,
        "credential_values_logged": False,
        "safety": {
            "editions_modified": False,
            "pages_published": False,
            "notion_modified": False,
        },
        "next_stage": (
            "AI-assisted article screening and analysis, followed by per-article "
            "source/link checks, syllabus verification, quality gates, and controlled publishing."
        ),
        "limitations": [
            "Presence checks do not prove that credentials are valid or have sufficient permissions.",
            "The ChatGPT subscription does not automatically provide an OpenAI API key or API credits.",
            "A GitHub Actions secret is separate from the Notion connection inside ChatGPT.",
            "No AI analysis or Notion publishing is attempted by this preflight.",
        ],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "pipeline-preflight.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8"
    )

    lines = [
        "# Newspaper pipeline preflight",
        "",
        f"**Status:** {status}",
        "",
        "## Local repository checks",
        "",
        "| Check | Result |",
        "|---|---|",
    ]
    lines.extend(f"| {name} | {'PASS' if passed else 'FAIL'} |" for name, passed in checks.items())
    lines += ["", "## External credential presence", "", "| Credential | Present |", "|---|---|"]
    lines.extend(f"| {name} | {'Yes' if present else 'Not configured'} |" for name, present in credentials.items())
    lines += [
        "",
        "Credential values are never printed or included in the report.",
        "",
        "This is a readiness check only. It does not analyse articles or publish editions.",
    ]
    summary = "\\n".join(lines) + "\\n"
    (OUT / "preflight-summary.md").write_text(summary, encoding="utf-8")
    step_summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if step_summary:
        with open(step_summary, "a", encoding="utf-8") as handle:
            handle.write(summary)

    print(json.dumps({
        "status": status,
        "local_failures": local_failures,
        "missing_credentials": missing,
        "credential_values_logged": False,
    }, indent=2))
    return 1 if local_failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
