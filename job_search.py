"""Fetches job postings from free, ban-risk-free public APIs.
No scraping, no login sessions -> nothing here can get an account banned.
"""

import requests

from config import (
    MAX_RESULTS_PER_SOURCE,
    ADZUNA_APP_ID, ADZUNA_APP_KEY, ADZUNA_COUNTRY,
    USE_REMOTIVE, USE_REMOTEOK, USE_ADZUNA,
)


def fetch_adzuna(keyword: str, location: str):
    """https://developer.adzuna.com/ - free tier, no card needed."""
    if not (USE_ADZUNA and ADZUNA_APP_ID and ADZUNA_APP_KEY):
        return []
    url = f"https://api.adzuna.com/v1/api/jobs/{ADZUNA_COUNTRY}/search/1"
    params = {
        "app_id": ADZUNA_APP_ID,
        "app_key": ADZUNA_APP_KEY,
        "what": keyword,
        "where": location,
        "results_per_page": MAX_RESULTS_PER_SOURCE,
        "content-type": "application/json",
    }
    try:
        r = requests.get(url, params=params, timeout=15)
        r.raise_for_status()
        results = r.json().get("results", [])
    except requests.RequestException as e:
        print(f"[Adzuna] error: {e}")
        return []

    jobs = []
    for j in results:
        jobs.append({
            "job_id": f"adzuna_{j.get('id')}",
            "title": j.get("title", "").strip(),
            "company": (j.get("company") or {}).get("display_name", "Unknown"),
            "location": (j.get("location") or {}).get("display_name", ""),
            "description": j.get("description", ""),
            "url": j.get("redirect_url", ""),
            "source": "adzuna",
        })
    return jobs


def fetch_remotive(keyword: str):
    """https://remotive.com/api/remote-jobs - fully public, no key needed."""
    if not USE_REMOTIVE:
        return []
    url = "https://remotive.com/api/remote-jobs"
    try:
        r = requests.get(url, params={"search": keyword}, timeout=15)
        r.raise_for_status()
        results = r.json().get("jobs", [])[:MAX_RESULTS_PER_SOURCE]
    except requests.RequestException as e:
        print(f"[Remotive] error: {e}")
        return []

    jobs = []
    for j in results:
        jobs.append({
            "job_id": f"remotive_{j.get('id')}",
            "title": j.get("title", "").strip(),
            "company": j.get("company_name", "Unknown"),
            "location": j.get("candidate_required_location", "Remote"),
            "description": j.get("description", ""),
            "url": j.get("url", ""),
            "source": "remotive",
        })
    return jobs


def fetch_remoteok(keyword: str):
    """https://remoteok.com/api - public JSON, no key needed."""
    if not USE_REMOTEOK:
        return []
    url = "https://remoteok.com/api"
    headers = {"User-Agent": "Mozilla/5.0 (job-search-agent)"}
    try:
        r = requests.get(url, headers=headers, timeout=15)
        r.raise_for_status()
        results = r.json()
    except requests.RequestException as e:
        print(f"[RemoteOK] error: {e}")
        return []

    keyword_lower = keyword.lower()
    jobs = []
    for j in results:
        if not isinstance(j, dict) or "id" not in j:
            continue  # first item is a metadata blob, skip it
        title = j.get("position", "")
        if keyword_lower not in title.lower() and keyword_lower not in (j.get("tags") or []):
            continue
        jobs.append({
            "job_id": f"remoteok_{j.get('id')}",
            "title": title,
            "company": j.get("company", "Unknown"),
            "location": j.get("location", "Remote"),
            "description": j.get("description", ""),
            "url": j.get("url", ""),
            "source": "remoteok",
        })
        if len(jobs) >= MAX_RESULTS_PER_SOURCE:
            break
    return jobs


def search_jobs_for_domain(domain: dict):
    """Runs the search for ONE domain's sub-agent using its own keywords/location."""
    all_jobs = []
    location = domain.get("location", "")
    for kw in domain["keywords"]:
        all_jobs += fetch_adzuna(kw, location)
        all_jobs += fetch_remotive(kw)
        all_jobs += fetch_remoteok(kw)

    # de-dupe within this run by job_id, tag each job with its owning domain
    seen = set()
    unique = []
    for j in all_jobs:
        if j["job_id"] not in seen:
            seen.add(j["job_id"])
            j["domain"] = domain["id"]
            unique.append(j)
    return unique
