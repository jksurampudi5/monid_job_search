#!/usr/bin/env python3
"""
Job Hunt Pipeline & Dashboard Data Generator.

Ingests raw Monid JSON outputs (LinkedIn via AnyAPI/Litescrape, Naukri via EveryInfra,
and recruiter enrichments via ContactOut/Hunter), deduplicates and scores jobs against
the candidate's AWS/Data Engineer skill set, tags GCC employers, updates daily metrics,
and generates dashboard/data.js for the local tracking dashboard.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import json
import re
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT_DIR / "config"
DATA_DIR = ROOT_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
DASHBOARD_DIR = ROOT_DIR / "dashboard"

JOBS_PATH = DATA_DIR / "jobs.json"
STATS_PATH = DATA_DIR / "daily_stats.json"
RUNS_LOG_PATH = DATA_DIR / "runs_log.json"
DASHBOARD_DATA_PATH = DASHBOARD_DIR / "data.js"
PROFILE_PATH = CONFIG_DIR / "profile.json"
GCC_PATH = CONFIG_DIR / "gcc_companies.json"

SKILL_PATTERNS: dict[str, list[str]] = {
    "Snowflake": [r"\bsnowflake\b"],
    "dbt": [r"\bdbt\b", r"\bdata build tool\b"],
    "Airflow": [r"\bairflow\b", r"\bmwaa\b"],
    "Python": [r"\bpython\b"],
    "PySpark": [r"\bpyspark\b", r"\bspark\b"],
    "AI / GenAI": [r"\bai\b", r"\bgen\s*ai\b", r"\bllm\b", r"\bmachine learning\b", r"\bml\b"],
    "Databricks": [r"\bdatabricks\b", r"\bdelta lake\b"],
    "ETL": [r"\betl\b", r"\belt\b"],
    "Data Pipelines": [r"\bdata\s+pipelines?\b", r"\bpipeline\b"],
    "AWS S3": [r"\baws\s*s3\b", r"\bs3\b"],
    "AWS Glue": [r"\baws\s*glue\b", r"\bglue\b"],
    "AWS Lambda": [r"\baws\s*lambda\b", r"\blambda\b"],
}

ROLE_KEYWORDS = [
    "data engineer",
    "aws data",
    "cloud data",
    "etl",
    "databricks",
    "snowflake",
    "pyspark",
    "big data",
    "analytics engineer",
]


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)


def now_ist_iso() -> str:
    ist = dt.timezone(dt.timedelta(hours=5, minutes=30))
    return dt.datetime.now(ist).isoformat(timespec="seconds")


def today_ist_str() -> str:
    ist = dt.timezone(dt.timedelta(hours=5, minutes=30))
    return dt.datetime.now(ist).strftime("%Y-%m-%d")


def load_gcc_set() -> list[str]:
    cfg = load_json(GCC_PATH, {"companies": []})
    return [c.strip().lower() for c in cfg.get("companies", []) if c.strip()]


def is_gcc_company(company_name: str, gcc_list: list[str]) -> bool:
    norm = re.sub(r"[^a-z0-9&+\s.-]", " ", (company_name or "").lower())
    norm = re.sub(r"\s+", " ", norm).strip()
    if not norm:
        return False
    for gcc in gcc_list:
        pattern = r"(^|\b)" + re.escape(gcc) + r"(\b|$)"
        if re.search(pattern, norm):
            return True
    return False


def clean_html_text(raw_text: str) -> str:
    if not raw_text:
        return ""
    text = re.sub(r"<(br|p|div|li|tr|/p|/div|/li|/tr)\b[^>]*>", "\n", raw_text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_email_from_text(text: str) -> str:
    if not text:
        return ""
    matches = re.findall(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", text)
    blocked = (
        "noreply",
        "no-reply",
        "donotreply",
        "example.com",
        "sentry",
        "wixpress",
        "reportfraud",
        "fraud",
        "privacy",
        "legal",
        "security",
        "compliance",
        "accessibility",
        "abuse",
        "ethics",
        "whistleblower",
    )
    for email in matches:
        el = email.lower()
        if not any(b in el for b in blocked):
            return email
    return ""


def extract_skills(text: str) -> list[str]:
    lowered = text.lower()
    matched: list[str] = []
    for label, patterns in SKILL_PATTERNS.items():
        if any(re.search(pat, lowered) for pat in patterns):
            matched.append(label)
    return matched


def parse_experience_years(text: str) -> tuple[int | None, int | None, str]:
    if not text:
        return None, None, "unknown"
    # Match ranges like "3-5 years", "3 - 7 yrs", "3+ years"
    range_match = re.search(r"(\d{1,2})\s*[-to]+\s*(\d{1,2})\s*(?:\+?\s*)?(?:years?|yrs?)", text, re.I)
    if range_match:
        lo, hi = int(range_match.group(1)), int(range_match.group(2))
        fit = "good" if lo <= 5 and hi >= 3 else ("stretch" if lo > 5 else "junior")
        return lo, hi, fit
    plus_match = re.search(r"(\d{1,2})\s*\+\s*(?:years?|yrs?)", text, re.I)
    if plus_match:
        lo = int(plus_match.group(1))
        fit = "good" if 2 <= lo <= 5 else ("stretch" if lo > 5 else "junior")
        return lo, None, fit
    single_match = re.search(r"(?:minimum|min|at\s+least)?\s*(\d{1,2})\s*(?:years?|yrs?)", text, re.I)
    if single_match:
        lo = int(single_match.group(1))
        fit = "good" if 2 <= lo <= 5 else ("stretch" if lo > 5 else "junior")
        return lo, None, fit
    return None, None, "unknown"


def compute_match_score(title: str, location: str, jd_text: str, matched_skills: list[str], exp_fit: str, is_gcc: bool) -> int:
    score = 0
    title_l = (title or "").lower()
    loc_l = (location or "").lower()

    if "aws" in title_l and "data engineer" in title_l:
        score += 30
    elif "data engineer" in title_l:
        score += 24
    elif any(kw in title_l for kw in ROLE_KEYWORDS):
        score += 15

    # Up to 50 points for skills (out of 12 skills)
    score += min(50, round((len(matched_skills) / max(1, len(SKILL_PATTERNS))) * 60))

    if "hyderabad" in loc_l or "remote" in loc_l:
        score += 10
    elif "india" in loc_l:
        score += 4

    if exp_fit == "good":
        score += 5
    elif exp_fit == "unknown":
        score += 2

    if is_gcc:
        score += 5

    return min(100, score)


def format_timestamp(raw_val: Any) -> str:
    if raw_val is None or raw_val == "":
        return ""
    if isinstance(raw_val, (int, float)):
        ts = float(raw_val)
        if ts > 1e12:
            ts /= 1000.0
        ist = dt.timezone(dt.timedelta(hours=5, minutes=30))
        return dt.datetime.fromtimestamp(ts, tz=ist).strftime("%Y-%m-%d")
    return str(raw_val)[:32]


def extract_items_from_raw(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)]
    if not isinstance(payload, dict):
        return []
    # Check monid --save wrapper vs -o raw output
    if "output" in payload and isinstance(payload["output"], (dict, list)):
        return extract_items_from_raw(payload["output"])
    if "data" in payload:
        data = payload["data"]
        if isinstance(data, list):
            return [x for x in data if isinstance(x, dict)]
        if isinstance(data, dict) and isinstance(data.get("items"), list):
            return [x for x in data["items"] if isinstance(x, dict)]
    if isinstance(payload.get("items"), list):
        return [x for x in payload["items"] if isinstance(x, dict)]
    if isinstance(payload.get("jobs"), list):
        return [x for x in payload["jobs"] if isinstance(x, dict)]
    if isinstance(payload.get("results"), list):
        return [x for x in payload["results"] if isinstance(x, dict)]
    return []


def normalize_linkedin_anyapi(item: dict[str, Any], gcc_list: list[str]) -> dict[str, Any] | None:
    job_id = str(item.get("id") or "").strip()
    title = str(item.get("title") or "").strip()
    if not job_id or not title:
        return None
    company_obj = item.get("company") if isinstance(item.get("company"), dict) else {}
    company_name = str(company_obj.get("name") or item.get("companyName") or "").strip()
    location = str(item.get("location") or item.get("city") or "").strip()
    if item.get("remote") and "remote" not in location.lower():
        location = f"{location} (Remote)".strip() if location else "Remote"
    jd_text = clean_html_text(str(item.get("descriptionText") or item.get("description") or ""))
    salary_obj = item.get("salary") if isinstance(item.get("salary"), dict) else {}
    salary_text = str(salary_obj.get("text") or "").strip()
    workplace_type = str(item.get("workplaceType") or ("remote" if item.get("remote") else "")).strip()
    exp_level = str(item.get("experienceLevel") or "").strip()

    combined_text = f"{title}\n{exp_level}\n{jd_text}"
    matched_skills = extract_skills(combined_text)
    exp_min, exp_max, exp_fit = parse_experience_years(combined_text)
    gcc = is_gcc_company(company_name, gcc_list)
    score = compute_match_score(title, location, jd_text, matched_skills, exp_fit, gcc)
    jd_email = extract_email_from_text(jd_text)

    return {
        "uid": f"linkedin:{job_id}",
        "job_id": job_id,
        "source": "LinkedIn",
        "title": title,
        "company": company_name,
        "company_website": str(company_obj.get("website") or "").strip(),
        "company_linkedin": str(company_obj.get("linkedinUrl") or "").strip(),
        "is_gcc": gcc,
        "location": location,
        "workplace_type": workplace_type,
        "experience_text": exp_level or (f"{exp_min}+ yrs" if exp_min else ""),
        "experience_min_years": exp_min,
        "experience_max_years": exp_max,
        "experience_fit": exp_fit,
        "salary": salary_text,
        "posted_at": format_timestamp(item.get("createdUtc")),
        "applicants": item.get("applicants"),
        "job_url": str(item.get("url") or "").strip(),
        "apply_url": str(item.get("applyUrl") or item.get("easyApplyUrl") or item.get("url") or "").strip(),
        "jd_text": jd_text,
        "matched_skills": matched_skills,
        "match_score": score,
        "recruiter_name": "",
        "recruiter_title": "",
        "recruiter_email": jd_email,
        "recruiter_phone": "",
        "recruiter_source": "JD Text" if jd_email else "",
    }


def normalize_naukri(item: dict[str, Any], gcc_list: list[str]) -> dict[str, Any] | None:
    job_id = str(item.get("id") or item.get("jobId") or "").strip()
    title = str(item.get("title") or "").strip()
    if not job_id or not title:
        return None
    company_name = str(item.get("company_name") or item.get("companyName") or "").strip()
    location = str(item.get("location") or "").strip()
    work_mode = str(item.get("work_mode") or "").strip()
    if work_mode and work_mode.lower() not in location.lower():
        location = f"{location} ({work_mode})".strip() if location else work_mode
    jd_text = clean_html_text(str(item.get("text") or item.get("description") or ""))
    skills_field = item.get("skills")
    if isinstance(skills_field, list):
        skills_str = ", ".join(str(s) for s in skills_field)
    else:
        skills_str = str(skills_field or "")
    exp_text = str(item.get("experience") or "").strip()
    salary = str(item.get("salary") or "").strip()
    currency = str(item.get("currency") or "").strip()
    if salary and currency and currency not in salary:
        salary = f"{salary} {currency}".strip()

    combined_text = f"{title}\n{exp_text}\n{skills_str}\n{jd_text}"
    matched_skills = extract_skills(combined_text)
    exp_min, exp_max, exp_fit = parse_experience_years(f"{exp_text}\n{jd_text}")
    gcc = is_gcc_company(company_name, gcc_list)
    score = compute_match_score(title, location, jd_text, matched_skills, exp_fit, gcc)

    emails = item.get("emails") if isinstance(item.get("emails"), list) else []
    primary_email = str(item.get("email") or (emails[0] if emails else "") or extract_email_from_text(jd_text) or "").strip()
    phone = str(item.get("phone") or "").strip()

    return {
        "uid": f"naukri:{job_id}",
        "job_id": job_id,
        "source": "Naukri",
        "title": title,
        "company": company_name,
        "company_website": "",
        "company_linkedin": "",
        "is_gcc": gcc,
        "location": location,
        "workplace_type": work_mode,
        "experience_text": exp_text,
        "experience_min_years": exp_min,
        "experience_max_years": exp_max,
        "experience_fit": exp_fit,
        "salary": salary,
        "posted_at": format_timestamp(item.get("posted_at")),
        "applicants": item.get("apply_count"),
        "job_url": str(item.get("url") or "").strip(),
        "apply_url": str(item.get("url") or "").strip(),
        "jd_text": jd_text or skills_str,
        "matched_skills": matched_skills,
        "match_score": score,
        "recruiter_name": "",
        "recruiter_title": "",
        "recruiter_email": primary_email,
        "recruiter_phone": phone,
        "recruiter_source": "Naukri Posting" if primary_email else "",
    }


def is_target_location_and_role(job: dict[str, Any]) -> bool:
    title_l = job["title"].lower()
    jd_l = (job.get("jd_text") or "").lower()
    loc_l = (job.get("location") or "").lower()
    wp_l = (job.get("workplace_type") or "").lower()

    role_ok = any(kw in title_l for kw in ROLE_KEYWORDS) or (
        "engineer" in title_l and len(job.get("matched_skills", [])) >= 2
    )
    if not role_ok:
        return False

    loc_ok = (
        "hyderabad" in loc_l
        or "remote" in loc_l
        or "remote" in wp_l
        or "wfh" in loc_l
        or "work from home" in loc_l
        or ("india" in loc_l and ("remote" in jd_l or job.get("is_gcc")))
    )
    return loc_ok


def ingest_files(files: list[Path], source_hint: str, filter_relevant: bool = True) -> dict[str, int]:
    gcc_list = load_gcc_set()
    existing_list: list[dict[str, Any]] = load_json(JOBS_PATH, [])
    by_uid: dict[str, dict[str, Any]] = {j["uid"]: j for j in existing_list}

    ts = now_ist_iso()
    today = today_ist_str()
    added = 0
    updated = 0
    skipped = 0

    for path in files:
        raw = load_json(path, {})
        items = extract_items_from_raw(raw)
        for item in items:
            src = source_hint
            if src == "auto":
                if "company_name" in item or "naukri" in str(item.get("url", "")).lower():
                    src = "naukri"
                else:
                    src = "linkedin"

            job = (
                normalize_naukri(item, gcc_list)
                if src == "naukri"
                else normalize_linkedin_anyapi(item, gcc_list)
            )
            if not job:
                skipped += 1
                continue

            if filter_relevant and not is_target_location_and_role(job):
                skipped += 1
                continue

            uid = job["uid"]
            if uid in by_uid:
                prev = by_uid[uid]
                # Preserve user tracking & enriched recruiter fields
                for keep_field in (
                    "status",
                    "draft_id",
                    "notes",
                    "first_seen_at",
                    "first_seen_date",
                    "applied_at",
                ):
                    if keep_field in prev:
                        job[keep_field] = prev[keep_field]
                if prev.get("recruiter_email") and not job.get("recruiter_email"):
                    job["recruiter_name"] = prev.get("recruiter_name", "")
                    job["recruiter_title"] = prev.get("recruiter_title", "")
                    job["recruiter_email"] = prev.get("recruiter_email", "")
                    job["recruiter_phone"] = prev.get("recruiter_phone", "")
                    job["recruiter_source"] = prev.get("recruiter_source", "")
                job["last_seen_at"] = ts
                by_uid[uid] = job
                updated += 1
            else:
                job["status"] = "New"
                job["draft_id"] = ""
                job["notes"] = ""
                job["first_seen_at"] = ts
                job["first_seen_date"] = today
                job["last_seen_at"] = ts
                by_uid[uid] = job
                added += 1

    all_jobs = sorted(
        by_uid.values(),
        key=lambda j: (j.get("match_score", 0), j.get("first_seen_at", "")),
        reverse=True,
    )
    save_json(JOBS_PATH, all_jobs)
    update_stats_and_dashboard(all_jobs, added, updated)
    return {"added": added, "updated": updated, "skipped": skipped, "total": len(all_jobs)}


def attach_recruiter(company: str, name: str, title: str, email: str, source: str, phone: str = "") -> int:
    jobs: list[dict[str, Any]] = load_json(JOBS_PATH, [])
    comp_l = company.strip().lower()
    count = 0
    for job in jobs:
        if job.get("company", "").strip().lower() == comp_l and not job.get("recruiter_email"):
            job["recruiter_name"] = name
            job["recruiter_title"] = title
            job["recruiter_email"] = email
            if phone:
                job["recruiter_phone"] = phone
            job["recruiter_source"] = source
            count += 1
    save_json(JOBS_PATH, jobs)
    update_stats_and_dashboard(jobs, 0, 0)
    return count


def set_job_status(uid: str, status: str, draft_id: str = "", notes: str = "") -> bool:
    jobs: list[dict[str, Any]] = load_json(JOBS_PATH, [])
    found = False
    for job in jobs:
        if job["uid"] == uid or job["job_id"] == uid:
            job["status"] = status
            if draft_id:
                job["draft_id"] = draft_id
            if notes:
                job["notes"] = notes
            if status.lower() == "applied" and not job.get("applied_at"):
                job["applied_at"] = now_ist_iso()
            found = True
    if found:
        save_json(JOBS_PATH, jobs)
        update_stats_and_dashboard(jobs, 0, 0)
    return found


def update_stats_and_dashboard(jobs: list[dict[str, Any]], added_now: int, updated_now: int) -> None:
    today = today_ist_str()
    stats: dict[str, Any] = load_json(STATS_PATH, {"daily": {}})
    daily = stats.setdefault("daily", {})

    today_jobs = [j for j in jobs if j.get("first_seen_date") == today]
    entry = daily.get(today, {})
    entry["date"] = today
    entry["new_jobs"] = len(today_jobs)
    entry["total_jobs"] = len(jobs)
    entry["gcc_jobs"] = sum(1 for j in jobs if j.get("is_gcc"))
    entry["with_email"] = sum(1 for j in jobs if j.get("recruiter_email"))
    entry["drafts_created"] = sum(1 for j in jobs if j.get("status") == "Draft Created")
    entry["applied"] = sum(1 for j in jobs if j.get("status") in {"Applied", "Interview", "Offer"})
    entry["last_updated"] = now_ist_iso()
    daily[today] = entry
    save_json(STATS_PATH, stats)

    runs_log: list[dict[str, Any]] = load_json(RUNS_LOG_PATH, [])
    if added_now or updated_now:
        runs_log.append(
            {
                "timestamp": now_ist_iso(),
                "added": added_now,
                "updated": updated_now,
                "total_jobs": len(jobs),
            }
        )
        runs_log = runs_log[-100:]
        save_json(RUNS_LOG_PATH, runs_log)

    profile = load_json(PROFILE_PATH, {})
    dashboard_payload = {
        "generated_at": now_ist_iso(),
        "profile": profile,
        "jobs": jobs,
        "daily_stats": sorted(daily.values(), key=lambda x: x["date"], reverse=True),
        "runs_log": list(reversed(runs_log[-20:])),
    }
    DASHBOARD_DIR.mkdir(parents=True, exist_ok=True)
    js_content = "window.JOB_TRACKER_DATA = " + json.dumps(dashboard_payload, indent=2, ensure_ascii=False) + ";\n"
    DASHBOARD_DATA_PATH.write_text(js_content, encoding="utf-8")


def export_csv(out_path: Path) -> int:
    jobs: list[dict[str, Any]] = load_json(JOBS_PATH, [])
    fields = [
        "uid",
        "job_id",
        "source",
        "title",
        "company",
        "is_gcc",
        "location",
        "experience_text",
        "match_score",
        "matched_skills",
        "recruiter_name",
        "recruiter_title",
        "recruiter_email",
        "status",
        "posted_at",
        "apply_url",
    ]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for job in jobs:
            row = {k: job.get(k, "") for k in fields}
            row["matched_skills"] = ", ".join(job.get("matched_skills", []))
            writer.writerow(row)
    return len(jobs)


def main() -> None:
    parser = argparse.ArgumentParser(description="Job Hunt Pipeline CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ing = sub.add_parser("ingest", help="Ingest raw Monid job JSON files")
    p_ing.add_argument("files", nargs="+", type=Path)
    p_ing.add_argument("--source", choices=["auto", "linkedin", "naukri"], default="auto")
    p_ing.add_argument("--no-filter", action="store_true")

    p_rec = sub.add_parser("attach-recruiter", help="Attach recruiter contact to matching company jobs")
    p_rec.add_argument("--company", required=True)
    p_rec.add_argument("--name", default="")
    p_rec.add_argument("--title", default="")
    p_rec.add_argument("--email", required=True)
    p_rec.add_argument("--phone", default="")
    p_rec.add_argument("--source", default="Monid")

    p_st = sub.add_parser("status", help="Update job status")
    p_st.add_argument("--uid", required=True)
    p_st.add_argument("--status", required=True)
    p_st.add_argument("--draft-id", default="")
    p_st.add_argument("--notes", default="")

    sub.add_parser("rebuild", help="Rebuild dashboard/data.js from jobs.json")

    p_csv = sub.add_parser("export-csv", help="Export jobs.json to CSV")
    p_csv.add_argument("-o", "--output", type=Path, default=DATA_DIR / "jobs.csv")

    args = parser.parse_args()
    if args.cmd == "ingest":
        res = ingest_files(args.files, args.source, filter_relevant=not args.no_filter)
        print(json.dumps(res, indent=2))
    elif args.cmd == "attach-recruiter":
        n = attach_recruiter(args.company, args.name, args.title, args.email, args.source, args.phone)
        print(json.dumps({"updated_jobs": n}))
    elif args.cmd == "status":
        ok = set_job_status(args.uid, args.status, args.draft_id, args.notes)
        print(json.dumps({"updated": ok}))
    elif args.cmd == "rebuild":
        jobs = load_json(JOBS_PATH, [])
        update_stats_and_dashboard(jobs, 0, 0)
        print(json.dumps({"rebuilt_jobs": len(jobs)}))
    elif args.cmd == "export-csv":
        n = export_csv(args.output)
        print(json.dumps({"exported": n, "path": str(args.output)}))


if __name__ == "__main__":
    main()
