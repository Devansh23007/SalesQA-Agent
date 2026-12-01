# SalesQA AI Product and UI Design Specification

**Version:** 1.0\
**Design direction:** Professional B2B SaaS dashboard\
**Primary users:** QA Analysts, Sales Managers, Admins

## 1. Design goals

The interface should make complex audit information easy to inspect.
Prioritize clarity, evidence, and reviewer control over decorative AI
effects.

Design goals: - Clear information hierarchy. - Consistent status
labels. - Fast navigation between calls and findings. - Evidence visible
beside scores. - Distinguish AI drafts from human-approved results. -
Accessible color contrast and keyboard navigation. - Responsive
desktop-first layout.

## 2. Visual direction

Use a modern, restrained enterprise interface.

Suggested palette: - Primary: deep navy or slate. - Accent: blue or
indigo. - Background: neutral light gray, with optional dark theme
later. - Success: muted green. - Warning: amber. - Critical: red,
reserved for high-severity potential flags. - Text: high-contrast
slate/near-black.

Do not use color alone to communicate status. Pair status colors with
text and icons.

Typography: - Use a clean sans-serif font such as Inter. - Use clear
heading hierarchy. - Use tabular numerals for KPI values. - Keep body
text comfortably readable.

## 3. Application navigation

Primary sidebar: 1. Overview 2. Calls 3. Call Audits 4. Representatives
5. Teams 6. Knowledge Base 7. Analytics 8. Reports 9. AI Assistant 10.
Settings

Show only navigation items allowed for the current user's role.

Top bar: - Page title and breadcrumbs. - Global date range where
relevant. - Search. - Notifications or job status. - User profile and
role.

## 4. Dashboard page

Purpose: provide a quick view of quality performance.

KPI cards: - Calls received. - Calls processed. - Audits awaiting
review. - Average approved QA score. - Open potential compliance flags.

Charts: - Approved QA score trend over time. - Score distribution. -
Criterion-level average scores. - Team comparison. - Coaching themes.

Filters: - Date range. - Team. - Representative. - Scorecard version. -
Audit status.

Rules: - Show the metric definition or tooltip. - Distinguish draft from
approved results. - Do not show a representative ranking without
sample-size context. - Empty states should explain how to upload or
process the first call.

## 5. Call upload page

Provide two clear input modes: - Upload audio. - Upload transcript.

Audio mode: - Drag-and-drop zone. - Supported formats and maximum
size. - Call date/time. - Representative selection. - Team selection if
applicable. - Optional product/campaign metadata. -
Consent/authorization confirmation appropriate to the demo environment.

Transcript mode: - File upload. - Supported formats. - Optional mapping
preview for CSV. - Validation preview before submission.

After submission: - Show job ID. - Show processing state. - Show clear
stages: uploaded, transcribing, normalizing, auditing, awaiting review,
completed, failed. - Provide retry where allowed.

## 6. Call list page

Columns: - Call ID. - Representative. - Call date. - Duration. - Input
type. - Processing status. - Audit status. - QA score, if available. -
Review owner.

Filters: - Date. - Team. - Representative. - Status. - Score range. -
Potential compliance flag.

Rows should open the call detail page. Use pagination and preserve
filters when navigating back.

## 7. Call review page

This is the most important screen.

Recommended desktop layout:

``` text
+---------------------------------------------------------------+
| Call ID | Representative | Date | Status | Review actions     |
+----------------------+----------------------+-----------------+
| Audio Player         | Transcript            | QA Scorecard    |
|                      |                       |                 |
| Waveform / controls  | 00:00 Rep: ...        | Opening  9/10   |
| Playback speed       | 00:05 Customer: ...   | Clarity 12/15   |
| Seek timeline        | 00:12 Rep: ...        | Needs review   |
|                      |                       |                 |
+----------------------+----------------------+-----------------+
| Evidence and source references | Feedback | Potential flags   |
+---------------------------------------------------------------+
```

Audio player: - Play/pause. - Seek. - Playback speed. - Current time and
duration. - Jump to evidence timestamp. - Keyboard-accessible controls.

Transcript: - Distinguish speakers with labels, not color alone. -
Highlight the active segment during playback. - Show timestamps when
available. - Allow transcript corrections with a revision history. -
Clicking an evidence reference should navigate to the corresponding
segment and seek audio when timestamps exist.

QA scorecard: - Show criterion name, score, maximum, and status. - Show
explanation and evidence. - Show retrieved knowledge sources. - Indicate
insufficient evidence and not applicable separately. - Display total
score and denominator.

Reviewer actions: - Approve. - Edit score. - Add reviewer note. -
Dismiss potential flag with reason. - Request reprocessing where
supported. - Save as draft.

Always show whether the displayed result is an AI draft or a
human-reviewed result.

## 8. Audit result detail

For each criterion, display: - Criterion description. - Awarded points
and maximum points. - Assessment status. - Evidence excerpt. -
Transcript segment/timestamp. - Explanation. - Related knowledge
document and version. - Reviewer correction, if any.

Avoid displaying a model confidence value unless it has a defined and
validated meaning.

## 9. Feedback page

Sections: - Overall coaching summary. - Strengths. - Improvement
opportunities. - Evidence from the call. - Recommended behavior. -
Example improved phrasing. - Suggested practice exercise. - Follow-up
review date, if configured.

Use constructive language. Feedback should focus on specific observable
behavior and avoid personal judgments.

## 10. Knowledge base page

Features: - Upload PDF, DOCX, TXT. - Assign category. - Set document
version and effective dates. - Set approval status. - View indexing
status. - Preview extracted text. - Re-index or archive a version. -
Inspect chunks and metadata. - Test retrieval with a sample query.

Show source document and section references in audit findings.

## 11. Representative and team pages

Representative detail: - Approved QA score trend. - Call volume and
sample size. - Criterion-level averages. - Recent reviewed calls. -
Coaching themes. - Improvement over time.

Team detail: - Team average and distribution. - Criterion gaps. -
Potential compliance flags by status. - Coaching priorities. - Date
comparisons.

Do not imply that a score alone fully represents employee performance.

## 12. Analytics page

Provide: - Date range filters. - Team and representative filters. -
Scorecard version filter. - Draft/approved filter. - Trend charts. -
Distribution charts. - Criterion comparison. - Export action.

Every chart must have a clear title, unit, date range, and empty state.
Tooltips should explain metric definitions.

## 13. Manager AI Assistant

Example questions: - "What are the most common coaching opportunities
this month?" - "Show the average approved score for each team." - "Which
criteria have declined compared with last month?" - "How many potential
compliance flags remain open?"

Assistant response layout: - Natural-language summary. - Metric values
from verified query results. - Date range and filters used. - Link to
relevant calls or analytics view. - Clear note if data is insufficient.

The assistant should use allowlisted read-only analytics tools, not
arbitrary SQL generated and executed without validation.

## 14. Reports page

Report types: - Individual call audit. - Representative summary. - Team
weekly summary. - Monthly QA report. - Potential compliance review
report.

Include: - Organization/team filter. - Date range. - Scorecard
version. - Audit status. - Generation timestamp. - Source data
coverage. - PDF and XLSX export.

## 15. Component library

Reusable components: - `AppShell` - `Sidebar` - `TopBar` - `KpiCard` -
`DateRangeFilter` - `CallUploadDropzone` - `ProcessingStatus` -
`CallTable` - `AudioPlayer` - `TranscriptViewer` - `TranscriptSegment` -
`ScorecardPanel` - `EvidenceCard` - `KnowledgeSourceChip` -
`ComplianceFlag` - `FeedbackPanel` - `TrendChart` - `EmptyState` -
`ErrorState` - `ReviewActionBar`

## 16. Interaction and accessibility rules

-   Every action must have a visible loading and result state.
-   Confirm destructive actions.
-   Use keyboard-accessible controls.
-   Provide visible focus states.
-   Use labels for form inputs.
-   Provide text labels alongside status colors.
-   Support responsive layouts.
-   Avoid unnecessary animation.
-   Make errors actionable and specific.
-   Preserve filters and unsaved review changes where practical.

## 17. MVP screen priority

Must have: 1. Login. 2. Dashboard. 3. Upload audio/transcript. 4. Call
list. 5. Call review with transcript and scorecard. 6. Knowledge base
management. 7. Basic team analytics. 8. Report export.

Later: - Representative self-service. - Manager AI assistant. - AI
roleplay coach. - Live monitoring.
