#!/usr/bin/env python3
"""Scout — fetch, score, and email a weekly academic paper digest."""

import logging
import sys
from datetime import datetime, timedelta
from pathlib import Path

import yaml

from src.fetcher import fetch_all_papers
from src.database import Database
from src.digest import build_digest_html
from src.mailer import send_digest

BASE_DIR = Path(__file__).parent

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(BASE_DIR / "logs" / "scout.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger(__name__)


def load_config() -> dict:
    path = BASE_DIR / "config.yaml"
    if not path.exists():
        logger.error(
            "config.yaml not found.\n"
            "Copy config.example.yaml → config.yaml and fill in your SMTP credentials."
        )
        sys.exit(1)
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def main() -> None:
    (BASE_DIR / "logs").mkdir(exist_ok=True)
    (BASE_DIR / "data").mkdir(exist_ok=True)

    logger.info("=" * 60)
    logger.info("Scout starting")

    config = load_config()
    lookback_days = config["search"].get("lookback_days", 7)
    since_date = datetime.now() - timedelta(days=lookback_days)
    logger.info(f"Lookback window: {since_date.strftime('%Y-%m-%d')} -> today")

    # Fetch papers from all sources
    papers = fetch_all_papers(config, since_date)
    logger.info(f"Fetched {len(papers)} unique papers total")

    # Deduplication against previously seen papers
    db = Database(BASE_DIR / "data" / "papers.db")
    new_papers = db.filter_new(papers)
    logger.info(f"{len(new_papers)} new papers after deduplication")

    # Apply minimum relevance threshold
    min_score = config.get("scoring", {}).get("minimum_score", 0.15)
    relevant = [p for p in new_papers if p["relevance_score"] >= min_score]
    logger.info(
        f"{len(relevant)} papers above minimum score {min_score} "
        f"({len(new_papers) - len(relevant)} filtered out)"
    )

    if not relevant:
        logger.info("No new relevant papers this week — skipping email.")
        # Still mark all fetched-but-unseen papers as seen to avoid re-processing
        db.mark_seen(new_papers)
        db.close()
        return

    # Build HTML digest and send
    html = build_digest_html(relevant, config, since_date)
    send_digest(html, config, len(relevant))

    # Mark everything (including low-relevance) as seen
    db.mark_seen(new_papers)
    db.close()

    logger.info(f"Done. Digest sent with {len(relevant)} papers.")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
