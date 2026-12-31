# Newspaper coverage and publication contract

This document defines what the system may claim, what it must verify, and when it must stop.

## Source scope

### The Kathmandu Post — every day

The collector combines the publisher RSS feed with the homepage, latest page, headlines page, archive page, and the configured primary online news section/subsection listings. RSS is a discovery and cross-check input; it is not treated as the complete newspaper.

The dedicated “As it is” personal-essay archive and Cartoon archive are excluded as separate non-news-format listings. A same-day item from either format is still eligible for discovery if it appears in RSS, the homepage, or another covered listing. These exclusions are recorded in the collection report.

For a listing with a “Load More” control, the collector may close same-day discovery only when:
- article URL dates visible before the control are in non-increasing order (newest first); and
- the oldest visible article date is earlier than the target Nepal-local edition date.

This is a date-boundary inference based on the publisher's chronological listing order. If the ordering is not descending, the visible list does not reach an older-date boundary, or a required page fails, collection is incomplete and downstream stages must stop.

The publisher-linked e-paper is not accessed automatically. The publisher's e-paper terms prohibit automated/non-human access and systematic retrieval without written permission. The repository includes a local-PDF extraction utility for a lawfully obtained copy, but it does not download the e-paper. If a PDF is separately supplied, the editorial stage can extract and reconcile its pages. Without that supplied PDF or written permission for an authorized integration, the edition must describe its coverage as online-listing scope only and must not claim print-edition completeness.

### Gorkhapatra — Wednesdays only

Use only the dedicated Loksewa / लोक सेवा aspirant-preparation section. Keep it as a separate special. Never substitute general Gorkhapatra RSS, general news, or the full print issue.

## Required stage reconciliation

Before editorial analysis or publication, the following sets and counts must reconcile:

1. **Collection:** the configured online listing pages complete; the website discovery register has a non-zero article set; required online sources succeed.
2. **Coverage declaration:** record the exact online listing scope and state that the print e-paper was not audited unless a lawfully obtained PDF was separately supplied and reconciled page by page.
3. **Extraction:** the exact union of same-day article URLs in the RSS and website registers equals the extracted article URL set. No silent caps, truncation, duplicate URLs, missing full text, or unverified source identity.
4. **Link checks:** every extracted original URL is checked; the checked URL set equals the extracted URL set; every link is reachable.
5. **Editorial screening:** the screening register has exactly one row for every extracted URL, with the exact original URL, headline, one allowed decision, and a substantive reason. No candidate may be silently omitted.
6. **Analysis:** summary counts reconcile exactly with the screening decisions. Every selected article is analysed or explicitly pending; publication cannot proceed with pending analysis.
7. **Quality and preview:** all selected analyses pass non-publishing quality checks and the dated private HTML preview exists.
8. **Publication:** the separate publishing workflow independently rechecks coverage, URL and screening reconciliation, link reachability, quality and the approval manifest before deployment.
9. **Archive:** verify the actual deployed edition and calendar URLs. Update and read back the matching Notion archive separately.

## Machine-readable screening decisions

- selected_direct_analysed
- selected_direct_pending_analysis
- selected_supplementary_analysed
- selected_supplementary_pending_analysis
- selected_pending_analysis
- contextual_only
- rejected
- blocked

No fixed article quota is allowed. Relevance is judged against the original Loksewa syllabus, not lexical overlap alone. No syllabus mapping may be forced.

## Editorial and automation boundary

GitHub Actions can collect, extract, deduplicate, check URLs, compare source registers, prepare packets, run tests, render previews, and deploy an approved edition. It does not independently perform human-quality editorial judgement.

The editorial stage uses the scheduled ChatGPT Automation and its available ChatGPT model. No paid OpenAI API key or API credits are assumed. If the automation cannot retrieve today's packet, reaches a usage limit, or cannot complete screening and analysis, the system must report the exact stage and stop. It must not use yesterday's packet or publish a partial edition as complete.

A green source-collection workflow is not an analysed edition. A passed quality check is not publication authorization. A successful deployment is not a verified Notion archive.
