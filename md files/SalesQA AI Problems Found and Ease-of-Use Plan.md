# SalesQA AI: Problems Found and Ease-of-Use Plan

Review of the backend, agent pipeline, RAG layer and UI you shared. Everything marked **Confirmed** was reproduced by running your real code. Everything marked **From code reading** follows directly from the source but was not run. Nothing here was tested against a live LLM, Chroma or Whisper.

**Your test suite:** all 36 backend tests pass once the files missing from the upload (`__init__.py` files and `api/v1/knowledge.py`) are present.

## 1. What is already good

- Scores are computed by deterministic code, never by the LLM.
- Every assessed criterion must quote the transcript verbatim, and unverifiable quotes are downgraded to `insufficient_evidence`.
- A human must approve every audit before it counts in analytics.
- Audits tied to an old transcript revision cannot be approved.
- Audit jobs are idempotent with bounded retries, and transient and permanent errors are handled separately.
- Speaker roles are never invented.

## 2. Confirmed bugs (fix first)

| # | Problem | Where | Effect | Fix |
| --- | --- | --- | --- | --- |
| 1 | A model can return the same criterion twice and skip another, and the audit is accepted | `auditing._validate_payload` only compares the row count | Reproduced: criterion `a` twice, `b` missing gives overall 100%, coverage 100% | Require the returned criterion IDs to equal the scorecard IDs exactly (as a set, no duplicates) |
| 2 | An audit with no score can be approved | `audits.review_audit` never checks `overall_score` | Your screenshot shows approved audit `63080671` with score "—". Analytics counts it in "3 approved audits" but the 89.42% average covers only two | Block approval when the overall score is null |
| 3 | An invalid `regex:` compliance rule crashes the audit after the LLM call is already paid for | `compliance._rule_matches` raises `re.error`; the rule input does not validate patterns | Audit fails, no draft produced | Run `re.compile` when the rule is created, and catch errors at match time |
| 4 | A malformed model response skips the retry | `maximum: null` raises `TypeError`, but the retry loop only catches `ValueError` and `JSONDecodeError` | Job fails with no second attempt | Convert type errors to `ValueError` inside validation, or catch `TypeError` and `KeyError` |
| 5 | Transcript history is labeled off by one | `calls.correct_transcript` increments the revision, then saves the old text under the new number | "Revision history" shows the previous text as the current revision, and the current text is never stored | Save the old text under the pre-increment number |
| 6 | Two endpoints create compliance rules and disagree | `/compliance/rules` (audits.py) versions rules; `/compliance-rules` (admin.py, used by the UI) does not | Duplicate rules pile up, and old versions stay active | Keep one endpoint, with versioning |
| 7 | One-character evidence counts as a verbatim quote | `_valid_evidence_item` has no minimum length | Reproduced: an excerpt of "I" passes | Require a minimum length (for example 4+ words or 20+ characters) |
| 8 | A customer saying the disclosure satisfies the rule | `compliance.evaluate_rules` checks the whole transcript | Reproduced: a disclosure said only by the customer passes | Check only rep segments, and optionally only the first N seconds |
| 9 | Phone numbers like `98765 43210` are not redacted before the text goes to the LLM; any 13+ digit order number is redacted as a "card" | `privacy.py` regexes | Possible PII leak plus false positives | Broaden phone patterns, add a Luhn check for cards |

## 3. Scoring and quality problems (From code reading)

- **Scores can be inflated by exclusions.** The score is points divided by assessed points only. A model can mark hard criteria `not_applicable` or `insufficient_evidence` and reach 100%. Nothing requires a minimum coverage to approve. Your queue already shows a 100% draft.
- **Scorecard rules are defined but never used.** `applicable_to_all_calls`, `required_evidence`, `compliance_critical`, `scoring_guidance`, `positive_behaviors` and `negative_behaviors` exist in the schema. No code outside the schema reads them, so the model can ignore them.
- **Quotes are checked, meaning is not.** A verbatim quote proves the words exist, not that they justify the score. A customer's words can be cited for a rep behavior because speaker roles are not checked.
- **Audio audits are the weakest path.** Diarization is not wired, so every audio speaker is `unknown`. Rep-behavior criteria cannot be judged properly, yet the prompt forbids inferring speakers. A reviewer should assign speakers before an audio audit runs.
- **Compliance only supports "required phrase present anywhere".** There are no prohibited-phrase rules, no position or timing rules, and no speaker rules. Model-suggested flags are tied to required-phrase rules, which is conceptually awkward.
- **Model flags use a stricter text match than criterion evidence.** Curly quotes can silently drop valid flags.
- **Coaching text is unvalidated.** The LLM-written summary and next actions replace deterministic text without any grounding check.
- **The evaluation is too small.** `latest.json` has one synthetic case with provisional labels, score MAE of 1.0 on four comparable criteria, and empty RAG expectations. Retrieval has effectively never been measured.

## 4. RAG and Knowledge Base problems

- **Retrieval only sees the opening of each call.** The embedding model truncates at about 256 tokens, so a "2500-character" transcript query effectively embeds the greeting. Every criterion query also appends the same first 500 characters.
- **No relevance cutoff.** The top matches are always returned and shown as "Approved knowledge sources", even when irrelevant.
- **The lexical half of the blend is near zero** for long queries, because overlap is divided by query length.
- **Old document versions are never superseded.** Version 1.0 and 2.0 of a policy can both be approved and retrieved together.
- **Effective dates cannot be set from the UI.** The backend accepts and enforces `effective_from` and `effective_to`, but the upload form does not send them and the list does not return them.
- **Duplicate uploads are allowed** for the same name and version.
- **No length limits** on `category` (80) and `version` (40); an oversized value would give a database error instead of a clean message.
- **Small things:** a new Chroma client is built on every query; the Chroma URL parser breaks when the URL has no port; chunking flattens paragraphs and headings; the embedding model is English-oriented.

## 5. Reliability and operations

- **Jobs can hang forever.** If a worker dies mid-job, the job stays `processing` and redelivery returns early. There is no `task_time_limit`.
- **Whisper reloads for every call**, is hard-coded to CPU and int8, and auto-detects language. Multilingual or code-switched calls may be mistranscribed.
- **Failures hide the cause.** Your two failed audio calls only say `Transcription failed (ValueError)`. Safe messages such as "exceeds duration limit" or "no speech segments" never reach the UI.
- **Possible truncated JSON.** Output is capped at 6000 tokens, and reasoning models such as `gpt-oss-120b` may use part of that. The code never checks `finish_reason`.
- **Token waste.** Every segment is sent as full JSON, including null fields. A compact `SEG_0001 [customer] text` format would be smaller and cheaper.
- **Rate limits.** Retries wait 2 and 4 seconds, which may be too short for provider rate-limit windows.
- **Startup race.** The worker starts without waiting for database migrations to finish.
- **Gemini edge cases.** A blocked response or a thinking-model reply can produce `KeyError` or truncated text, which is not retried.

## 6. Security and audit trail

- The `.env.example` secret passes validation, so a copied file means forgeable login tokens. Reject known placeholder secrets outside development.
- Reviewer notes are a fixed string ("Reviewed in SalesQA workspace"), so approvals and rejections carry no reason.
- Deleting a call also deletes its review events and compliance flags, which destroys the audit trail.
- Editing a transcript does not mark already-approved audits as stale, so they keep counting in analytics.
- Compliance flag notes are sent in the URL query string, which can end up in logs.
- The audit prompt is one user message with no system role. The "treat as untrusted" instruction is the only defense against prompt injection in transcripts.
- Check your LLM provider's data-use terms for the tier you use, since transcripts leave your system.

## 7. Verification gaps

- Not run: Chroma indexing and retrieval, Whisper transcription, a live LLM audit, and the knowledge endpoints against real services.
- No labeled data exists to measure score accuracy, compliance precision or retrieval quality.
- The two failed audio calls in your Calls screenshot are undiagnosed. Run `docker compose logs worker` and search for "Audio transcription failed".

## 8. Making it easy to use

The rest of this document is about usability. The agent is currently a tool for engineers who understand the pipeline. Most of these changes are small.

### 8.1 Remove the biggest friction first

1. **One-click first run.** Add a "Load sample data" button on a new install that uploads the included sample transcript, approves the five knowledge files and runs one audit. Today a new user must create a scorecard, upload documents, approve each one, upload a call and run an audit before seeing anything.
2. **Run the audit automatically.** After a transcript upload, the app already starts an audit. Do the same for audio once transcription finishes, and show one progress bar from upload to draft.
3. **Tell people what is wrong in plain language.** Replace "Transcription failed (ValueError)" with messages such as "This audio is longer than 60 minutes" or "No speech was found in this file", with a Retry or Replace file button.
4. **Explain every number.** Show coverage next to every score (for example "85% on 6 of 8 criteria") and warn before approving a low-coverage audit.
5. **Pre-flight checks.** A status panel on Overview showing whether the API, worker, Chroma, Redis and LLM key are reachable, with a fix hint for each. Most first-time failures are infrastructure, not user error.

### 8.2 Make the review screen faster

- Show the transcript with the cited evidence highlighted when you click a criterion, and the reverse.
- Keyboard shortcuts: approve, save draft, next flagged item.
- A "Needs attention" queue ordered by risk: compliance flags, low coverage, outdated audits, then the rest.
- Require a short reason on reject and on score changes, and show it in the history.
- Let a reviewer assign speakers on audio calls with a two-click control per segment.

### 8.3 Simplify setup

- Replace the JSON scorecard editor with a form: criterion name, description, points, and what good and bad look like. Keep JSON import for advanced users.
- Add rule templates for compliance: "must say within the first 60 seconds", "must not say", "must be said by the rep".
- Add effective-date fields to the Knowledge Base upload, and show which version is active.
- Add a Settings page "Test connection" for the LLM and Chroma.
- One command start: `docker compose up` followed by an automatic admin creation prompt on first visit, instead of a separate CLI command.

### 8.4 Make results easier to act on

- A one-line summary at the top of every audit: score, coverage, number of flags, and the single most important coaching point.
- Rep-level view: trend, top strengths, top gaps, with the exact quotes.
- Export a single coaching sheet per call for the rep and manager.
- Replace the "5-step workflow" language with a checklist that tracks completion and links directly to the next action.

### 8.5 Make failures recoverable

- A single "Retry" on every failed job, plus an automatic stuck-job reaper that marks jobs failed after a timeout.
- Show queue position and an estimated time for audio transcription.
- Keep partial results: if the compliance step succeeds but coaching fails, still show the audit.

## 9. Suggested order of work

| Phase | Work | Why first |
| --- | --- | --- |
| 1 (about 1 day) | Fix bugs 1 to 4, block null-score approval, validate regex on create | Prevents wrong or crashing audits |
| 2 (about 2 days) | Minimum evidence length, rep-only compliance checks, coverage gate on approval, reviewer reason on reject | Makes scores trustworthy |
| 3 (about 2 days) | Plain-language errors, health panel, load-sample-data button, stuck-job reaper | Makes it usable on day one |
| 4 (about 3 days) | Retrieval fixes: per-criterion queries, relevance cutoff, version superseding, effective-date fields | Makes sources meaningful |
| 5 (ongoing) | Label 30 to 50 real calls, measure score error, compliance precision and retrieval, then tune prompts | Lets you claim accuracy with evidence |

## 10. Questions that change the plan

- Are your real calls only English, or mixed languages? This affects the transcription model and the embedding model.
- Will the audits ever be used for disciplinary decisions? If yes, add stricter audit-trail rules (no deletion, mandatory reasons).
- Who is the main user: QA analysts reviewing many calls a day, or managers checking occasionally? This decides whether to prioritize review speed or summaries.
