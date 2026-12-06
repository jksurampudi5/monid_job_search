#!/usr/bin/env python3
"""
Generates personalized Markdown email bodies in outbox/ for jobs that have a
recruiter_email and status == "New", and prints the exact `gmail mutate create-draft`
commands (or JSON manifest) to create Gmail drafts with the user's resume attached.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
OUTBOX_DIR = ROOT_DIR / "outbox"
CONFIG_DIR = ROOT_DIR / "config"

JOBS_PATH = DATA_DIR / "jobs.json"
PROFILE_PATH = CONFIG_DIR / "profile.json"
MANIFEST_PATH = OUTBOX_DIR / "draft_queue.json"


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def main() -> None:
    profile = load_json(PROFILE_PATH, {})
    cand = profile.get("candidate", {})
    full_name = cand.get("full_name")
    resume_path = cand.get("resume_path")

    if not full_name or not resume_path:
        print(
            json.dumps(
                {
                    "ready": False,
                    "reason": "Missing candidate full_name or resume_path in config/profile.json",
                },
                indent=2,
            )
        )
        return

    jobs: list[dict[str, Any]] = load_json(JOBS_PATH, [])
    OUTBOX_DIR.mkdir(parents=True, exist_ok=True)
    queue: list[dict[str, Any]] = []

    exp_years = profile.get("experience_years_user") or "3+"
    notice = cand.get("notice_period") or "Available to discuss"
    phone = cand.get("phone") or ""
    linkedin_url = cand.get("linkedin_url") or ""

    for job in jobs:
        if job.get("status") != "New" or not job.get("recruiter_email"):
            continue

        uid = job["uid"]
        safe_id = uid.replace(":", "_")
        body_path = OUTBOX_DIR / f"{safe_id}.md"
        rec_name = job.get("recruiter_name") or "Hiring Team"
        company = job.get("company") or "your team"
        title = job.get("title") or "AWS Data Engineer"
        job_id = job.get("job_id") or ""
        matched = ", ".join(job.get("matched_skills", [])[:8]) or "Snowflake, dbt, Airflow, Python, PySpark, Databricks, AWS (S3, Glue, Lambda)"

        sig_lines = [full_name]
        if phone:
            sig_lines.append(f"Phone: {phone}")
        if linkedin_url:
            sig_lines.append(f"LinkedIn: {linkedin_url}")
        sig_lines.append(f"Location: {cand.get('current_location') or 'Hyderabad'}")
        sig_lines.append(f"Notice Period: {notice}")

        body = (
            f"Hi {rec_name},\n\n"
            f"I hope you are doing well. I came across the **{title}** opening at **{company}** "
            f"(Job ID: `{job_id}`) and wanted to reach out directly with my resume attached.\n\n"
            f"I have **{exp_years} years of experience** as a Data Engineer building production ETL/ELT data pipelines "
            f"and cloud data platforms, with hands-on expertise in **{matched}**.\n\n"
            f"I would welcome the opportunity to connect for a quick conversation regarding this role.\n\n"
            f"Best regards,  \n"
            + "  \n".join(sig_lines)
            + "\n"
        )
        body_path.write_text(body, encoding="utf-8")

        subject = f"Application for {title} (Job ID: {job_id}) - {full_name} ({exp_years} Yrs Exp)"
        queue.append(
            {
                "uid": uid,
                "to": job["recruiter_email"],
                "subject": subject,
                "body_file": str(body_path),
                "resume_path": resume_path,
            }
        )

    MANIFEST_PATH.write_text(json.dumps(queue, indent=2), encoding="utf-8")
    print(json.dumps({"ready": True, "drafts_queued": len(queue), "manifest": str(MANIFEST_PATH)}, indent=2))


if __name__ == "__main__":
    main()
