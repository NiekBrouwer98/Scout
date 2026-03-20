"""SQLite-backed store for tracking seen papers across weekly runs."""

import sqlite3
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import List

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS seen_papers (
    paper_id        TEXT PRIMARY KEY,
    doi             TEXT,
    title_hash      TEXT NOT NULL,
    source          TEXT NOT NULL,
    published_date  TEXT NOT NULL,
    first_seen_at   TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_doi        ON seen_papers(doi);
CREATE INDEX IF NOT EXISTS idx_title_hash ON seen_papers(title_hash);
"""


class Database:
    def __init__(self, db_path: Path):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(db_path))
        self.conn.executescript(SCHEMA)
        self.conn.commit()
        logger.debug(f"Database opened at {db_path}")

    def filter_new(self, papers: List[dict]) -> List[dict]:
        """Return only papers not previously seen (by paper_id, doi, or title_hash)."""
        cur = self.conn.cursor()
        new_papers = []

        for paper in papers:
            pid = paper["paper_id"]
            doi = paper.get("doi")
            th = paper["title_hash"]

            # Check paper_id
            cur.execute("SELECT 1 FROM seen_papers WHERE paper_id = ?", (pid,))
            if cur.fetchone():
                continue

            # Check doi (cross-source dedup)
            if doi:
                cur.execute("SELECT 1 FROM seen_papers WHERE doi = ?", (doi,))
                if cur.fetchone():
                    continue

            # Check title_hash (catches slight title variants)
            cur.execute("SELECT 1 FROM seen_papers WHERE title_hash = ?", (th,))
            if cur.fetchone():
                continue

            new_papers.append(paper)

        logger.info(f"filter_new: {len(papers)} -> {len(new_papers)} new papers")
        return new_papers

    def mark_seen(self, papers: List[dict]) -> None:
        """Record papers as seen so they are skipped in future runs."""
        now = datetime.now(timezone.utc).isoformat()
        rows = [
            (
                p["paper_id"],
                p.get("doi"),
                p["title_hash"],
                p["source"],
                p.get("published_date", ""),
                now,
            )
            for p in papers
        ]
        self.conn.executemany(
            "INSERT OR IGNORE INTO seen_papers "
            "(paper_id, doi, title_hash, source, published_date, first_seen_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            rows,
        )
        self.conn.commit()
        logger.info(f"Marked {len(rows)} papers as seen")

    def close(self):
        self.conn.close()
