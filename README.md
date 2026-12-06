# AWS Data Engineer — Job Search & Recruiter Tracker

Automated job discovery, GCC tagging, recruiter email enrichment, and daily tracking dashboard powered by **Monid CLI**, **Python**, **Gmail Drafts**, and **GitHub Pages**.

## Live Dashboard
Once GitHub Pages is enabled in repository **Settings → Pages → Source: GitHub Actions**, the live dashboard deploys automatically on every push to `main`:

- `https://jksurampudi5.github.io/monid_job_search/`

## Structure
- `dashboard/index.html` + `dashboard/data.js` — Interactive static dashboard (KPIs, daily history, GCC filter, Hyderabad/Remote filter, skill matches, recruiter email, full JD drawer, status tracker).
- `scripts/job_pipeline.py` — Normalizes LinkedIn & Naukri Monid outputs, deduplicates by `source:job_id`, tags GCC employers, scores skill matches, and rebuilds `dashboard/data.js`.
- `scripts/prepare_drafts.py` — Generates personalized Markdown outreach drafts in `outbox/` for Gmail draft creation.
- `config/profile.json` & `config/gcc_companies.json` — Search criteria and GCC employer list.
- `data/jobs.json` & `data/jobs.csv` — Deduplicated job & application tracking store.
- `TASKS.md` — Project task board.
