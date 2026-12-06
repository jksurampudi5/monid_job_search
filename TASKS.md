# AWS / Data Engineer Job Hunt — Task Board (Monid + Gmail + 2h Automation)

**Target Role:** Data Engineer / AWS Data Engineer (3+ years experience)  
**Target Locations:** Hyderabad, Remote, and Global Capability Centers (GCCs)  
**Core Skills:** Snowflake, dbt, Airflow, Python, PySpark, AI, Databricks, ETL, Data Pipelines, AWS S3, AWS Glue, AWS Lambda  
**Outreach Mode:** Gmail Drafts for user review (with Resume attachment)  
**Automation Cadence:** Every 2 hours (`CRON_TZ=Asia/Kolkata 0 */2 * * *`)

---

## Phase 1: Setup & Discovery Infrastructure
- [x] **T1.1** Set up Monid CLI (`0.2.0`), global `SKILL.md`, and verify API key (`$6.00 USD` balance).
- [x] **T1.2** Discover & inspect Monid endpoints for LinkedIn (`anyapi /linkedin.jobs`, `litescrape /linkedin/jobs`), Naukri (`everyinfra /naukri/search`, `everyinfra /naukri/company_jobs`), and recruiter emails (`contactout /v1/people/search/work-email`, `hunterio /email-finder`).
- [x] **T1.3** Inspect `everyinfra /naukri/search` schema & verify Naukri query format.
- [x] **T1.4** Connect Gmail plugin account and verify `gmail` CLI access.
- [ ] **T1.5** Collect user resume file & candidate profile (`config/profile.json` + resume path).

## Phase 2: Data Store, Matching Engine & Daily Dashboard
- [x] **T2.1** Create workspace structure (`data/`, `scripts/`, `dashboard/`, `outbox/`).
- [x] **T2.2** Build job ingestion, deduplication (by `source + job_id`), skill-match scorer, experience filter (3+ yrs), and GCC tagger (`scripts/job_pipeline.py`).
- [x] **T2.3** Build interactive daily tracking dashboard (`dashboard/index.html`) showing:
  - Daily & cumulative job discovery counts, GCC vs non-GCC breakdown, and match scores
  - Full job table (Job ID, Title, Company, GCC tag, Location, Source, Matched Skills, JD summary, Apply URL)
  - Recruiter details (Name, Title, Email, Verification/Source)
  - Application pipeline status (`New`, `Draft Created`, `Applied`, `Interview`, `Rejected`, `Offer`) with editable status & notes export/persistence
- [x] **T2.4** Build Gmail draft generator (`scripts/prepare_drafts.py`) to compose personalized outreach emails with the user's resume attached.

## Phase 3: Live Run & Recruiter Email Enrichment
- [x] **T3.1** Run LinkedIn search (`anyapi /linkedin.jobs`) for `"AWS Data Engineer"` (Hyderabad + Remote).
- [x] **T3.2** Run Naukri search (`everyinfra /naukri/search`) for `"aws data engineer"` (Hyderabad + Remote).
- [ ] **T3.3** Enrich top matching companies/jobs with recruiter names & work emails using Monid (`contactout` / `hunterio` with cost cap).
- [ ] **T3.4** Generate personalized Gmail drafts for user review.

## Phase 4: Every-2-Hours Automation
- [ ] **T4.1** Create Antigravity scheduled automation (`job-hunt-tracker`) on `CRON_TZ=Asia/Kolkata 0 */2 * * *`.
- [ ] **T4.2** Execute verified end-to-end test run and lock exact `agent_permissions` in `sidecar.json`.
- [ ] **T4.3** Hand off Automations dashboard toggle so runs continue every 2 hours until hired.
