# Editorial AI runtime: reliability decision

## Current supported design

- GitHub Actions performs source discovery, article extraction, URL reachability checks, source-evidence auditing, duplicate checks, historical comparisons and packet creation.
- The scheduled ChatGPT task is the editorial engine. It screens the complete candidate set against the original Loksewa syllabus, performs the 14-section analysis, verifies claims against primary sources, requests quality checks, previews, publishes and archives in Notion.
- GitHub Actions cannot invoke a user's ChatGPT subscription or scheduled-task runtime as an API. A ChatGPT subscription is not an API credential.
- No paid API, API key, credit balance, or automatic spend is authorized for this project.

## Reliability improvements now implemented

1. The ChatGPT editorial automation now runs in a fresh chat for each occurrence. The previous existing-chat automation has been disabled to avoid carrying a very long conversation thread into each daily run.
2. The editorial target was moved to approximately 09:00 Asia/Kathmandu, after the 08:05 source collector, to reduce the chance of checking for the artifact before collection finishes.
3. The automation prompt requires a visible stage-by-stage receipt and explicitly prohibits substituting yesterday's artifact or silently treating a blocked run as complete.
4. The source workflow writes `status/YYYY-MM-DD.json` and `status/latest.json` with aggregate counts and stage state only. It dispatches the Pages deployment so the Android app can display collection readiness.
5. The app distinguishes source collection from editorial analysis and publication. It shows a pending or blocked state rather than inventing an edition. It opens the current Nepal-local calendar month automatically.
6. The manual recovery path remains available from the exact GitHub Actions run link shown in the app status panel.

These improvements prevent silent status ambiguity and reduce avoidable scheduling races. They do not override ChatGPT platform usage limits or guarantee that a scheduled task will start.

## External free-model options evaluated

### Google Gemini Developer API free tier

Google's current pricing page says selected free-tier models have free input/output tokens, but explicitly says free-tier content is used to improve Google's products. Its additional terms say human reviewers may read and process inputs and outputs, and state that the API/AI Studio services are for professional or business use, not consumer use. This personal Loksewa study workflow should not be switched to that service without a separate terms review and explicit user approval.

References:
- https://ai.google.dev/gemini-api/docs/pricing
- https://aistudio.google.com/docs/terms

### OpenRouter free models

OpenRouter currently documents a 50-request-per-day limit for free-tier users who have not purchased credits, and says free models are rate-limited and usually not suitable for production use. Model/provider availability and provider data policies can vary. It is therefore not a dependable production replacement for the ChatGPT editorial process.

References:
- https://openrouter.ai/pricing
- https://openrouter.ai/docs/faq
- https://openrouter.ai/docs/api_reference/limits

## Non-negotiable safeguards

- Never silently switch to a paid provider or attach billing.
- Never send the user's syllabus or editorial packet to another AI provider without explicit consent.
- Never publish model output merely because generation succeeded. The complete screening, source verification, analysis schema, quality gate and human editorial review remain mandatory.
- If the scheduled ChatGPT task does not start, the app must show that editorial work is pending. The remaining no-cost recovery is to open the source run and continue from its dated packet in ChatGPT.
- Do not claim unattended end-to-end reliability until multiple consecutive daily runs have completed through publication and Notion read-back.
