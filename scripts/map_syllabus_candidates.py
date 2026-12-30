#!/usr/bin/env python3
"""Generate transparent syllabus-topic candidates; never decide relevance.

The registry is copied from the user's Notion Master Syllabus Map. This tool
only ranks lexical overlaps for a human/AI reviewer. A keyword match is not
evidence of a genuine syllabus connection and is never a publication decision.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Kathmandu")
STOP = {
    "the", "and", "for", "with", "from", "that", "this", "into", "over", "under",
    "about", "after", "before", "their", "there", "where", "when", "what", "which",
    "while", "will", "would", "could", "should", "have", "has", "had", "been",
    "being", "were", "was", "are", "is", "its", "not", "but", "than", "then",
    "also", "such", "through", "between", "among", "within", "without", "across",
    "नेपाल", "तथा", "र", "मा", "का", "की", "को", "ले", "बाट", "पछि", "अघि",
    "in", "of", "to", "at", "on", "by", "as", "or", "an", "a", "be", "do",
    "does", "did", "it", "we", "you", "he", "she", "they", "our", "your",
    "his", "her", "them", "who", "why", "how", "all", "any", "each", "both",
    "few", "more", "most", "other", "some", "nor", "so", "too", "very",
    "can", "may", "might", "must", "shall", "is", "are", "was", "were",
    "related", "existing", "provisions", "major", "current", "affairs",
    "importance", "concept", "scope",
    "एक", "यो", "यी", "त्यो", "ती", "गर्ने", "भएको", "गरेको", "सम्बन्धी",
}
def tokens(value: str) -> set[str]:
    """Tokenize Unicode letters, numbers and combining marks (including Devanagari)."""
    found = []
    current = []
    for char in value or "":
        category = unicodedata.category(char)
        if category[0] in {"L", "N", "M"}:
            current.append(char)
        elif current:
            token = "".join(current).casefold()
            if len(token) >= 2 and token not in STOP:
                found.append(token)
            current = []
    if current:
        token = "".join(current).casefold()
        if len(token) >= 2 and token not in STOP:
            found.append(token)
    return set(found)


def build_candidates(article_tokens: set[str], title_tokens: set[str], topics: list[dict]) -> list[dict]:
    """Rank only meaningful lexical overlaps; common syllabus words have low weight."""
    topic_token_sets = [tokens(topic.get("title", "")) for topic in topics]
    frequency = Counter(token for token_set in topic_token_sets for token in token_set)
    candidates = []
    for topic, topic_tokens in zip(topics, topic_token_sets):
        overlap = sorted(article_tokens & topic_tokens)
        title_overlap = sorted(title_tokens & topic_tokens)
        if not overlap:
            continue
        distinctive = [term for term in overlap if frequency[term] <= 3]
        # A single word shared by dozens of syllabus topics is not a useful signal.
        if len(overlap) < 2 and not distinctive:
            continue
        score = sum(1 / frequency[term] for term in overlap)
        score += 1.5 * sum(1 / frequency[term] for term in title_overlap)
        candidates.append({
            "syllabus_code": topic["code"],
            "official_title": topic["title"],
            "paper": topic["paper"],
            "section": topic["section"],
            "matched_terms": overlap,
            "distinctive_terms": distinctive,
            "headline_matched_terms": title_overlap,
            "lexical_score": round(score, 3),
            "review_required": True,
        })
    candidates.sort(key=lambda x: (-x["lexical_score"], x["syllabus_code"]))
    return candidates


def load_articles(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict) and isinstance(data.get("articles"), list):
        return data["articles"]
    if isinstance(data, dict):
        rows = []
        for source in data.get("sources", []):
            for item in source.get("items", []):
                rows.append({
                    **item,
                    "source_name": source.get("name"),
                    "text": item.get("full_text") or item.get("content") or item.get("summary") or "",
                    "extraction_status": "feed_summary_only",
                })
        return rows
    raise ValueError(f"Unsupported input structure: {path}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--registry", type=Path, default=Path("config/syllabus_topics.json"))
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("inputs", nargs="+", type=Path)
    args = parser.parse_args()

    registry = json.loads(args.registry.read_text(encoding="utf-8"))
    topics = registry.get("topics", [])
    if not topics:
        raise ValueError("Syllabus registry has no topics")

    articles = []
    for path in args.inputs:
        if path.exists():
            articles.extend(load_articles(path))
    seen = set()
    unique = []
    for article in articles:
        url = article.get("url") or article.get("source_url")
        if not url or url in seen:
            continue
        seen.add(url)
        unique.append(article)

    results = []
    for article in unique:
        title = article.get("title") or article.get("title_from_feed") or article.get("page_title") or ""
        body = article.get("text") or article.get("summary") or ""
        article_tokens = tokens(title + " " + body)
        title_tokens = tokens(title)
        candidates = build_candidates(article_tokens, title_tokens, topics)
        results.append({
            "headline": title,
            "source": article.get("source_name") or article.get("source"),
            "publication_date": article.get("published_nepal_date") or article.get("published_date_nepali"),
            "article_url": article.get("source_url") or article.get("url"),
            "canonical_url": article.get("canonical_url"),
            "extraction_status": article.get("status") or article.get("extraction_status") or "unknown",
            "text_characters": len(body),
            "candidate_topics": candidates[:12],
            "candidate_count_before_limit": len(candidates),
            "relevance_decision": "NOT_MADE",
            "review_note": "Lexical overlap is only a discovery aid. Reviewer must read the article and reject forced or superficial mappings.",
        })

    report = {
        "schema_version": 1,
        "stage": "syllabus_candidate_discovery_only",
        "created_at_nepal": dt.datetime.now(TZ).isoformat(),
        "registry_source": registry.get("source"),
        "registry_distinct_code_count": registry.get("distinct_code_count"),
        "article_count": len(results),
        "articles": results,
        "limitations": [
            "No article is classified as relevant or irrelevant by this script.",
            "Lexical overlap misses synonyms and can surface false matches.",
            "The article must be read and the proposed syllabus connection justified in plain language.",
            "Candidate topic titles and codes come from the exact Notion-derived registry snapshot.",
            "No article is published or written to Notion by this stage.",
        ],
    }
    output = args.output or Path("collection-output") / f"syllabus-candidates-{dt.datetime.now(TZ).date().isoformat()}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "report": str(output),
        "article_count": len(results),
        "articles_with_candidates": sum(bool(x["candidate_topics"]) for x in results),
        "total_candidate_links": sum(len(x["candidate_topics"]) for x in results),
        "relevance_decisions_made": 0,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    main()
