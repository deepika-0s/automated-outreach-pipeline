# Cold Outreach Pipeline

A production-ready, fully automated cold outreach system. Provide one company domain — the pipeline finds similar companies, identifies decision makers, extracts verified emails, and sends personalized outreach. Zero manual steps.

```
python main.py zomato.com
```

---

## Architecture

```
Input Domain
     │
     ▼
┌──────────────┐
│   Ocean.io   │  Find similar companies
└──────┬───────┘
       │  list[Company]
       ▼
┌──────────────┐
│   Prospeo    │  Find C-level / VP decision makers + LinkedIn URLs
└──────┬───────┘
       │  list[DecisionMaker]
       ▼
┌──────────────┐
│  Eazyreach   │  Resolve verified work emails from LinkedIn URLs
└──────┬───────┘
       │  list[DecisionMaker] (with .email populated)
       ▼
┌──────────────┐
│    Brevo     │  Send personalized transactional emails
└──────────────┘
```

Each stage is fully modular and independently testable. Failures in one stage are isolated — the pipeline degrades gracefully rather than crashing.

---

## Project Structure

```
outreach_pipeline/
│
├── main.py                      # CLI entry point
├── requirements.txt
├── .env.example                 # copy to .env and fill in keys
│
├── config/
│   └── settings.py              # all config via environment variables
│
├── models/
│   └── schemas.py               # Company, DecisionMaker, OutreachEmail dataclasses
│
├── services/
│   ├── ocean_service.py         # Stage 1: similar companies
│   ├── prospeo_service.py       # Stage 2: decision makers
│   ├── eazyreach_service.py     # Stage 3: verified emails
│   └── brevo_service.py         # Stage 4: send emails + template
│
├── pipeline/
│   └── orchestrator.py          # coordinates all 4 stages
│
├── utils/
│   ├── logger.py                # colored console + JSON file logging
│   ├── retry.py                 # exponential backoff decorator
│   └── validators.py            # email, domain, LinkedIn URL validation
│
└── tests/
    └── test_pipeline.py         # unit tests with mocked APIs
```

---

## Setup

### 1. Clone and create virtualenv

```bash
git clone <repo>
cd outreach_pipeline
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env with your real API keys
```

Required keys:

| Variable | Where to get it |
|---|---|
| `OCEAN_API_KEY` | [ocean.io](https://ocean.io) → API settings |
| `PROSPEO_API_KEY` | [prospeo.io](https://prospeo.io) → API |
| `EAZYREACH_API_KEY` | [eazyreach.io](https://eazyreach.io) → API |
| `BREVO_API_KEY` | [brevo.com](https://brevo.com) → SMTP & API |
| `SENDER_EMAIL` | Your verified sender address in Brevo |
| `SENDER_NAME` | Display name for outbound emails |

### 3. Run

```bash
# Standard run (interactive confirmation before sending)
python main.py zomato.com

# Dry run (no emails actually sent)
python main.py zomato.com --dry-run

# Skip confirmation prompt (for scripts/CI)
python main.py zomato.com --yes

# Limit scale
python main.py zomato.com --max-companies 5 --max-emails 10

# Combined
python main.py stripe.com --dry-run --yes --max-companies 3
```

### 4. Run tests

```bash
python -m pytest tests/ -v
```

---

## How Each Stage Works

### Stage 1 — Ocean.io: Similar Companies

Calls `POST /companies/lookalikes` with the seed domain. Returns a list of semantically similar companies. Invalid domains and the seed itself are filtered out.

### Stage 2 — Prospeo: Decision Makers

For each company, calls `POST /company-search`. Filters results by title to keep only C-level, VP, founder, director, and head-of roles. Runs in parallel threads (configurable via `MAX_WORKERS`). Results are globally deduplicated by LinkedIn URL.

### Stage 3 — Eazyreach: Verified Emails

For each decision maker with a valid LinkedIn URL, calls `POST /find-email`. Validates returned emails with a regex. Contacts without a valid email are excluded from the send list. Also runs in parallel.

### Stage 4 — Brevo: Send Emails

Before sending, the safety checkpoint displays:
- Number of companies found
- Number of decision makers identified
- Number of verified emails ready to send

And prompts: `Proceed with sending emails? (yes/no)`

If confirmed, calls `POST /smtp/email` for each contact with a personalized email using their name, title, and company.

---

## Email Template

Subject: `Quick idea for {Company}`

Body uses:
- `{first_name}` — personalized greeting
- `{title}` — their exact role
- `{company}` — their company name

Edit `build_email()` in `services/brevo_service.py` to customize the copy.

---

## Error Handling

- Every API call is wrapped in a retry decorator (exponential backoff, configurable attempts)
- HTTP 429 (rate limit) triggers a `RateLimitError` which retries with backoff
- Empty API responses cause the stage to return `[]` — the pipeline logs a warning and halts gracefully
- Individual contact failures (bad email, failed lookup) are skipped; the pipeline continues with the rest
- All errors are logged to `pipeline.log` as structured JSON

---

## Configuration Reference

| Variable | Default | Description |
|---|---|---|
| `MAX_SIMILAR_COMPANIES` | 20 | Companies to fetch from Ocean.io |
| `MAX_DECISION_MAKERS_PER_COMPANY` | 3 | Contacts per company from Prospeo |
| `MAX_EMAILS_TO_SEND` | 50 | Hard cap on emails sent per run |
| `MAX_RETRIES` | 3 | Retry attempts per API call |
| `RETRY_BACKOFF_BASE` | 2.0 | Exponential backoff base (seconds) |
| `RETRY_BACKOFF_MAX` | 60.0 | Max backoff delay (seconds) |
| `MAX_WORKERS` | 5 | Parallel threads for Prospeo + Eazyreach |
| `LOG_LEVEL` | INFO | DEBUG / INFO / WARNING / ERROR |
| `LOG_FILE` | pipeline.log | JSON-structured log output path |

---

## Logging

Console output is human-readable with color-coded levels. The log file (`pipeline.log`) stores each entry as JSON for easy ingestion into log aggregators (Datadog, Splunk, ELK).

Example JSON log entry:
```json
{"ts": "2024-01-15T10:23:41Z", "level": "INFO", "logger": "orchestrator", "msg": "Pipeline complete for 'zomato.com' — 18 emails sent in 47.3s"}
```

---

## Adding a New Stage

1. Create `services/newstage_service.py` with a class following the same pattern (session, `_post` with retry, public method returning typed list)
2. Add its config to `config/settings.py`
3. Wire it into `pipeline/orchestrator.py` between the appropriate stages
4. Add unit tests in `tests/test_pipeline.py`
