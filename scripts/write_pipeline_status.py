#!/usr/bin/env python3
"""Create an evidence-based public status record for the newspaper app."""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Kathmandu")
DECISIONS = {
    "selected_direct_analysed", "selected_direct_pending_analysis",
    "selected_supplementary_analysed", "selected_supplementary_pending_analysis",
    "selected_pending_analysis", "contextual_only", "rejected", "blocked",
}


def read_json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def editorial_evidence(date: str, root: Path, discovered: int) -> dict:
    base = root / "analysis-output" / date
    screening = read_json(base / "screening-register.json")
    summary = read_json(base / "analysis-summary.json")
    candidates = screening.get("candidates", [])
    candidate_count = screening.get("candidate_count")
    register_discovered = screening.get("source_coverage", {}).get("same_day_unique_articles_discovered", discovered)
    if not isinstance(register_discovered, int) or register_discovered < 1:
        register_discovered = discovered
    urls = [row.get("original_url") for row in candidates if isinstance(row, dict)]
    decisions = [row.get("decision") for row in candidates if isinstance(row, dict)]
    selected_decisions = sum(value in {
        "selected_direct_analysed", "selected_direct_pending_analysis",
        "selected_supplementary_analysed", "selected_supplementary_pending_analysis",
        "selected_pending_analysis",
    } for value in decisions)
    decision_counts = {key: value for key, value in screening.get("decision_counts", {}).items() if value}
    actual_counts = {value: decisions.count(value) for value in set(decisions)}
    screening_ok = (
        screening.get("edition_date") == date
        and isinstance(candidate_count, int)
        and candidate_count > 0
        and candidate_count == register_discovered
        and len(candidates) == candidate_count
        and len(urls) == candidate_count
        and all(urls)
        and len(set(urls)) == candidate_count
        and all(value in DECISIONS for value in decisions)
        and len(decisions) == candidate_count
        and decision_counts == actual_counts
        and summary.get("edition_date") == date
        and summary.get("screened_count") == candidate_count
        and summary.get("selected_count") == selected_decisions
    )
    selected = summary.get("selected_count", 0)
    analysed = summary.get("analysed_count", 0)
    analysis_files = summary.get("analysis_files", [])
    analysis_ok = (
        screening_ok
        and isinstance(selected, int) and selected > 0
        and analysed == selected
        and summary.get("analysis_pending_count") == 0
        and len(analysis_files) == analysed
        and all((base / name).is_file() for name in analysis_files)
    )

    approval = read_json(root / "publication" / f"{date}-approval.json")
    approval_ok = (
        analysis_ok
        and approval.get("edition_date") == date
        and approval.get("publication_authorized") is True
        and approval.get("editorial_review_status") in {"assistant_editorial_review_passed", "automated_quality_gate_passed"}
        and str(approval.get("quality_run_id", "")).isdigit()
    )
    publication = read_json(root / "publication" / f"{date}-publication-record.json")
    edition_path = root / "editions" / f"{date}-complete.html"
    publication_ok = (
        approval_ok
        and publication.get("edition_date") == date
        and publication.get("main_page") == f"editions/{date}-complete.html"
        and isinstance(publication.get("published_article_count"), int)
        and publication.get("published_article_count") == selected
        and edition_path.is_file()
        and edition_path.stat().st_size > 0
    )
    deployment = read_json(root / "status" / f"{date}-deployment.json")
    notion = read_json(root / "status" / f"{date}-notion.json")
    notion_ok = (
        publication_ok
        and deployment.get("deployment_status") == "success"
        and notion.get("edition_date") == date
        and notion.get("archive_status") == "verified"
        and notion.get("read_back_verified") is True
    )
    deployment_ok = (
        publication_ok
        and deployment.get("edition_date") == date
        and deployment.get("deployment_status") == "success"
        and str(deployment.get("deployment_run_id", "")).isdigit()
        and bool(deployment.get("deployment_url"))
    )
    return {
        "screening_complete": screening_ok,
        "screened_article_count": candidate_count if screening_ok else None,
        "latest_collection_matches_screening": discovered == 0 or candidate_count == discovered,
        "analysis_complete": analysis_ok,
        "analysed_article_count": analysed if analysis_ok else None,
        "quality_check_complete": approval_ok,
        "quality_run_id": approval.get("quality_run_id") if approval_ok else None,
        "publication_authorized": approval_ok,
        "publication_committed": publication_ok,
        "published": deployment_ok,
        "live_deployment_verified": deployment_ok,
        "deployment_run_id": deployment.get("deployment_run_id") if deployment_ok else None,
        "deployment_url": deployment.get("deployment_url") if deployment_ok else None,
        "published_article_count": publication.get("published_article_count") if publication_ok else None,
        "notion_archived": "verified" if notion_ok else "not_reported",
    }


def write_latest_status(payload: str, date: str, status_dir: Path) -> bool:
    """Never let a late older run replace the dashboard's newer edition status."""
    latest_path = status_dir / "latest.json"
    latest = read_json(latest_path)
    incoming = json.loads(payload)
    latest_date = str(latest.get("edition_date") or "")
    incoming_run = str(incoming.get("workflow", {}).get("run_id") or "")
    latest_run = str(latest.get("workflow", {}).get("run_id") or "")
    if latest_date > date:
        return False
    if latest_date == date and latest_run.isdigit() and incoming_run.isdigit() and int(latest_run) > int(incoming_run):
        return False
    latest_path.write_text(payload, encoding="utf-8")
    return True


def create_status(date: str, run_id: str, run_url: str, outcomes: dict[str, str],
                  root: Path = Path(".")) -> dict:
    collection = read_json(root / "collection-output" / f"collection-{date}.json")
    extraction = read_json(root / "collection-output" / f"extraction-{date}.json")
    links = read_json(root / "collection-output" / f"link-check-{date}.json")
    coverage = collection.get("website_discovery_coverage", {})
    pages_attempted = coverage.get("pages_attempted", 0)
    pages_succeeded = coverage.get("pages_succeeded", 0)
    pages_failed = coverage.get("pages_failed", 0)
    discovered = coverage.get("article_count", collection.get("article_count", 0))
    required_steps = ("collection", "link_check", "extraction", "syllabus_candidates",
                      "input_audit", "historical_audit")
    if dt.date.fromisoformat(date).weekday() == 2:
        required_steps = required_steps + ("gorkhapatra_loksewa",)
    failed_steps = [name for name in required_steps if outcomes.get(name) != "success"]
    coverage_complete = coverage.get("coverage_complete_for_declared_online_listing_scope") is True
    source_ok = (
        not failed_steps
        and collection.get("overall_status") == "passed"
        and coverage_complete
        and pages_attempted > 0
        and pages_succeeded == pages_attempted
        and pages_failed == 0
        and extraction.get("truncated") is False
        and extraction.get("candidate_count_today") == extraction.get("extracted_count")
        and links.get("truncated") is False
        and links.get("candidate_count_today") == links.get("checked_count")
        and links.get("checked_count") == extraction.get("candidate_count_today")
        and links.get("unreachable_count", 0) == 0
    )
    if outcomes.get("gorkhapatra_loksewa") == "failure":
        source_ok = False
        failed_steps.append("gorkhapatra_loksewa")

    collection_outcome = outcomes.get("collection", "skipped")
    if collection_outcome == "skipped":
        failure_classification = "collection_not_started"
    elif collection_outcome == "failure":
        failure_classification = "collection_failed"
    elif outcomes.get("gorkhapatra_loksewa") == "failure" or any(outcomes.get(name) != "success" for name in required_steps if name != "collection"):
        failure_classification = "downstream_stage_failed"
    else:
        failure_classification = "none"

    editorial = editorial_evidence(date, root, discovered)
    if editorial["published"]:
        editorial_state = "published"
    elif editorial["publication_committed"]:
        editorial_state = "deployment_verification_pending"
    elif editorial["quality_check_complete"]:
        editorial_state = "awaiting_publication"
    elif editorial["analysis_complete"]:
        editorial_state = "awaiting_quality_review"
    elif editorial["screening_complete"]:
        editorial_state = "analysis_incomplete"
    elif source_ok:
        editorial_state = "awaiting_chatgpt_editorial"
    else:
        editorial_state = "blocked_by_source_collection"

    status = {
        "schema_version": 2,
        "edition_date": date,
        "updated_at_nepal": dt.datetime.now(TZ).isoformat(),
        "workflow": {
            "name": "Newspaper - Daily Source Collection",
            "run_id": str(run_id),
            "run_url": run_url,
            "status": "passed" if source_ok else "blocked",
            "collection_attempted": collection_outcome in {"success", "failure"},
            "failure_classification": failure_classification,
            "step_outcomes": outcomes,
            "failed_or_incomplete_steps": sorted(set(failed_steps)),
        },
        "coverage": {
            "scope": "The Kathmandu Post configured online homepage, latest, archive and primary news-section listing pages",
            "listing_pages_attempted": pages_attempted,
            "listing_pages_succeeded": pages_succeeded,
            "listing_pages_failed": pages_failed,
            "unique_same_day_articles_discovered": discovered,
            "articles_extracted": extraction.get("extracted_count", 0),
            "article_urls_checked": links.get("checked_count", 0),
            "reachable_article_urls": links.get("reachable_count", 0),
            "unreachable_article_urls": links.get("unreachable_count", 0),
            "online_listing_scope_complete": coverage_complete,
            "print_epaper_audited": False,
        },
        "editorial": {
            "status": editorial_state,
            **editorial,
        },
        "limitations": [
            "The Kathmandu Post print e-paper was not audited.",
            "URL reachability does not itself prove article identity or full-text completeness.",
            "Notion archiving is shown only after a separate read-back confirmation is recorded.",
        ],
    }
    return status


def record_deployment(date: str, run_id: str, deployment_url: str,
                      root: Path = Path(".")) -> dict:
    status_path = root / "status" / f"{date}.json"
    status = read_json(status_path)
    if status.get("edition_date") != date:
        raise SystemExit(f"No matching dated status record exists for {date}")

    # Rebuild publication evidence from approved source, screening, analysis,
    # approval and production files. The status record may predate publication.
    approval = read_json(root / "publication" / f"{date}-approval.json")
    workflow = status.get("workflow", {})
    source_run_id = str(approval.get("source_run_id", ""))
    if (
        approval.get("edition_date") != date
        or approval.get("publication_authorized") is not True
        or approval.get("editorial_review_status") not in {
            "assistant_editorial_review_passed", "automated_quality_gate_passed"
        }
        or not str(approval.get("quality_run_id", "")).isdigit()
        or not source_run_id.isdigit()
        or workflow.get("status") != "passed"
        or str(workflow.get("run_id", "")) != source_run_id
    ):
        raise SystemExit("Refusing deployment receipt: source run and publication approval do not match")

    evidence = editorial_evidence(date, root, 0)
    if evidence.get("publication_committed") is not True:
        raise SystemExit("Refusing deployment receipt without validated screening, analysis, approval and production edition evidence")

    marker = {
        "edition_date": date,
        "deployment_status": "success",
        "deployment_run_id": str(run_id),
        "deployment_url": deployment_url,
        "recorded_at_nepal": dt.datetime.now(TZ).isoformat(),
    }
    (root / "status" / f"{date}-deployment.json").write_text(
        json.dumps(marker, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    editorial = status.get("editorial", {})
    editorial.update(evidence)
    editorial.update({
        "status": "published",
        "published": True,
        "live_deployment_verified": True,
        "deployment_run_id": str(run_id),
        "deployment_url": deployment_url,
    })
    status["editorial"] = editorial
    status["updated_at_nepal"] = dt.datetime.now(TZ).isoformat()
    payload = json.dumps(status, ensure_ascii=False, indent=2) + "\n"
    status_path.write_text(payload, encoding="utf-8")
    latest_path = root / "status" / "latest.json"
    latest = read_json(latest_path)
    latest_date = str(latest.get("edition_date") or "")
    latest_deployment_run = str(latest.get("editorial", {}).get("deployment_run_id") or "")
    incoming_deployment_run = str(run_id)
    if latest_date < date or not latest_date:
        latest_path.write_text(payload, encoding="utf-8")
    elif latest_date == date and not (
        latest_deployment_run.isdigit() and incoming_deployment_run.isdigit()
        and int(latest_deployment_run) > int(incoming_deployment_run)
    ):
        latest_path.write_text(payload, encoding="utf-8")
    return marker


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--run-url", required=True)
    parser.add_argument("--outcomes-json", required=True)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--record-deployment", action="store_true")
    parser.add_argument("--deployment-url")
    args = parser.parse_args()
    if args.record_deployment:
        if not args.deployment_url:
            parser.error("--deployment-url is required with --record-deployment")
        result = record_deployment(args.date, args.run_id, args.deployment_url, args.root)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    outcomes = json.loads(args.outcomes_json)
    status = create_status(args.date, args.run_id, args.run_url, outcomes, args.root)
    folder = args.root / "status"
    folder.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(status, ensure_ascii=False, indent=2) + "\n"
    (folder / f"{args.date}.json").write_text(payload, encoding="utf-8")
    write_latest_status(payload, args.date, folder)
    print(json.dumps({
        "edition_date": args.date,
        "source_status": status["workflow"]["status"],
        "discovered": status["coverage"]["unique_same_day_articles_discovered"],
        "extracted": status["coverage"]["articles_extracted"],
        "editorial_status": status["editorial"]["status"],
        "failed_steps": status["workflow"]["failed_or_incomplete_steps"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
