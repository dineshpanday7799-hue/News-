# Zero-cost production operations

This is the supported production route for the Loksewa Daily Newspaper Insight system. It deliberately uses no paid OpenAI API, no API key, and no GitHub secret for Notion.

## What runs automatically

GitHub Actions runs the source-collection workflow daily at 08:05 Nepal time. It runs the repository tests, collects The Kathmandu Post candidates, checks source URLs, extracts article text, creates syllabus-topic discovery candidates, audits source evidence and historical references, and uploads a dated ChatGPT packet.

On Wednesdays only, the separate Gorkhapatra collector runs for the dedicated Loksewa preparation section. It must retain publisher-labelled objective and subjective question material as a separate special. Do not collect or analyse the general Gorkhapatra newspaper or the full print issue for this workflow.

The collection workflow is not an editorial decision-maker. A successful run means the packet was prepared; it does not mean an edition was analysed or published.

## Daily scheduled workflow and fallback

1. GitHub Actions is scheduled to run **Newspaper - Daily Source Collection** at approximately 08:05 Nepal time. It uploads an artifact named `newspaper-source-register-RUN_ID`, then writes a public-safe `status/latest.json` containing only stage state and aggregate counts and dispatches the Pages deployment. The Android app calendar reads this status panel; it never exposes article text or the private packet.
2. ChatGPT's separate **Daily Loksewa Newspaper** automation is scheduled flexibly for approximately 09:00 Nepal time. It is instructed to retrieve that same Nepal-local day's artifact, read the packet and repository instructions, perform the editorial work, and return a visible stage-by-stage run receipt. The task is enabled, but unattended end-to-end success is not yet proven; verify its actual run and result rather than assuming the schedule guarantees completion.
3. If the ChatGPT task does not produce a run receipt, the app will continue to show **Source collection complete — editorial analysis pending** (or a blocked status) rather than pretending an edition exists. The status panel links to the exact GitHub run. For manual recovery, open that run, download `newspaper-source-register-RUN_ID`, and attach `chatgpt-packets/YYYY-MM-DD.md` and `chatgpt-packets/YYYY-MM-DD.json` in ChatGPT with `prompts/article_analysis.md` and `prompts/zero_cost_editorial_handoff.md`.
4. Screen every Kathmandu Post candidate. Select only stories with a defensible connection to the original Section Officer syllabus. Do not impose a quota. Reject weak matches and record why.
5. Analyse selected articles one at a time or in small batches. Open the actual original article URL. Verify the article text, date, reporter, names, figures and any claims used. For legal, statistical or institutional claims, seek authoritative primary sources where available. If unavailable, label the gap.
6. On Wednesdays, separately process only the dedicated Gorkhapatra Loksewa objective and subjective material. Preserve Nepali source wording. Verify factual answers; mark disputed or time-sensitive claims. Never mix this special into the Kathmandu Post article list.
7. Produce the edition using the 29 December 2026 published edition as the visual reference and the three cross-subject benchmark copies as editorial-quality references. Reuse presentation patterns, not old facts or prose.
8. Commit all dated source inputs and selected article JSON analyses under `analysis-output/YYYY-MM-DD/`, together with `analysis-summary.json`, `screening-register.json`, today's collection/extraction JSON, the historical audit, and any Wednesday Gorkhapatra JSON and source-evidence files. Do not commit PDFs or the full print newspaper.
9. As the final commit in that batch, create `quality-requests/YYYY-MM-DD.json`. This single manifest triggers **Newspaper - Editorial Quality and Preview**. That workflow runs repository tests, rechecks original article URL reachability, runs the non-publishing quality gate, renders the dated HTML preview, and uploads `newspaper-editorial-quality-RUN_ID`. Inspect the workflow run and its artifact; fix any failure before proceeding.
10. Inspect the preview on desktop/mobile. Confirm all 14 section headings, expanded Section 3, immediate definitions in Section 5, exact syllabus panels in Section 11, original article links, and the separate Wednesday special when applicable.
11. Only after the source and editorial review passes, create `publication/YYYY-MM-DD-approval.json` with the exact successful quality workflow run ID, `publication_authorized: true`, and `editorial_review_status: assistant_editorial_review_passed`. Commit that approval file. It triggers **Newspaper - Publish Approved Edition**, which validates the approval and quality artifact, creates the versioned edition, updates only that calendar date, and deploys GitHub Pages in the same workflow run. Verify the live edition and calendar URLs.
12. Update the matching Notion date page with the HTML embed, then fetch that page again to confirm it contains the intended embed. Do not overwrite prior editions or alter the calendar dashboard.

## What the user should expect

- The user does not need to keep their phone on during GitHub collection or the scheduled ChatGPT attempt.
- No OpenAI API key or paid API credits are required.
- ChatGPT's own scheduled automation is configured as the editorial trigger. GitHub does not directly invoke the ChatGPT app. A schedule is not proof of successful execution; inspect the run receipt and actual outputs.
- The quality workflow is triggered by a dated quality-request manifest; the publishing workflow is triggered by a separate date-specific approval file. Publishing now deploys GitHub Pages in the same workflow run, rather than relying on a second push-triggered workflow.
- Until several complete unattended runs succeed, retain the manual packet-to-ChatGPT fallback described above. The public app status is a delivery fallback and does not perform editorial analysis itself.
- Notion archive updates are performed through the connected Notion integration, not a GitHub-stored Notion API secret.
- The phone app is the primary publication destination. Mark an edition **Published** once the GitHub Pages deployment, live edition URL, and app calendar entry are verified. Notion is only a secondary study archive: its failure, delay, or unavailable connector must never block or downgrade a successfully published app edition. Report Notion archive status separately as archived, pending, or blocked.

## Stage labels

Use these labels consistently:

- **Collected:** source candidates retrieved.
- **Extracted:** article text retrieved by the parser; still subject to source comparison.
- **Screened:** editorial relevance decision made against the official syllabus.
- **Analysed:** selected article has all 14 sections.
- **Quality checked:** automated checks passed and a human source/accuracy review is complete.
- **Previewed:** rendered HTML visually inspected.
- **Published:** GitHub Pages deployment and live URL verified.
- **Archived:** matching Notion embed read back and verified.

A stage never implies that a later stage is complete.


## Turning ChatGPT output into a checked preview

Save each article's machine-readable JSON response as a separate file in `analysis-output/YYYY-MM-DD/`. Use the exact contract in `config/analysis_contract.json`; the full prompt is in `prompts/article_analysis.md`. Do not put the screening register or Gorkhapatra question text in the Kathmandu Post article-analysis folder.

From the repository root, run:

```bash
python3 -m unittest discover -s tests -v
python3 scripts/quality_gate.py analysis-output/YYYY-MM-DD
python3 scripts/render_edition_preview.py analysis-output/YYYY-MM-DD collection-output/gorkhapatra-loksewa-YYYY-MM-DD.json collection-output/historical-reference-audit.json
python3 scripts/publication_readiness.py analysis-output/YYYY-MM-DD --gorkhapatra collection-output/gorkhapatra-loksewa-YYYY-MM-DD.json --historical collection-output/historical-reference-audit.json --preview preview-output/YYYY-MM-DD.html
```

The renderer creates an unpublished Kathmandu Post preview and, when the Wednesday source file contains objective/subjective material, a separate Gorkhapatra Loksewa special preview. Inspect both before any publication step. A failed quality gate means stop and fix the analysis; do not bypass it.

The repository's existing published edition is the design reference. Benchmark files are editorial examples, not published replacements. Keep historical files untouched.
