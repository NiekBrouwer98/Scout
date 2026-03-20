# Scout

Fetches new papers from arXiv and OpenAlex every Monday at 14:00 and emails you a ranked digest. Filters by topic relevance to reduce noise compared to Google Scholar alerts.

## Preview

![Scout digest email](Screenshot%202026-03-20%20150032.png)

## Sources

- **arXiv** — preprints in cs.AI, cs.CL, cs.LG, cs.MA, q-bio.BM, q-bio.GN, q-bio.QM
- **OpenAlex** — published articles across AI, NLP, machine learning, molecular biology, drug discovery

## Setup

### 1. Install dependencies

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure email (Gmail)

1. Enable 2-Step Verification on your Google account
2. Go to https://myaccount.google.com/apppasswords
3. Create an App Password (name it "Paper Agent")
4. Open `config.yaml` and fill in:
   - `sender_email` — your Gmail address
   - `sender_password` — the 16-character App Password (not your regular password)
   - `recipients` — list of addresses to receive the digest

### 3. Customise topics

Edit `config.yaml`:
- Add/remove terms in `high_value_terms`, `medium_value_terms`, `low_value_terms`
- Add author names under `authors:` to always include their papers regardless of topic score
- Adjust `minimum_score` (0.0–1.0) to control how strict the relevance filter is

### 4. Register the weekly scheduled task

```
python setup_scheduler.py
```

This creates a Windows Task Scheduler task that runs every **Monday at 14:00**.

> If you get an "Access denied" error, run the command from an Administrator terminal.

### 5. Test it manually

```
python main.py
```

## File structure

```
Paper-agent/
├── config.yaml          ← your settings (gitignored)
├── config.example.yaml  ← template
├── main.py              ← entry point
├── setup_scheduler.py   ← one-time scheduler registration
├── requirements.txt
├── src/
│   ├── fetcher.py       ← arXiv + OpenAlex API calls
│   ├── scorer.py        ← relevance scoring + section assignment
│   ├── database.py      ← SQLite deduplication
│   ├── digest.py        ← HTML email builder
│   └── mailer.py        ← SMTP sender
├── data/
│   └── papers.db        ← seen-papers database (auto-created)
└── logs/
    └── paper_agent.log  ← run logs (auto-created)
```

## Tuning relevance

Papers are scored 0.0–1.0:
- **High-value terms** (0.20 each, max 0.60): core topics like "LLM", "agent", "transformer"
- **Medium-value terms** (0.10 each, max 0.30): supporting topics like "protein", "drug discovery"
- **Low-value terms** (0.05 each, max 0.15): broad terms like "deep learning", "benchmark"

Increase `minimum_score` to see fewer but more focused papers. Decrease it to see more.
