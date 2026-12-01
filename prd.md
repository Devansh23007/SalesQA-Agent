# SalesQA AI Product Requirements Document (PRD)

**Product:** SalesQA AI\
**Document version:** 1.0\
**Status:** Initial product specification\
**Product type:** Portfolio project / AI-powered Sales Quality Assurance
platform

## 1. Product summary

SalesQA AI is a web application that helps sales quality analysts and
managers review sales conversations. It accepts audio recordings and
text transcripts, converts them into a common conversation format,
evaluates calls against configurable quality scorecards, retrieves
relevant company guidance, produces evidence-based coaching
recommendations, and summarizes team performance.

The product is an assistive QA system. AI-generated scores and flags are
recommendations that authorized human reviewers can verify, amend,
approve, or reject.

## 2. Problem statement

Manual sales-call auditing is time-consuming and can be inconsistent
across reviewers. Managers may struggle to identify recurring
communication problems across many calls, while representatives may
receive feedback that is too general to act on.

SalesQA AI aims to: - Reduce the time required to prepare a first-pass
call audit. - Apply consistent, versioned evaluation criteria. - Link
findings to transcript evidence and timestamps where available. - Ground
product and compliance evaluations in approved reference documents. -
Turn audit findings into specific coaching actions. - Make team-level
quality trends easier to understand.

## 3. Goals and non-goals

### Goals

1.  Support both audio and transcript uploads.
2.  Normalize both input types into one canonical transcript schema.
3.  Evaluate calls using configurable, versioned scorecards.
4.  Provide evidence for each scored finding.
5.  Retrieve relevant SOP, product, sales-script, and compliance content
    through RAG.
6.  Flag potential compliance issues for human review.
7.  Generate representative-level feedback and team-level analytics.
8.  Provide a dashboard and exportable reports.
9.  Record human review decisions and score changes.
10. Make model providers configurable.

### Non-goals for the initial release

-   Fully autonomous employment, compensation, disciplinary, or
    performance decisions.
-   Replacing human compliance or legal review.
-   Live call interception or real-time coaching.
-   Automatic CRM updates or outbound customer communication.
-   Emotion, personality, or intent diagnosis from voice.
-   Guaranteed speaker identification from audio without a separate
    diarization component.
-   Training a proprietary foundation model.

## 4. Users and roles

  -----------------------------------------------------------------------
  Role                    Main needs              Permissions
  ----------------------- ----------------------- -----------------------
  Admin                   Configure users, teams, Manage configuration
                          scorecards, knowledge   and access
                          sources                 

  QA Analyst              Review calls, audits,   Upload calls; review
                          evidence, and feedback  and amend audits

  Sales Manager           Understand team trends  View permitted team
                          and coaching needs      calls and analytics

  Representative          View personal feedback  Optional later release;
                          and progress            own records only
  -----------------------------------------------------------------------

The MVP should implement Admin, QA Analyst, and Sales Manager.
Representative self-service can be added after access-control rules are
established.

## 5. Primary user journeys

### Journey A: Audit an audio call

1.  QA Analyst signs in.
2.  Analyst uploads an authorized audio recording and enters call
    metadata.
3.  System validates the file and creates a processing job.
4.  Transcription service creates timestamped segments.
5.  Optional diarization assigns speaker labels.
6.  System normalizes the conversation.
7.  Audit workflow retrieves relevant guidance and evaluates the call.
8.  System saves scores, evidence, flags, and draft feedback.
9.  Analyst reviews, edits, and approves or rejects the AI result.
10. Approved result appears in reports and analytics.

### Journey B: Audit a transcript

1.  Analyst uploads TXT, CSV, or supported JSON.
2.  System validates and maps the content to the canonical schema.
3.  Missing timestamps or speaker identities are marked as unavailable,
    not invented.
4.  The same audit workflow runs from the normalized transcript.
5.  Analyst reviews the result.

### Journey C: Review team performance

1.  Manager selects a date range, team, and optional scorecard.
2.  System queries approved audit records.
3.  Dashboard shows aggregate metrics and trends.
4.  Manager asks a question through the AI assistant.
5.  Assistant translates the question into an allowed, read-only
    analytics operation.
6.  Results are calculated by SQL/Python and summarized in natural
    language with metric definitions and filters.

## 6. Functional requirements

  -----------------------------------------------------------------------
  ID                      Requirement             Priority
  ----------------------- ----------------------- -----------------------
  FR-01                   Users can authenticate  Must
                          and access              
                          role-appropriate        
                          functions               

  FR-02                   Users can upload        Must
                          supported audio files   

  FR-03                   Users can upload TXT,   Must
                          CSV, and documented     
                          JSON transcripts        

  FR-04                   System validates file   Must
                          type, size, and         
                          metadata                

  FR-05                   Audio jobs produce a    Must
                          transcript with         
                          timestamps when         
                          supported               

  FR-06                   System normalizes audio Must
                          and transcript inputs   
                          to one schema           

  FR-07                   Admins can create and   Must
                          version QA scorecards   

  FR-08                   System evaluates calls  Must
                          against the selected    
                          scorecard               

  FR-09                   Every scored finding    Must
                          includes evidence or an 
                          explicit                
                          insufficient-evidence   
                          status                  

  FR-10                   RAG retrieves approved  Must
                          knowledge-base passages 
                          with source references  

  FR-11                   System flags potential  Must
                          compliance concerns     
                          separately from         
                          ordinary coaching       

  FR-12                   QA Analysts can review, Must
                          amend, approve, or      
                          reject AI results       

  FR-13                   System stores review    Must
                          history and score       
                          changes                 

  FR-14                   Feedback includes       Must
                          strengths,              
                          improvements, and       
                          actionable coaching     

  FR-15                   Managers can view       Must
                          aggregate performance   
                          metrics                 

  FR-16                   Reports can be exported Should
                          to PDF and XLSX         

  FR-17                   Manager assistant       Should
                          answers questions using 
                          verified database       
                          results                 

  FR-18                   Representatives can     Could
                          view their own coaching 
                          history                 

  FR-19                   AI roleplay sales coach Could

  FR-20                   Live call monitoring    Out of scope for MVP
  -----------------------------------------------------------------------

## 7. QA scorecard requirements

Scorecards must be configurable and versioned. A sample initial
scorecard is:

  Criterion                                     Maximum points
  ------------------------------------------- ----------------
  Opening and introduction                                  10
  Communication clarity and professionalism                 15
  Understanding customer needs                              15
  Product knowledge and accuracy                            20
  Sales pitch effectiveness                                 15
  Objection handling                                        10
  Closing and next steps                                    10
  Compliance and required disclosures                        5
  **Total**                                            **100**

This is a sample configuration, not a universal standard. The
organization must be able to change criteria and weights.

Each criterion must define: - Name and description. - Maximum points. -
Observable positive and negative behaviors. - Required evidence. -
Whether it is applicable to every call. - Whether it is
compliance-critical. - Scoring guidance and examples.

If a criterion cannot be assessed, the system must return
`insufficient_evidence` or `not_applicable` as appropriate. It must not
silently award full marks. The score calculation must define how
non-applicable criteria affect the denominator.

## 8. Audit result requirements

Each audit result should include: - Call ID and scorecard version. -
Overall score and scoring denominator. - Per-criterion score and
status. - Evidence excerpts and timestamps where available. -
Knowledge-base source references. - Potential compliance flags and
severity. - Model/provider and prompt version. - Confidence or
review-needed indicators, if calibrated. - Processing status and error
details. - Human reviewer decision and change history.

## 9. Analytics requirements

The dashboard should provide: - Calls uploaded, processed, audited, and
reviewed. - Average approved QA score. - Score distribution. -
Criterion-level averages. - Potential compliance flags by status and
severity. - Team and representative trends. - Coaching themes over a
selected period. - Comparison between periods using clearly defined
filters.

Only approved or explicitly selected audit states should be included in
official performance metrics. Draft AI scores must be visibly
distinguished from human-approved scores.

## 10. Non-functional requirements

-   Security: authentication, role-based access control, secure secrets,
    encrypted transport, and restricted file access.
-   Privacy: use authorized or synthetic recordings; minimize personal
    data; provide retention and deletion controls.
-   Reliability: background processing, retries for transient failures,
    idempotent job handling, and visible failure states.
-   Explainability: evidence and source references for material
    findings.
-   Maintainability: modular services, typed schemas, tests, and
    documented APIs.
-   Performance: show job status rather than holding upload requests
    open during transcription and analysis.
-   Portability: Docker-based local development and deployment.
-   Accessibility: readable contrast, keyboard navigation, and clear
    status labels.

## 11. Success metrics

Initial project targets should be treated as hypotheses and measured on
a human-reviewed test set: - 100% of completed audits have a traceable
scorecard version. - 100% of scored criteria have evidence or an
explicit non-assessable status. - Transcription quality is measured
using Word Error Rate on representative test audio. - Audit score
agreement is measured against human reviewers using MAE and agreement
analysis. - RAG retrieval is evaluated using a labeled set of relevant
passages. - Compliance flags are measured using precision and recall,
with human review for critical cases. - Processing success rate,
latency, and cost per call are recorded.

Do not advertise an accuracy percentage until it has been measured on a
representative evaluation set.

## 12. Risks and mitigations

  -----------------------------------------------------------------------
  Risk                                Mitigation
  ----------------------------------- -----------------------------------
  Incorrect AI scoring                Evidence requirements, score
                                      validation, human review

  Incorrect compliance conclusion     Label as potential concern; route
                                      to authorized reviewer

  ASR errors                          Display transcript confidence where
                                      available; allow corrections

  Speaker diarization errors          Allow manual speaker correction; do
                                      not infer identity

  RAG retrieves irrelevant passages   Metadata filters, retrieval
                                      evaluation, source display

  Model output changes                Version prompts, models,
                                      scorecards, and workflow

  Sensitive call data exposure        Access controls, redaction,
                                      retention policy, secure storage

  Analytics hallucination             Calculate metrics in SQL/Python;
                                      LLM only explains results
  -----------------------------------------------------------------------

## 13. MVP acceptance criteria

The MVP is ready for demonstration when: 1. An authorized user can
upload an audio recording and a transcript. 2. Both inputs produce the
same canonical conversation structure. 3. A versioned scorecard can be
selected. 4. The system generates structured scores and evidence. 5. RAG
can retrieve and cite relevant uploaded guidance. 6. Potential
compliance concerns are separated from coaching feedback. 7. A QA
Analyst can edit and approve an audit. 8. Approved audits appear in
dashboard metrics. 9. A report can be exported. 10. Tests cover core
processing, scoring, retrieval, permissions, and failure cases.

## 14. Future scope

After the MVP: AI sales roleplay, representative coaching plans, manager
natural-language analytics, CRM integration, multilingual support, and
carefully governed live-call analysis.
