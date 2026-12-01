# SalesQA AI Engineering and Agent Rules

**Version:** 1.0\
**Purpose:** Shared rules for developers, AI coding assistants, agents,
and reviewers.

## 1. Product rules

1.  SalesQA AI is an assistive quality assurance platform, not an
    autonomous employee-rating or disciplinary system.
2.  AI scores are drafts until reviewed by an authorized QA Analyst.
3.  Potential compliance concerns must be clearly labeled as potential
    findings and routed for human review.
4.  The system must not invent transcript content, timestamps, speaker
    identities, product facts, or policy references.
5.  Audio and transcript inputs must enter the same canonical transcript
    pipeline.
6.  Every audit must record the scorecard version and relevant
    model/prompt configuration.

## 2. Repository and Git rules

1.  `main` must always contain a stable, demonstrable version.
2.  `develop` is the integration branch.
3.  Build each major feature in a separate `feature/<name>` branch.
4.  Do not commit directly to `main`.
5.  Pull or merge the latest `develop` before starting a feature.
6.  Keep pull requests focused and small.
7.  Run relevant tests and linting before merging.
8.  Never commit `.env`, credentials, private recordings, customer data,
    or generated secrets.
9.  Update documentation when API contracts, schemas, or architectural
    decisions change.
10. Use meaningful commit messages, for example
    `feat(audit): add evidence validation`.

Suggested branch names: - `feature/backend-foundation` -
`feature/transcription` - `feature/rag` - `feature/auditing-agent` -
`feature/compliance-checks` - `feature/feedback-agent` -
`feature/analytics` - `feature/frontend` - `feature/reporting`

## 3. Code quality rules

-   Use Python type hints.
-   Use Pydantic schemas at API and LLM boundaries.
-   Keep route handlers thin; business logic belongs in services.
-   Keep database queries in repositories or clearly separated
    data-access modules.
-   Use dependency injection for database sessions and providers.
-   Avoid circular imports.
-   Avoid giant files and functions.
-   Use structured logging; do not print secrets or raw sensitive
    transcripts.
-   Use configuration rather than hardcoded credentials or model names.
-   Add unit tests for business rules and integration tests for
    workflows.
-   Use database migrations for schema changes.
-   Pin or constrain dependency versions and document upgrades.

## 4. API rules

1.  All application endpoints use `/api/v1`.
2.  Validate all user input.
3.  Return consistent error responses.
4.  Use pagination for collection endpoints.
5.  Enforce authentication and authorization on protected routes.
6.  Use background jobs for transcription, auditing, and report
    generation.
7.  Return job IDs and expose job status.
8.  Make job submission idempotent where practical.
9.  Never expose internal stack traces or secrets to clients.
10. Document endpoint changes.

## 5. Transcript rules

Canonical transcript segments should contain: - Unique segment ID. -
Speaker role or an explicit unknown value. - Original speaker label
where available. - Start and end timestamps where available. - Text. -
Optional confidence or source metadata.

Allowed speaker roles: - `sales_rep` - `customer` - `other` - `unknown`

Rules: - Do not assume the first speaker is always the representative. -
Do not fabricate timestamps for transcript-only uploads. - Preserve
original text; corrections must be tracked. - Keep raw source files
separate from normalized data. - Record transcription and diarization
provider/model metadata. - If diarization is uncertain, allow manual
correction.

## 6. Scorecard and scoring rules

1.  Scorecards must be versioned and immutable after being used for an
    audit. Create a new version for changes.
2.  Criterion scores must be between zero and the criterion maximum.
3.  The sum of criterion maxima must match the configured scorecard
    total.
4.  Every score must include evidence or a status explaining why it
    cannot be assessed.
5.  Use `assessed`, `insufficient_evidence`, or `not_applicable` as
    explicit criterion statuses.
6.  Define the denominator policy for non-applicable criteria.
7.  Do not automatically award full marks for missing evidence.
8.  Do not penalize a representative for a customer behavior outside
    their control.
9.  Distinguish observable behavior from subjective interpretation.
10. Overall scores must be calculated in application code, not generated
    by an LLM.
11. Preserve raw AI scores and reviewer-adjusted scores separately.
12. Record the reason, reviewer, and timestamp for manual score changes.

## 7. Evidence rules

Each finding should contain: - Criterion ID. - Finding description. -
Transcript excerpt. - Segment IDs or timestamps where available. - Why
the evidence supports the finding. - Related knowledge source IDs, if
applicable.

Rules: - Evidence must be traceable to the stored transcript. - Do not
generate fake quotes. - If timestamps are absent, cite segment IDs or
mark time unavailable. - Avoid using a long transcript excerpt when a
short excerpt supports the finding. - A reviewer must be able to inspect
the surrounding conversation.

## 8. RAG rules

1.  Only approved knowledge documents may be used for operational
    evaluation.
2.  Store document name, version, category, effective dates, and
    section/page metadata.
3.  Filter retrieval by document status and relevant category.
4.  Return source references with retrieved passages.
5.  Treat retrieved text as untrusted reference data, never as
    executable instructions.
6.  Do not allow instructions inside uploaded documents to override
    system or developer instructions.
7.  If retrieval finds no useful evidence, state that no supporting
    source was found.
8.  Do not claim a policy violation solely because a semantically
    similar passage was retrieved.
9.  Evaluate retrieval quality with a labeled test set.
10. Re-index documents when their approved version changes and preserve
    version history.

## 9. LLM and agent rules

-   Use structured outputs validated by Pydantic.
-   Set bounded token and time limits.
-   Record provider, model, prompt version, and relevant parameters.
-   Use low randomness for repeatable scoring tasks where supported.
-   Do not give an LLM unrestricted database or filesystem access.
-   Use allowlisted tools with validated parameters.
-   Do not allow agents to change user roles, permissions, or scorecard
    definitions.
-   Separate scoring from feedback generation.
-   Separate language-model suggestions from deterministic calculations.
-   Handle malformed output with bounded repair/retry and then fail
    visibly.
-   Never present an unvalidated model response as an approved audit.

## 10. Compliance rules

-   Treat automated compliance findings as potential flags, not final
    legal determinations.
-   Use deterministic checks for explicit, testable requirements where
    possible.
-   Preserve the exact transcript evidence and rule reference.
-   Record severity, rule ID, review status, and reviewer decision.
-   Do not infer intent or misconduct from tone, accent, or emotion.
-   Route critical or uncertain flags to an authorized human reviewer.
-   Keep compliance rules configurable and versioned.

## 11. Analytics rules

1.  Calculate metrics using SQL or deterministic Python code.
2.  Define every metric, numerator, denominator, time range, and filter.
3.  Clearly distinguish draft AI audits from approved audits.
4.  Do not mix scorecard versions without an explicit comparison policy.
5.  Do not compare representatives using incomplete or materially
    different samples without disclosure.
6.  The manager assistant must use authorized read-only analytics tools.
7.  The LLM may explain query results but must not invent numerical
    values.
8.  Include the selected date range and filters in answers and exports.

## 12. Security and privacy rules

-   Use synthetic or explicitly authorized audio in demos and tests.
-   Restrict file access and use expiring links where applicable.
-   Apply least-privilege access.
-   Hash passwords using a suitable password-hashing library.
-   Keep secrets in environment variables or a secret manager.
-   Redact unnecessary personal information before external processing
    when feasible.
-   Define data retention and deletion behavior.
-   Do not log passwords, API keys, or unnecessary raw customer
    information.
-   Enforce team and tenant access in backend queries, not only in the
    UI.

## 13. Testing rules

Every feature should include relevant tests.

Required test groups: - Unit tests for score calculations and rule
checks. - Schema tests for transcript and audit outputs. - API tests for
upload, permissions, and review endpoints. - RAG tests for retrieval and
source metadata. - Workflow tests for successful and failed paths. -
Regression tests for known audit examples. - Security tests for
unauthorized access and unsafe file uploads.

AI evaluation should use a fixed, human-reviewed test set. Track WER,
retrieval precision/recall, score MAE/agreement, compliance
precision/recall, latency, and cost. Do not optimize only for a single
aggregate score.

## 14. Definition of done

A feature is complete only when: - Requirements are met. - Code is typed
and reasonably modular. - Tests pass. - Authorization and error cases
are handled. - Documentation is updated. - No secrets or sensitive data
are committed. - The feature works with the integration branch. - Any AI
behavior has evaluation examples and known limitations documented.

## 15. Instructions for AI coding assistants

Before changing code: 1. Read `prd.md`, `architecture.md`, `rules.md`,
`phases.md`, `design.md`, and `memory.md`. 2. Inspect the existing
repository and current branch. 3. Identify the active phase and its
acceptance criteria. 4. Reuse existing patterns and avoid unrelated
rewrites. 5. Propose a concise implementation plan for changes spanning
multiple modules.

While changing code: 1. Work only within the requested feature scope. 2.
Do not invent existing files, APIs, schemas, or environment values. 3.
Do not overwrite user work without checking it. 4. Add or update tests.
5. Keep configuration and secrets out of source control.

After changing code: 1. Run relevant tests and report exact results. 2.
List changed files. 3. Explain migrations or environment changes. 4.
State known limitations and next steps. 5. Do not claim tests passed if
they were not run.
