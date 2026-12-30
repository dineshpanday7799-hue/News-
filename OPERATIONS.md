# Zero-cost production operations

This is the supported production route for the Loksewa Daily Newspaper Insight system. It deliberately uses no paid OpenAI API, no API key, and no GitHub secret for Notion.

## What runs automatically

GitHub Actions runs the source-collection workflow daily at 08:05 Nepal time. It runs the repository tests, collects The Kathmandu Post candidates, checks source URLs, extracts article text, creates syllabus-topic discovery candidates, audits source evidence and historical references, and uploads a dated ChatGPT packet.

On Wednesdays only, the separate Gorkhapatra collector runs for the dedicated Loksewa preparation section. It must retain publisher-labelled objective and subjective question material as a separate special. Do not collect or analyse the general Gorkhapatra newspaper or the full print issue for this workflow.

The collection workflow is not an editorial decision-maker. A successful run means the packet was prepared; it does not mean an edition was analysed or published.

## Daily scheduled workflow and fallback

1. GitHub Actions is scheduled to run **Newspaper - Daily Source Collection** at approximately 08:05 Nepal time. It uploads an artifact named `newspaper-source-register-RUN_ID`.
2. ChatGPT's separate **Daily Loksewa Newspaper** automation is scheduled flexibly for approximately 08:30 Nepal time. It is instructed to retrieve that same Nepal-local day's artifact, read the packet and repository instructions, perform the editorial work, and return a visible stage-by-stage run receipt. The task is enabled, but unattended end-to-end success is not yet proven; verify its actual run and result rather than assuming the schedule guarantees completion.
3. If the ChatGPT task does not produce a run receipt, or reports that the artifact/connector is unavailable, use the manual fallback: open the repository's Actions tab, inspect or manually run **Newspaper - Daily Source Collection**, download `newspaper-source-register-RUN_ID`, and attach `chatgpt-packets/YYYY-MM-DD.md` and `chatgpt-packets/YYYY-MM-DD.json` in ChatGPT with `prompts/article_analysis.md` and `prompts/zero_cost_editorial_handoff.md`.
4. Screen every Kathmandu Post candidate. Select only stories with a defensible connection to the original Section Officer syllabus. Do not impose a quota. Reject weak matches and record why.
5. Analyse selected articles one at a time or in small batches. Open the actual original article URL. Verify the article text, date, reporter, names, figures and any claims used. For legal, statistical or institutional claims, seek authoritative primary sources where available. If unavailable, label the gap.
6. On Wednesdays, separately process only the dedicated Gorkhapatra Loksewa objective and subjective material. Preserve Nepali source wording. Verify factual answers; mark disputed or time-sensitive claims. Never mix this special into the Kathmandu Post article list.
7. Produce the edition using the 29 December 2026 published edition as the visual reference and the three cross-subject benchmark copies as editorial-quality references. Reuse presentation patterns, not old facts or prose.
8. Run the repository tests and the non-publishing quality gate against the structured analysis files. Fix every failure. The gate is necessary but not proof of factual accuracy.
9. Render a dated HTML preview, inspect desktop/mobile layout, confirm all 14 section headings, the expanded Section 3, immediate definitions in Section 5, exact syllabus panels in Section 11, and original article links.
10. Only after editorial review, commit the new dated edition and Wednesday special (if applicable). GitHub Pages deploys on changes to edition paths. Wait for the deployment run to succeed and open the live URL.
11. Update the matching Notion date page with the HTML embed, then fetch that page again to confirm it contains the intended embed. Do not overwrite prior editions or alter the calendar dashboard.

## What the user should expect

- The user does not need to keep their phone on during GitHub collection or the scheduled ChatGPT attempt.
- No OpenAI API key or paid API credits are required.
- ChatGPT's own scheduled automation is configured as the editorial trigger. GitHub does not directly invoke the ChatGPT app. A schedule is not proof of successful execution; inspect the run receipt and actual outputs.
- Until several complete unattended runs succeed, retain the manual packet-to-ChatGPT fallback described above.
- Notion archive updates are performed through the connected Notion integration, not a GitHub-stored Notion API secret.
- Never say “published” until the GitHub Pages live URL and the matching Notion embed have both been verified.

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
