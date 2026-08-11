#!/usr/bin/env python3
"""
Trend Radar — Multi-Topic Data Collector

A configurable multi-source scanner that works for ANY technology topic.
Queries come from profile JSON files in profiles/ so an LLM agent can
evolve them over time.

Sources:
  - arxiv        — paper search via arXiv API + feedparser
  - github       — repo search via GitHub Search API
  - github_awesome — commit history on curated awesome-lists
  - hackernews   — story search via HN Algolia API
  - reddit       — subreddit search via Reddit JSON API
  - huggingface  — community-voted daily papers
  - pypi         — download velocity for tracked packages

Usage:
  .venv/bin/python collector.py                            # default profile (ai-agents)
  .venv/bin/python collector.py --profile slm              # small language models
  .venv/bin/python collector.py --profile ai-agents --days 7 --save
  .venv/bin/python collector.py --profile slm --source arxiv
  .venv/bin/python collector.py --list-profiles            # show available profiles
"""

import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path

import feedparser
import requests

SCRIPT_DIR = Path(__file__).parent
PROFILES_DIR = SCRIPT_DIR / "profiles"
DEFAULT_PROFILE = "ai-agents"
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "Trend-Radar/2.0"})
REQUEST_TIMEOUT = 15


def load_profile(profile_name):
    path = PROFILES_DIR / f"{profile_name}.json"
    if not path.exists():
        print(f"Error: profile '{profile_name}' not found at {path}", file=sys.stderr)
        print(f"Available profiles: {list_profiles()}", file=sys.stderr)
        sys.exit(1)
    with open(path) as f:
        return json.load(f)


def list_profiles():
    if not PROFILES_DIR.exists():
        return []
    return [p.stem for p in sorted(PROFILES_DIR.glob("*.json"))]


def is_related(text, keywords):
    text_lower = text.lower()
    return any(kw.lower() in text_lower for kw in keywords)


# ---------------------------------------------------------------------------
# Source: arXiv
# ---------------------------------------------------------------------------

def fetch_arxiv(days, config):
    cfg = config.get("arxiv", {})
    categories = cfg.get("categories", ["cs.AI"])
    title_terms = cfg.get("title_terms", ["machine learning"])
    max_per_cat = cfg.get("max_per_category", 30)
    results = []

    title_query = " OR ".join(f"ti:{t}" for t in title_terms)

    for cat in categories:
        query = f"cat:{cat} AND ({title_query})"
        params = {
            "search_query": query,
            "sortBy": "submittedDate",
            "sortOrder": "descending",
            "max_results": max_per_cat,
        }
        try:
            resp = SESSION.get("http://export.arxiv.org/api/query", params=params, timeout=REQUEST_TIMEOUT)
            feed = feedparser.parse(resp.text)
            cutoff = datetime.now(timezone.utc) - timedelta(days=days)

            for entry in feed.entries:
                published = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
                if published < cutoff:
                    continue
                results.append({
                    "source": "arxiv",
                    "category": cat,
                    "title": entry.title.replace("\n", " ").strip(),
                    "url": entry.link,
                    "published": published.isoformat(),
                    "summary": entry.summary[:300].replace("\n", " ").strip(),
                    "authors": [a.get("name", "") for a in entry.get("authors", [])[:5]],
                })
        except Exception as e:
            results.append({"source": "arxiv", "error": f"{cat}: {e}"})
        time.sleep(1)

    return _dedup(results, key_fn=lambda r: r.get("url", ""))


# ---------------------------------------------------------------------------
# Source: GitHub
# ---------------------------------------------------------------------------

def fetch_github(days, config):
    cfg = config.get("github", {})
    queries = cfg.get("queries", [])
    keywords = cfg.get("keywords", [])
    date_since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    results = []

    headers = {"Accept": "application/vnd.github.v3+json"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"token {token}"

    for query in queries:
        params = {
            "q": f"{query} created:>{date_since}",
            "sort": "stars",
            "order": "desc",
            "per_page": 15,
        }
        try:
            resp = SESSION.get("https://api.github.com/search/repositories",
                               params=params, headers=headers, timeout=REQUEST_TIMEOUT)
            if resp.status_code == 200:
                for repo in resp.json().get("items", []):
                    text = f"{repo['name']} {repo.get('description', '')}"
                    if not keywords or is_related(text, keywords):
                        results.append({
                            "source": "github",
                            "type": "new_repo",
                            "name": repo["full_name"],
                            "url": repo["html_url"],
                            "description": (repo.get("description") or "")[:200],
                            "stars": repo["stargazers_count"],
                            "created": repo["created_at"],
                            "language": repo.get("language"),
                        })
            elif resp.status_code == 403:
                results.append({"source": "github", "error": "rate limited (set GITHUB_TOKEN)"})
                break
        except Exception as e:
            results.append({"source": "github", "error": str(e)})
        time.sleep(2)

    return _dedup(results, key_fn=lambda r: r.get("name", ""))


def fetch_github_awesome(days, config):
    cfg = config.get("github_awesome", {})
    repos = cfg.get("repos", [])
    if not repos:
        return []
    date_since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    results = []

    headers = {"Accept": "application/vnd.github.v3+json"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"token {token}"

    for repo in repos:
        try:
            resp = SESSION.get(f"https://api.github.com/repos/{repo}/commits",
                               params={"since": date_since, "per_page": 10},
                               headers=headers, timeout=REQUEST_TIMEOUT)
            if resp.status_code == 200:
                for c in resp.json():
                    msg = c.get("commit", {}).get("message", "")
                    results.append({
                        "source": "github_awesome",
                        "repo": repo,
                        "message": msg[:200],
                        "date": c.get("commit", {}).get("committer", {}).get("date", ""),
                        "url": c.get("html_url", ""),
                    })
        except Exception as e:
            results.append({"source": "github_awesome", "error": f"{repo}: {e}"})
        time.sleep(1)

    return results


# ---------------------------------------------------------------------------
# Source: Hacker News
# ---------------------------------------------------------------------------

def fetch_hackernews(days, config):
    cfg = config.get("hackernews", {})
    queries = cfg.get("queries", [])
    keywords = cfg.get("keywords", [])
    min_points = cfg.get("min_points", 10)
    if not queries:
        return []
    results = []
    cutoff_ts = int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp())

    for i, query in enumerate(queries):
        hits_per = 30 if i == 0 else 15
        try:
            resp = SESSION.get("https://hn.algolia.com/api/v1/search", params={
                "query": query,
                "tags": "story",
                "numericFilters": f"created_at_i>{cutoff_ts}",
                "hitsPerPage": hits_per,
            }, timeout=REQUEST_TIMEOUT)
            if resp.status_code == 200:
                for hit in resp.json().get("hits", []):
                    title = hit.get("title", "")
                    points = hit.get("points", 0)
                    if points >= min_points and (not keywords or is_related(title, keywords) or points > 50):
                        results.append({
                            "source": "hackernews",
                            "title": title,
                            "url": hit.get("url", f"https://news.ycombinator.com/item?id={hit['objectID']}"),
                            "points": points,
                            "comments": hit.get("num_comments", 0),
                            "date": hit.get("created_at", ""),
                        })
        except Exception as e:
            results.append({"source": "hackernews", "error": f"{query}: {e}"})
        time.sleep(0.5)

    return _dedup(results, key_fn=lambda r: r.get("url", ""))


# ---------------------------------------------------------------------------
# Source: Reddit
# ---------------------------------------------------------------------------

def fetch_reddit(days, config):
    cfg = config.get("reddit", {})
    subreddits = cfg.get("subreddits", [])
    query = cfg.get("query", "")
    min_upvotes = cfg.get("min_upvotes", 10)
    if not subreddits or not query:
        return []
    results = []

    for sub in subreddits:
        params = {
            "q": query,
            "restrict_sr": "on",
            "sort": "top",
            "t": "month" if days > 7 else "week",
            "limit": 25,
        }
        try:
            resp = SESSION.get(f"https://old.reddit.com/r/{sub}/search.json",
                               params=params, timeout=REQUEST_TIMEOUT)
            if resp.status_code == 200:
                cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).timestamp()
                for post in resp.json().get("data", {}).get("children", []):
                    d = post.get("data", {})
                    if d.get("created_utc", 0) < cutoff:
                        continue
                    if d.get("ups", 0) < min_upvotes:
                        continue
                    results.append({
                        "source": "reddit",
                        "subreddit": sub,
                        "title": d.get("title", ""),
                        "url": f"https://reddit.com{d.get('permalink', '')}",
                        "upvotes": d.get("ups", 0),
                        "comments": d.get("num_comments", 0),
                        "date": datetime.fromtimestamp(d.get("created_utc", 0), tz=timezone.utc).isoformat(),
                    })
            elif resp.status_code == 429:
                results.append({"source": "reddit", "error": f"r/{sub}: rate limited"})
        except Exception as e:
            results.append({"source": "reddit", "error": f"r/{sub}: {e}"})
        time.sleep(2)

    return results


# ---------------------------------------------------------------------------
# Source: Hugging Face Daily Papers
# ---------------------------------------------------------------------------

def fetch_huggingface(days, config):
    cfg = config.get("huggingface", {})
    keywords = cfg.get("keywords", [])
    if not keywords:
        return []
    results = []

    try:
        resp = SESSION.get("https://huggingface.co/api/daily_papers",
                           params={"limit": 50}, timeout=REQUEST_TIMEOUT)
        if resp.status_code == 200:
            for paper in resp.json():
                title = paper.get("title", paper.get("paper", {}).get("title", ""))
                summary = paper.get("paper", {}).get("summary", "")
                if not is_related(f"{title} {summary}", keywords):
                    continue
                paper_id = paper.get("paper", {}).get("id", "")
                results.append({
                    "source": "huggingface",
                    "title": title,
                    "url": f"https://huggingface.co/papers/{paper_id}" if paper_id else "",
                    "upvotes": paper.get("paper", {}).get("upvotes", 0),
                    "published": paper.get("publishedAt", paper.get("paper", {}).get("publishedAt", "")),
                    "summary": summary[:300],
                })
    except Exception as e:
        results.append({"source": "huggingface", "error": str(e)})

    return results


# ---------------------------------------------------------------------------
# Source: PyPI download velocity
# ---------------------------------------------------------------------------

def fetch_pypi(days, config):
    cfg = config.get("pypi", {})
    packages = cfg.get("packages", [])
    if not packages:
        return []
    results = []

    for pkg in packages:
        try:
            resp = SESSION.get(f"https://pypistats.org/api/packages/{pkg}/recent",
                               timeout=REQUEST_TIMEOUT)
            if resp.status_code == 200:
                data = resp.json().get("data", {})
                results.append({
                    "source": "pypi_downloads",
                    "package": pkg,
                    "last_day": data.get("last_day", 0),
                    "last_week": data.get("last_week", 0),
                    "last_month": data.get("last_month", 0),
                })
            elif resp.status_code == 429:
                results.append({"source": "pypi_downloads", "error": f"{pkg}: rate limited"})
                time.sleep(3)
                continue
        except Exception as e:
            results.append({"source": "pypi_downloads", "error": f"{pkg}: {e}"})
        time.sleep(1)

    return results


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _dedup(results, key_fn):
    seen = set()
    out = []
    for r in results:
        if "error" in r:
            out.append(r)
            continue
        key = key_fn(r)
        if key and key not in seen:
            seen.add(key)
            out.append(r)
    return out


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

SOURCE_MAP = {
    "arxiv": fetch_arxiv,
    "github": fetch_github,
    "github_awesome": fetch_github_awesome,
    "hackernews": fetch_hackernews,
    "reddit": fetch_reddit,
    "huggingface": fetch_huggingface,
    "pypi": fetch_pypi,
}


def collect(days=14, sources=None, config=None, profile_name="unknown"):
    if config is None:
        config = {}
    if sources is None:
        sources = list(SOURCE_MAP.keys())

    all_results = {}
    errors = []

    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {}
        for name in sources:
            fn = SOURCE_MAP.get(name)
            if not fn:
                errors.append(f"Unknown source: {name}")
                continue
            futures[pool.submit(fn, days, config)] = name

        for future in as_completed(futures):
            name = futures[future]
            try:
                data = future.result()
                source_errors = [d for d in data if "error" in d]
                source_data = [d for d in data if "error" not in d]
                all_results[name] = source_data
                for e in source_errors:
                    errors.append(f"{name}: {e['error']}")
            except Exception as e:
                errors.append(f"{name}: {e}")

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "profile": profile_name,
        "period_days": days,
        "sources_queried": sources,
        "errors": errors,
        "stats": {name: len(items) for name, items in all_results.items()},
        "data": all_results,
    }


def main():
    parser = argparse.ArgumentParser(description="Trend Radar — Multi-Topic Data Collector")
    parser.add_argument("--profile", type=str, default=DEFAULT_PROFILE,
                        help=f"Profile name (default: {DEFAULT_PROFILE}). See profiles/ directory.")
    parser.add_argument("--days", type=int, default=14, help="Lookback period (default: 14)")
    parser.add_argument("--save", action="store_true", help="Save to reports/<profile>/raw/")
    parser.add_argument("--source", type=str, help="Single source to query")
    parser.add_argument("--list-profiles", action="store_true", help="List available profiles and exit")
    args = parser.parse_args()

    if args.list_profiles:
        profiles = list_profiles()
        if profiles:
            for p in profiles:
                marker = " (default)" if p == DEFAULT_PROFILE else ""
                print(f"  {p}{marker}")
        else:
            print("  No profiles found. Create one in profiles/")
        sys.exit(0)

    config = load_profile(args.profile)
    sources = [args.source] if args.source else None
    report = collect(days=args.days, sources=sources, config=config, profile_name=args.profile)

    if args.save:
        report_dir = SCRIPT_DIR / "reports" / args.profile / "raw"
        report_dir.mkdir(parents=True, exist_ok=True)
        date_str = datetime.now().strftime("%Y-%m-%d")
        out_path = report_dir / f"{date_str}.json"
        with open(out_path, "w") as f:
            json.dump(report, f, indent=2)
        print(f"Saved to {out_path}", file=sys.stderr)

    json.dump(report, sys.stdout, indent=2)


if __name__ == "__main__":
    main()
