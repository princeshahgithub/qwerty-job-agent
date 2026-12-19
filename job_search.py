import html
import re
from datetime import datetime, timedelta, timezone

import requests

from config import (
    ADZUNA_APP_ID,
    ADZUNA_APP_KEY,
    ADZUNA_COUNTRY,
    DAYS_BACK,
    MAX_RESULTS_PER_SOURCE,
    USE_ADZUNA,
    USE_REMOTEOK,
    USE_REMOTIVE,
)


def strip_html(text):
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", text or "")
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def _recent(value, days_back=DAYS_BACK):
    if not value:
        return True
    try:
        if isinstance(value, (int, float)):
            posted = datetime.fromtimestamp(value, tz=timezone.utc)
        else:
            posted = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            if posted.tzinfo is None:
                posted = posted.replace(tzinfo=timezone.utc)
    except (ValueError, OverflowError, OSError):
        return True
    return posted >= datetime.now(timezone.utc) - timedelta(days=days_back)


def _job(job_id, title, company, location, description, url, source):
    return {
        "job_id": job_id,
        "title": strip_html(title),
        "company": strip_html(company) or "Unknown",
        "location": strip_html(location),
        "description": strip_html(description),
        "url": url or "",
        "source": source,
    }


def fetch_adzuna(keyword, location):
    if not (USE_ADZUNA and ADZUNA_APP_ID and ADZUNA_APP_KEY):
        return []
    url = f"https://api.adzuna.com/v1/api/jobs/{ADZUNA_COUNTRY}/search/1"
    params = {
        "app_id": ADZUNA_APP_ID,
        "app_key": ADZUNA_APP_KEY,
        "what": keyword,
        "where": location,
        "results_per_page": MAX_RESULTS_PER_SOURCE,
        "max_days_old": DAYS_BACK,
        "content-type": "application/json",
    }
    try:
        response = requests.get(url, params=params, timeout=15)
        response.raise_for_status()
        results = response.json().get("results", [])
    except (requests.RequestException, ValueError) as error:
        print(f"[Adzuna] error: {error}")
        return []
    return [
        _job(
            f"adzuna_{item.get('id')}",
            item.get("title", ""),
            (item.get("company") or {}).get("display_name", "Unknown"),
            (item.get("location") or {}).get("display_name", ""),
            item.get("description", ""),
            item.get("redirect_url", ""),
            "adzuna",
        )
        for item in results if _recent(item.get("created"))
    ]


def fetch_remotive(keyword):
    if not USE_REMOTIVE:
        return []
    try:
        response = requests.get(
            "https://remotive.com/api/remote-jobs",
            params={"search": keyword},
            timeout=15,
        )
        response.raise_for_status()
        results = response.json().get("jobs", [])[:MAX_RESULTS_PER_SOURCE]
    except (requests.RequestException, ValueError) as error:
        print(f"[Remotive] error: {error}")
        return []
    return [
        _job(
            f"remotive_{item.get('id')}",
            item.get("title", ""),
            item.get("company_name", "Unknown"),
            item.get("candidate_required_location", "Remote"),
            item.get("description", ""),
            item.get("url", ""),
            "remotive",
        )
        for item in results if _recent(item.get("publication_date"))
    ]


def _keyword_matches(keyword, title, tags):
    words = [word for word in re.findall(r"[a-z0-9+#]+", keyword.lower()) if len(word) > 1]
    haystack = f"{title} {' '.join(tags or [])}".lower()
    return bool(words) and all(word in haystack for word in words)


def fetch_remoteok(keyword):
    if not USE_REMOTEOK:
        return []
    try:
        response = requests.get(
            "https://remoteok.com/api",
            headers={"User-Agent": "Mozilla/5.0 (job-search-agent)"},
            timeout=15,
        )
        response.raise_for_status()
        results = response.json()
    except (requests.RequestException, ValueError) as error:
        print(f"[RemoteOK] error: {error}")
        return []
    jobs = []
    for item in results:
        if not isinstance(item, dict) or "id" not in item:
            continue
        if not _recent(item.get("date") or item.get("epoch")):
            continue
        title = item.get("position", "")
        if not _keyword_matches(keyword, title, item.get("tags") or []):
            continue
        jobs.append(_job(
            f"remoteok_{item.get('id')}",
            title,
            item.get("company", "Unknown"),
            item.get("location", "Remote"),
            item.get("description", ""),
            item.get("url", ""),
            "remoteok",
        ))
        if len(jobs) >= MAX_RESULTS_PER_SOURCE:
            break
    return jobs


def search_jobs_for_domain(domain):
    all_jobs = []
    location = domain.get("location", "")
    for keyword in domain["keywords"]:
        all_jobs += fetch_adzuna(keyword, location)
        all_jobs += fetch_remotive(keyword)
        all_jobs += fetch_remoteok(keyword)
    seen = set()
    unique = []
    for job in all_jobs:
        if job["job_id"] not in seen:
            seen.add(job["job_id"])
            job["domain"] = domain["id"]
            unique.append(job)
    return unique
