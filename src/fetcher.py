"""Fetch papers from arXiv and OpenAlex APIs."""

import time
import logging
import urllib.parse
from datetime import datetime, timezone
from typing import List, Optional

import requests
import feedparser

from src.scorer import score_paper, compute_title_hash

logger = logging.getLogger(__name__)

ARXIV_API = "http://export.arxiv.org/api/query"
OPENALEX_API = "https://api.openalex.org/works"


def fetch_all_papers(config: dict, since_date: datetime) -> List[dict]:
    """Fetch, normalize, score, and deduplicate papers from all enabled sources."""
    papers: dict[str, dict] = {}  # paper_id → paper

    if config["sources"]["arxiv"]["enabled"]:
        for paper in _fetch_arxiv(config, since_date):
            papers.setdefault(paper["paper_id"], paper)

    if config["sources"]["openalex"]["enabled"]:
        for paper in _fetch_openalex(config, since_date):
            # Prefer arXiv version if we already have it via DOI
            doi = paper.get("doi")
            if doi and any(p.get("doi") == doi for p in papers.values()):
                continue
            papers.setdefault(paper["paper_id"], paper)

    result = list(papers.values())
    logger.info(f"Total unique papers fetched: {len(result)}")
    return result


# ---------------------------------------------------------------------------
# arXiv
# ---------------------------------------------------------------------------

def _fetch_arxiv(config: dict, since_date: datetime) -> List[dict]:
    arxiv_cfg = config["sources"]["arxiv"]
    categories = arxiv_cfg.get("categories", [])
    max_results = arxiv_cfg.get("max_results", 200)

    # Build category filter
    cat_filter = " OR ".join(f"cat:{c}" for c in categories)

    # Date range — arXiv uses YYYYMMDDHHmmss UTC
    since_str = since_date.strftime("%Y%m%d%H%M%S")
    now_str = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    date_filter = f"submittedDate:[{since_str} TO {now_str}]"

    # Combine: (categories) AND (date range)
    query = f"({cat_filter}) AND {date_filter}"

    params = {
        "search_query": query,
        "start": 0,
        "max_results": max_results,
        "sortBy": "submittedDate",
        "sortOrder": "descending",
    }

    url = f"{ARXIV_API}?{urllib.parse.urlencode(params)}"
    logger.info(f"arXiv query: {url}")

    try:
        feed = feedparser.parse(url)
    except Exception as e:
        logger.error(f"arXiv fetch failed: {e}")
        return []

    papers = []
    for entry in feed.entries:
        try:
            paper = _parse_arxiv_entry(entry)
            score_paper(paper, config)
            papers.append(paper)
        except Exception as e:
            logger.warning(f"Failed to parse arXiv entry: {e}")

    # Author searches (if configured)
    author_papers = _fetch_arxiv_authors(config, since_date, cat_filter, now_str)
    seen_ids = {p["paper_id"] for p in papers}
    for p in author_papers:
        if p["paper_id"] not in seen_ids:
            papers.append(p)

    logger.info(f"arXiv: {len(papers)} papers fetched")
    return papers


def _fetch_arxiv_authors(config, since_date, cat_filter, now_str):
    """Fetch papers by configured authors from arXiv."""
    authors = config.get("authors", [])
    if not authors:
        return []

    since_str = since_date.strftime("%Y%m%d%H%M%S")
    papers = []

    for author in authors:
        query = f'au:"{author}" AND submittedDate:[{since_str} TO {now_str}]'
        params = {
            "search_query": query,
            "start": 0,
            "max_results": 50,
            "sortBy": "submittedDate",
            "sortOrder": "descending",
        }
        url = f"{ARXIV_API}?{urllib.parse.urlencode(params)}"
        time.sleep(3)  # arXiv rate limit between requests
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries:
                paper = _parse_arxiv_entry(entry)
                paper["author_match"] = author
                score_paper(paper, config)
                # Boost score for tracked authors
                paper["relevance_score"] = min(paper["relevance_score"] + 0.20, 1.0)
                papers.append(paper)
        except Exception as e:
            logger.warning(f"arXiv author fetch failed for '{author}': {e}")

    return papers


def _parse_arxiv_entry(entry) -> dict:
    arxiv_id = entry.id.split("/abs/")[-1]
    doi = None
    pdf_url = None

    for link in getattr(entry, "links", []):
        if link.get("type") == "application/pdf":
            pdf_url = link.get("href")
        if "doi" in link.get("href", ""):
            doi = link.get("href")

    authors = [a.name for a in getattr(entry, "authors", [])]
    categories = [tag.term for tag in getattr(entry, "tags", [])]

    pub_date = ""
    if hasattr(entry, "published_parsed") and entry.published_parsed:
        pub_date = datetime(*entry.published_parsed[:3]).strftime("%Y-%m-%d")

    title = entry.title.strip().replace("\n", " ")
    abstract = entry.summary.strip().replace("\n", " ")

    return {
        "paper_id": f"arxiv:{arxiv_id}",
        "source": "arXiv",
        "doi": doi,
        "title": title,
        "abstract": abstract,
        "authors": authors,
        "published_date": pub_date,
        "categories": categories,
        "url": entry.id,
        "pdf_url": pdf_url,
        "relevance_score": 0.0,
        "matched_terms": [],
        "author_match": None,
        "title_hash": compute_title_hash(title),
    }


# ---------------------------------------------------------------------------
# OpenAlex
# ---------------------------------------------------------------------------

def _fetch_openalex(config: dict, since_date: datetime) -> List[dict]:
    oa_cfg = config["sources"]["openalex"]
    max_results = oa_cfg.get("max_results", 200)
    concept_ids = oa_cfg.get("concept_ids", [])

    if not concept_ids:
        logger.warning("No OpenAlex concept IDs configured — skipping")
        return []

    since_str = since_date.strftime("%Y-%m-%d")
    today_str = datetime.now().strftime("%Y-%m-%d")

    concept_filter = "|".join(concept_ids)
    filter_str = (
        f"concepts.id:{concept_filter},"
        f"from_publication_date:{since_str},"
        f"to_publication_date:{today_str},"
        "type:article"
    )

    # Get sender email from config for polite pool
    sender_email = config.get("email", {}).get("sender_email", "scout@example.com")

    papers = []
    page = 1
    fetched = 0

    while fetched < max_results:
        per_page = min(200, max_results - fetched)
        params = {
            "filter": filter_str,
            "select": (
                "id,title,abstract_inverted_index,authorships,"
                "publication_date,concepts,doi,primary_location,open_access"
            ),
            "sort": "publication_date:desc",
            "per-page": per_page,
            "page": page,
            "mailto": sender_email,
        }

        try:
            resp = requests.get(
                OPENALEX_API,
                params=params,
                headers={"User-Agent": f"Scout/1.0 (mailto:{sender_email})"},
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception as e:
            logger.error(f"OpenAlex fetch failed (page {page}): {e}")
            break

        results = data.get("results", [])
        if not results:
            break

        for work in results:
            try:
                paper = _parse_openalex_work(work)
                score_paper(paper, config)
                papers.append(paper)
            except Exception as e:
                logger.warning(f"Failed to parse OpenAlex work: {e}")

        fetched += len(results)
        total = data.get("meta", {}).get("count", 0)
        logger.debug(f"OpenAlex page {page}: {len(results)} results (total: {total})")

        if fetched >= total or len(results) < per_page:
            break
        page += 1

    # Also fetch by author name if configured
    author_papers = _fetch_openalex_authors(config, since_str, today_str, sender_email)
    seen_ids = {p["paper_id"] for p in papers}
    for p in author_papers:
        if p["paper_id"] not in seen_ids:
            papers.append(p)

    logger.info(f"OpenAlex: {len(papers)} papers fetched")
    return papers


def _fetch_openalex_authors(config, since_str, today_str, sender_email) -> List[dict]:
    authors = config.get("authors", [])
    if not authors:
        return []

    papers = []
    for author in authors:
        params = {
            "filter": (
                f"author.display_name.search:{urllib.parse.quote(author)},"
                f"from_publication_date:{since_str},"
                f"to_publication_date:{today_str},"
                "type:article"
            ),
            "select": (
                "id,title,abstract_inverted_index,authorships,"
                "publication_date,concepts,doi,primary_location"
            ),
            "sort": "publication_date:desc",
            "per-page": 50,
            "mailto": sender_email,
        }
        try:
            resp = requests.get(
                OPENALEX_API,
                params=params,
                headers={"User-Agent": f"Scout/1.0 (mailto:{sender_email})"},
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()
            for work in data.get("results", []):
                paper = _parse_openalex_work(work)
                paper["author_match"] = author
                score_paper(paper, config)
                paper["relevance_score"] = min(paper["relevance_score"] + 0.20, 1.0)
                papers.append(paper)
        except Exception as e:
            logger.warning(f"OpenAlex author fetch failed for '{author}': {e}")

    return papers


def _parse_openalex_work(work: dict) -> dict:
    doi = work.get("doi")
    if doi:
        doi = doi.replace("https://doi.org/", "")

    title = (work.get("title") or "").strip()

    abstract = _reconstruct_abstract(work.get("abstract_inverted_index") or {})

    authors = [
        a["author"]["display_name"]
        for a in work.get("authorships", [])
        if a.get("author") and a["author"].get("display_name")
    ][:10]

    pub_date = work.get("publication_date") or ""

    categories = [
        c["display_name"]
        for c in work.get("concepts", [])
        if c.get("display_name")
    ]

    loc = work.get("primary_location") or {}
    landing_url = loc.get("landing_page_url") or ""
    url = f"https://doi.org/{doi}" if doi else landing_url

    oa_id = work.get("id", "").replace("https://openalex.org/", "")

    return {
        "paper_id": f"openalex:{oa_id}",
        "source": "OpenAlex",
        "doi": doi,
        "title": title,
        "abstract": abstract,
        "authors": authors,
        "published_date": pub_date,
        "categories": categories,
        "url": url,
        "pdf_url": (work.get("open_access") or {}).get("oa_url"),
        "relevance_score": 0.0,
        "matched_terms": [],
        "author_match": None,
        "title_hash": compute_title_hash(title),
    }


def _reconstruct_abstract(inverted_index: dict) -> str:
    if not inverted_index:
        return ""
    positions = []
    for word, pos_list in inverted_index.items():
        for pos in pos_list:
            positions.append((pos, word))
    return " ".join(word for _, word in sorted(positions))
