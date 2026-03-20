"""Relevance scoring for papers based on configurable term lists."""

import hashlib


def score_paper(paper: dict, config: dict) -> None:
    """
    Score paper relevance in-place.
    Sets paper['relevance_score'] (float 0.0–1.0) and paper['matched_terms'] (list[str]).
    """
    scoring = config.get("scoring", {})
    text = (paper.get("title", "") + " " + paper.get("abstract", "")).lower()

    matched = []
    score = 0.0

    high_bucket = 0.0
    for term in scoring.get("high_value_terms", []):
        if term.lower() in text:
            high_bucket += 0.20
            matched.append(term)
    score += min(high_bucket, 0.60)

    mid_bucket = 0.0
    for term in scoring.get("medium_value_terms", []):
        if term.lower() in text:
            mid_bucket += 0.10
            matched.append(term)
    score += min(mid_bucket, 0.30)

    low_bucket = 0.0
    for term in scoring.get("low_value_terms", []):
        if term.lower() in text:
            low_bucket += 0.05
            matched.append(term)
    score += min(low_bucket, 0.15)

    paper["relevance_score"] = min(round(score, 2), 1.0)
    paper["matched_terms"] = matched


def compute_title_hash(title: str) -> str:
    normalized = title.lower().strip()
    return hashlib.sha256(normalized.encode()).hexdigest()[:16]


def assign_section(paper: dict) -> str:
    """
    Assign a display section based on matched terms.
    Priority: Molecular Biology > Agents > LLMs & AI > Other AI
    """
    bio_terms = {"protein", "molecular", "drug discovery", "genomics", "rna",
                 "crispr", "alphafold", "drug design", "protein structure"}
    agent_terms = {"agent", "multi-agent"}
    llm_terms = {"large language model", "llm", "transformer", "foundation model",
                 "chain of thought", "retrieval augmented generation", "rag",
                 "in-context learning"}

    matched = {t.lower() for t in paper.get("matched_terms", [])}

    if matched & bio_terms:
        return "AI × Molecular Biology"
    if matched & agent_terms:
        return "AI Agents"
    if matched & llm_terms:
        return "LLMs & Language AI"
    return "Other AI"
