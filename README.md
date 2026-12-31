# Loksewa Newspaper Insight

Syllabus-first daily newspaper analysis for Loksewa preparation.

## Production route

The system uses a zero-cost, ChatGPT-assisted workflow. No paid OpenAI API key or API credits are required.

- Daily: collect and screen The Kathmandu Post.
- Wednesdays only: collect only the dedicated Gorkhapatra Loksewa preparation section, as a separate special. Do not use the full newspaper or general-news stories.
- Editorial standard: `prompts/article_analysis.md` (14 sections, expanded Section 3, immediate term definitions, exact syllabus mapping).
- Zero-cost handoff: `prompts/zero_cost_editorial_handoff.md`.
- Operating instructions: `OPERATIONS.md`.

## Automation boundary

GitHub Actions automates collection, extraction, source-evidence checks, syllabus-topic discovery, historical comparison and packet preparation. A separately scheduled ChatGPT Automation is configured to retrieve that day's packet and perform editorial screening and analysis without a user-initiated chat. Its output is committed to the dated analysis folder; a quality-request manifest triggers repository tests, URL rechecks, the quality gate and preview generation. A separate approval manifest triggers controlled publication, which deploys GitHub Pages in the same run. The scheduled ChatGPT stage's unattended success is not yet proven; every stage must be checked. Notion archiving is verified separately.

A green collection workflow is not a published newspaper edition. A scheduled ChatGPT task is not proof that an edition was analysed or published.


## Coverage and publication contract

- See [NEWSPAPER_COVERAGE_CONTRACT.md](docs/NEWSPAPER_COVERAGE_CONTRACT.md) for the exact source scope, pagination boundary rule, collection-to-extraction reconciliation, link-check gate, screening register contract and automation limitations.
- Publication must fail closed when any required page, candidate, original URL, full-text extraction, screening decision or count reconciliation is missing.


## Daily production status

The Android app calendar displays a live daily production-status panel. GitHub Actions publishes the date, source-stage state and aggregate counts; it does not expose article text or private editorial packets. Screening and analysis are confirmed against the dated register and analysis files, quality review against the dated approval, publication against the publication record and HTML, and live publication against a post-deployment receipt. The current-day calendar badge remains “Update pending” until the latest source candidate set has been reconciled and a successful Pages deployment is recorded. The publishing workflow rejects an approval if a newer successful same-day source run has superseded it. Notion archiving is reported only after a separate read-back receipt. The calendar opens the current Nepal-local month automatically.
