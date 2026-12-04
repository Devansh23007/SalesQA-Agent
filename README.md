# SalesQA AI

SalesQA AI is a workspace for reviewing sales calls. Give it a call recording or transcript, a scorecard, and your team's approved guidance. It prepares an audit draft with criterion scores, transcript quotes, possible compliance findings, and coaching feedback. A human reviewer checks the draft and decides what is approved.

The goal is to make call reviews more consistent and easier to explain. The AI does not make the final QA decision: every audit stays a draft until an authorized reviewer reviews the evidence and approves it.

> This is an MVP for demonstration and development. The repository contains fictional sample calls and documents. Do not treat sample results as proof of production accuracy.

## Start here

The recommended first run is:

1. Start the app and create an account.
2. On the empty workspace, click **Load long demo** to add a fictional call, two matching knowledge documents, a starter scorecard, and a draft audit. This is the quickest way to see the full workflow. The demo can only be loaded into an empty account.
3. Open the call review, inspect the transcript and evidence, then approve or reject the draft.
4. For your own data, add your company guidance and compliance rules, then upload a call.

If you prefer to configure your workspace yourself, follow the steps below in order.

## How an audit works

1. **Your team defines the review.** A scorecard lists the criteria to evaluate, how many points each is worth, and any scoring guidance. Compliance rules define exact phrases that must or must not appear.
2. **You add company guidance.** Upload current product information, sales playbooks, standard operating procedures, objection-handling guidance, or approved compliance policies to the Knowledge Base. Approve and index each document before running an audit.
3. **You add a call.** Upload audio for transcription or import a transcript. The app converts it into a common format containing speaker roles, text, and timestamps when available.
4. **The workflow finds relevant material.** It searches approved, indexed, in-date Knowledge Base documents for passages related to the scorecard and call. Those passages help ground company-specific judgments, such as whether a product claim matches the approved material.
5. **The AI prepares a draft.** The configured language model evaluates the transcript against the scorecard and retrieved guidance. It must cite transcript segment IDs and exact transcript quotes for assessed criteria. It can also cite approved knowledge sources.
6. **The app validates and calculates.** It checks that evidence quotes match the transcript and calculates the overall score in application code. Criteria with insufficient evidence or marked not applicable are excluded from the score denominator. Required and prohibited phrases are checked deterministically; model-suggested issues remain potential findings.
7. **A person reviews the result.** The reviewer checks the transcript, criterion explanations, quotes, source references, and possible compliance findings; adjusts scores if needed; and approves or rejects the draft. Only approved audits contribute to analytics and reports.

### What the Knowledge Base does

The Knowledge Base supplies company context. It does **not** replace the call transcript or the scorecard:

- The **transcript** is the evidence of what was said on the call.
- The **scorecard** says what behaviors to assess and how points are allocated.
- The **Knowledge Base** gives the evaluator approved company facts and policies to compare against the call.
- **Compliance rules** provide required or prohibited phrases that the app checks against representative speech.

Without a relevant approved document, the app cannot verify company-specific facts from that document. For example, the starter scorecard says product knowledge should be supported by approved references; if no supporting reference is found, that criterion may be marked **insufficient evidence** instead of receiving a guessed score. This also lowers scorecard coverage. A numeric score is calculated only from assessed criteria, so always review both the score and its coverage.

## Configure a workspace

### 1. Add Knowledge Base documents

Open **Knowledge Base** in the left navigation. Upload a `.pdf`, `.docx`, or `.txt` file for each source you want the evaluator to use. Useful documents include:

- Current product sheets and pricing policies
- Sales scripts and discovery guides
- Standard operating procedures
- Objection-handling guidance
- Approved compliance policies and disclosure language

For each document, fill in:

- **Category:** a short label such as `product`, `sales playbook`, `SOP`, or `compliance`.
- **Version:** the version of the source document, such as `2026-01` or `2.1`.
- **Effective dates:** set the date range in which the document applies. Leave a date blank if there is no limit.

After upload, the document is pending. Check that it is the correct and current file, then click **Approve & index**. The app extracts and indexes its text for search. The document is available to audits only when it is approved, indexed, and within its effective dates. Confirm that its status shows as indexed before continuing. If indexing fails, use **Retry indexing** or check that the Chroma service is running.

When guidance changes, upload and approve the new version with the same document name and category. The app supersedes the prior approved version of that document. Keep sensitive customer information out of general guidance documents.

### 2. Check the scorecard

Open **Settings → QA Scorecards**. Creating an administrator with the setup command below seeds a starter 8-criterion scorecard. The app needs at least one scorecard to run an audit. You can create another by editing the JSON template in Settings.

A scorecard contains a name, a `total_points` value, and criteria. Each criterion needs a unique `id`, a name, a description, and a `maximum` point value. The criterion maxima must add up to `total_points`. You can also provide positive behaviors, negative behaviors, and scoring guidance to explain how the review should work.

The starter scorecard covers opening, communication, customer needs, product knowledge, pitch, objection handling, closing, and disclosures. Adjust its criteria and guidance to match your review policy before relying on it.

### 3. Add compliance rules

Open **Settings → Compliance Rules**. Add each phrase the representative must say or must not say, choose `required` or `prohibited`, and set a severity. Required phrases are flagged when missing; prohibited phrases are flagged when present in representative speech. These checks are exact-phrase checks, so add wording that matches your policy and review the transcript and context before confirming a finding.

## Add and process a call

Click **Upload a call** in the top bar and choose one of the input types:

| Input | Accepted files | Notes |
| --- | --- | --- |
| Transcript | `.txt`, `.csv`, `.json` | TXT uses one `Speaker: text` line per turn. CSV needs `speaker` and `text` columns and may include `start` and `end` timestamps. JSON can provide structured transcript data. |
| Audio | `.wav`, `.mp3`, `.m4a` | The background worker transcribes audio. Audio jobs run asynchronously. Speaker diarization is not yet integrated, so check and assign speaker roles before approval. |

Add an optional label, such as a campaign or representative name, if you want to filter and compare calls later. Transcript uploads start the audit automatically when a scorecard is available. Audio uploads are transcribed first and then audited when speaker roles and a scorecard are ready. You can also open a processed call from **Calls** and click **Run audit**.

For transcript imports, speaker names should make clear which turns belong to the representative and which to the customer. The app does not invent missing roles or timestamps. In **Call review**, use **Correct transcript** to fix text or speaker roles. Saving corrections creates a new transcript revision; run a fresh audit before approving because earlier audits refer to the prior revision.

## Review an audit

Open **Call Audits** and choose **Review draft**, or open a call from **Calls**. For each criterion, inspect:

- Its status and points (or why it was not assessed)
- The explanation and quoted transcript segments
- Any cited Knowledge Base sources
- Scorecard coverage: the share of possible points that had enough evidence to assess
- Potential compliance findings and their transcript evidence

Confirm or dismiss potential compliance findings. You can change an assessed score and add a reason for the change. Approve the draft when the evidence supports it, or reject it with a reason. Low-coverage audits need an explicit acknowledgement before approval. If the transcript has changed since the audit ran, rerun the audit first.

## Analytics and reports

**Analytics** summarizes received and processed calls, drafts awaiting review, approved audit averages, potential compliance findings, score trends, and criterion performance. Use its date, label, and scorecard filters to narrow the results. Analytics are based on human-approved audits. **Reports** and **Analytics** can export approved audit records as PDF or XLSX.

## Local setup with Docker Compose

### Requirements

- Docker Desktop with Docker Compose
- A Groq or Gemini API key for model-assisted scoring. The model provider can be set to `none`, but audits will not receive AI scores.

### Start the services

Copy the example environment file and edit `.env`. Set a long, private `SECRET_KEY`. For model-assisted scoring, set `LLM_PROVIDER` to `groq` or `gemini`, and configure a compatible `LLM_MODEL` and `LLM_API_KEY`. The example defaults to Groq; replace its blank API key with your own or set the provider to `none`.

```powershell
Copy-Item .env.example .env
```

Build and start the services:

```powershell
docker compose up -d --build
```

Create an administrator account. Replace the example email and password with your own; passwords must be at least 12 characters.

```powershell
docker compose exec api python -m app.cli create-admin --email admin@example.test --name "QA Admin" --password "Replace-With-A-Strong-Local-Password"
```

Open the app and sign in:

- **Web app:** http://localhost:5173
- **API documentation:** http://localhost:8000/docs

The administrator setup seeds the starter scorecard. The Overview page has a **Load long demo** button for an empty account; it adds a fictional transcript, two approved and indexed knowledge documents, and an audit job. To develop with hot reload, run:

```powershell
docker compose -f docker-compose.yml -f docker-compose.dev.yml up
```

## Repository guide

- `frontend/` — React user interface
- `backend/` — FastAPI application, audit workflow, database models, and migrations
- `knowledge_base/` — sample sales, product, and compliance reference files
- `sample_data/` — synthetic calls, scorecards, compliance rules, and demo documents
- `backend/tests/` — backend tests
- `backend/evaluations/` — evaluation harness and provisional benchmark data

## Current scope and limitations

- Audio transcription is asynchronous. Speaker diarization is not integrated, so audio transcripts may need speaker-role corrections before the agent can assess representative behavior reliably.
- Knowledge retrieval only uses documents that are approved, indexed, and currently effective. An unavailable Chroma service degrades retrieval rather than silently claiming to use company guidance.
- With `LLM_PROVIDER=none`, the app creates a non-assessed audit draft; it does not generate model scores.
- The evaluation benchmark uses provisional synthetic labels. It is not evidence of production model accuracy; meaningful accuracy evaluation requires human-reviewed labels and reference audio/transcripts.
- The manager natural-language assistant is not implemented in this MVP.

All included recordings, transcripts, and documents are synthetic demo data. Before using real customer calls, review your organization's privacy, retention, and data-handling requirements and configure the deployment accordingly.
