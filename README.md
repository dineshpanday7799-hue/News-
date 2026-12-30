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

GitHub Actions automates collection, extraction, source-evidence checks, syllabus-topic discovery, historical comparison and packet preparation. ChatGPT performs the editorial screening and analysis in a deliberate user-initiated session. Publication occurs only after quality review; GitHub Pages and Notion must both be checked after publishing.

A green collection workflow is not a published newspaper edition.
