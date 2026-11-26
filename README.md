# Azzurro Hotels — Booking.com Review Insights

A dashboard for hotel operations staff to analyse guest reviews across four Azzurro Hotels properties in Sydney: Olympic Hotel Paddington, Potts Point, Central Sydney and Darling Harbour.

> **Data notice.** This project has no Booking.com API access, and Booking.com's terms restrict automated scraping without written permission. The database is therefore seeded with **synthetic demo reviews**. They are stored with `source = 'synthetic'`, the reviewer names end in "(synthetic)", and every analytics response has a `contains_synthetic` flag so the UI can label them. To analyse real reviews, import a CSV/JSON export (see [Importing reviews](#importing-reviews)).

## Stack

| Layer | Technology |
|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4, Recharts, Lucide |
| Backend | Python 3.11+ (tested on 3.14), FastAPI, SQLAlchemy 2, Alembic, Pydantic 2 |
| Database | PostgreSQL 16 (Docker) |
| Analysis | Rule-based sentiment and keyword topic classification, configured in `rules.json` |

## Run everything with Docker (recommended)

You only need Docker Desktop (or Docker Engine with Compose v2.24 or later).

```bash
docker compose up --build -d
```

| Open | What |
|---|---|
| http://localhost:8080 | The dashboard |
| http://localhost:8000/docs | API documentation |
| `localhost:5434` | PostgreSQL, if you want to inspect the data |

**What happens on start:**
1. **`db`** (PostgreSQL 16) starts. Its data lives in the `azzurro_pgdata` volume and survives restarts.
2. **`backend`** waits until the database is healthy. It then applies the migrations (tables plus the four properties), adds the labelled demo reviews only if the database is empty, and starts the API.
3. **`frontend`** waits until the API is healthy. nginx then serves the built dashboard and forwards `/api` to the backend, so the browser talks to a single address.

| Task | Command |
|---|---|
| Follow the backend logs | `docker compose logs -f backend` |
| Stop everything (data is kept) | `docker compose down` |
| Rebuild after code changes | `docker compose up --build -d` |
| Start again with an empty database | `docker compose down -v`, then `docker compose up --build -d` |
| Import a file from the command line | `docker compose cp reviews.csv backend:/tmp/reviews.csv`, then `docker compose exec backend python -m app.cli import /tmp/reviews.csv` (or use the Data management page) |
| Re-run the analysis after editing the rules | `docker compose exec backend python -m app.cli reanalyze` |

**Settings.** No `.env` file is needed. To change ports or credentials, copy `.env.example` to `.env` and edit `FRONTEND_PORT`, `BACKEND_PORT`, `POSTGRES_PORT` or `POSTGRES_*`. Set `SEED_DEMO_DATA=false` to start without demo data. If a port is already in use, change it there.

## Run without Docker (for development)

Prerequisites: Docker (for PostgreSQL only), Python 3.11+ and Node 20+.

### 1. Environment variables

```bash
cp .env.example .env
```

| Variable | Used by | Purpose |
|---|---|---|
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_PORT` | docker-compose | Database container credentials and host port (default `5434`) |
| `DATABASE_URL` | backend | SQLAlchemy URL, e.g. `postgresql+psycopg://azzurro:azzurro@localhost:5434/azzurro_reviews` |
| `TEST_DATABASE_URL` | tests | Optional. Defaults to `DATABASE_URL` with `_test` appended to the database name |
| `CORS_ORIGINS` | backend | Allowed browser origins (default `http://localhost:5173`) |
| `ANALYSIS_RULES_PATH` | backend | Optional custom rules file |
| `BOOKING_API_BASE_URL`, `BOOKING_API_USERNAME`, `BOOKING_API_PASSWORD` | backend | Empty until Booking.com issues API access |
| `BOOKING_AUTOMATION_AUTHORIZED` | backend | Must stay `false` without written permission from Booking.com |
| `VITE_API_URL`, `VITE_API_PROXY` | frontend | Optional. API origin for a deployed frontend, or the dev proxy target (default `http://127.0.0.1:8000`) |
| `BACKEND_PORT`, `FRONTEND_PORT`, `SEED_DEMO_DATA` | docker-compose | Host ports for the API (default `8000`) and dashboard (default `8080`), and whether to add demo data to an empty database (default `true`) |

When running in Docker, compose sets `DATABASE_URL` and `CORS_ORIGINS` for the backend container itself; the values in `.env` apply to local development.

`.env` is git-ignored. Credentials stay on the server: the frontend only reads `VITE_API_URL`, and no API response includes credentials.

### 2. Database

```bash
docker compose up -d db              # PostgreSQL 16 only, on localhost:5434
cd backend
python -m venv .venv
.venv/Scripts/activate               # Windows;  source .venv/bin/activate on macOS/Linux
pip install -r requirements.txt
alembic upgrade head                 # tables + the four properties (or: python -m app.cli migrate)
python -m app.cli seed-synthetic     # optional: ~490 labelled demo reviews over 26 weeks
```

### 3. Backend

```bash
cd backend
uvicorn app.main:app --port 8000     # API docs: http://localhost:8000/docs
```

### 4. Frontend

```bash
cd frontend
npm install
npm run dev                          # http://localhost:5173  (proxies /api to :8000)
npm run build                        # production build in frontend/dist
```

### 5. Tests

```bash
cd backend && python -m pytest       # builds <db>_test from the Alembic migrations, then runs all API, ingestion, analysis and metric tests
cd frontend && npm run lint && npm run build    # lint + TypeScript type check + production build
```

## The dashboard

| Page | What it shows |
|---|---|
| **Operations overview** | This week's and last week's average rating, the change, reviews this week, positive and negative counts, a card per property, a this-week-vs-last-week rating chart, sentiment trends and the most common complaints |
| **Property performance** | Each property: average rating, total reviews, this week and last week, sentiment split, most praised and most criticised topics, weekly rating trend |
| **Guest reviews** | Searchable review feed with property, rating, date, country, liked and disliked text, sentiment and topics. Filters: property, dates, rating, sentiment, topic (praise or complaint), text; sorting and pagination |
| **Review insights** | Plain-language findings (e.g. "50% of negative reviews this week mentioned value for money (1 of 2)"), overall sentiment, trends, most mentioned topics, complaints, most appreciated services, and a property-by-topic comparison |
| **Collection status** | Last successful import and collection, records received, new, duplicates and failed, reviews by origin (file import, automatic collection, demo data), collector authorisation, history |
| **Data management** | Choose a property and a CSV/JSON file, check it (validation and preview of every row, nothing saved), import the valid rows, see the result. A CSV template can be downloaded |

- **Shared filters.** The property and date filters are kept in the URL (`#/overview?property=2&from=…&to=…`). They carry across pages, survive a reload, and can be shared as a link. The "to" date is the report date that defines "this week".
- **Labelling.** Every figure comes from the API, and demo data is labelled wherever it appears.
- **Chart accessibility.** Charts have a "View as table" option. Their colours have been checked for colour-blind readers, and every colour is paired with a text label.

## How it works

```
React (6 pages) ── api.ts (typed client) · routing.ts (hash routes + shared filters)
        │  /api
FastAPI ── api/                 HTTP layer, one error format
        ├─ services/metrics.py      all business calculations (SQL)
        ├─ services/ingestion.py    one import path: validate → identify property → dedupe → upsert → analyse → log run
        ├─ services/analysis/       rules.json + rules.py (loader), rule_sentiment.py, topics.py
        └─ collectors/              file_import (CSV/JSON), synthetic, booking_api*, playwright*
PostgreSQL (Alembic): properties · reviews · review_analyses · review_topics · collection_runs
```
\* disabled — see [Review sources](#review-sources-and-compliance).

### Data model

| Table | Purpose |
|---|---|
| `properties` | The four hotels, with slug, Booking.com URL and aliases (alternative names used in exports). Seeded by migration `0001`. |
| `reviews` | Original review content exactly as received, the full source record (`raw_data`), source review ID, content fingerprint, and the first and last import run that touched it. |
| `review_analyses` | One analysis per review and method: sentiment, score, the intermediate values behind it (`details`) and the rules version. |
| `review_topics` | One row per (analysis, topic, polarity), with the keywords that matched. |
| `collection_runs` | Every import or collection attempt: counts, status, the latest review date seen, and up to 100 row-level errors. |

Schema changes go through Alembic: `alembic revision --autogenerate -m "..."`, then `alembic upgrade head`.

## Business rules

- **Timezone and weeks.** Every review is stored with its Australia/Sydney local date. Timestamps are converted before the date is taken, so daylight-saving changes are handled. Reporting weeks run **Monday–Sunday**.
- **Current week.** From Monday of the report date's week up to the report date. It's flagged as partial unless the report date is a Sunday.
- **Previous week.** The full Monday–Sunday week before the current one.
- **Average rating.** The mean Booking.com score (1–10). With no reviews it is `null`, never 0, and the review count is always returned alongside it.
- **Rating difference.** This week's average minus last week's. It's `null` unless both weeks have reviews.
  - **Percentage change** is the difference ÷ last week's average × 100.
  - The direction is reported as `flat` when the difference is under 0.05.
- **Trends.** Daily or weekly buckets. Every bucket in the range is returned, including empty ones.
- **Topic percentages count distinct reviews.** A review that mentions Wi-Fi three times counts once.

  | Field | Meaning |
  |---|---|
  | `mention_pct` | Reviews mentioning the topic ÷ all reviews |
  | `complaint_pct` | Reviews complaining about the topic ÷ all reviews |
  | `complaint_share_of_mentions` | Complaints ÷ mentions of that topic |
  | `share_of_complaining_reviews` | Reviews complaining about the topic ÷ reviews with any complaint |
  | `pct_of_negative_reviews` | Negative-sentiment reviews that complain about the topic ÷ all negative reviews |

- **Rounding** happens only in the API response: 2 decimals for ratings, 1 for percentages.
- **Zero reviews** never cause a division error; the value is `null`.

## Review analysis

All rules live in [`backend/app/services/analysis/rules.json`](backend/app/services/analysis/rules.json). Set `ANALYSIS_RULES_PATH` to use another file. The file is validated at startup: weights must sum to 1, topic keys must be in snake_case, and keyword patterns must be valid regular expressions.

**After editing the rules:** bump `version`, then re-run the analysis with `python -m app.cli reanalyze` or `POST /api/reviews/analyze`. Review text itself is never modified by analysis.

### Sentiment: positive, negative, neutral or mixed

```
final = 0.6 × (score − 5.5)/4.5  +  0.4 × text polarity
```

- **Text polarity** comes from a word list in `rules.json`.
  - It handles negation ("not clean") and words like "very" or "slightly", and is applied within each sentence.
  - Praise and complaints count from their respective fields: *liked* text adds to the score, *disliked* text subtracts.
  - A disliked field that only says "Nothing" counts as no complaint.
- **Classification:**
  - Above 0.25 is **positive** and below −0.25 is **negative**.
  - In between, a review with both clear praise and a clear complaint is **mixed**. Anything else is **neutral**.
- **Explainability.** The intermediate values are stored in `review_analyses.details`.

### Topics (a review can have several)

Cleanliness, Check-in & check-out, Staff, Receptionist behaviour, Noise, Facilities, Location, Room condition, Value for money, Breakfast, Wi-Fi, Bathroom.

Each topic's polarity depends on where its keyword appears:
- In the *disliked* text, it's a complaint.
- In the *liked* text, it's praise, unless that sentence is clearly negative.
- In the title, it follows the title's own sentiment.

The matched keywords are stored with each topic.

### Limitations

- **English only.** Reviews in other languages get a sentiment from the score alone, and no topics.
- **No understanding of context.** Keyword matching can't read sarcasm or comparisons ("better than last time"), and has known false positives: "family friendly" counts as staff praise, and "near the station" counts as location even inside a complaint.
- **Negation is a three-word window** within a sentence. A double negative or a long sentence can be misread.
- **Tuned to Booking.com's format.** The rules expect separate liked/disliked fields. A single combined review-text column isn't accepted by the importer.
- **Not measured.** The rules haven't been checked against human-labelled reviews. Before relying on the percentages for decisions, label a sample of real reviews and measure agreement.
- **No AI analysis.** It was deliberately left out until a labelled sample exists to show it adds measurable value over the rules. The `method` and `version` columns allow another analysis method to be stored alongside the rule-based one later.

## Importing reviews

Three ways to import, all using the same validation and duplicate rules:

1. **In the app:** open **Data management**, choose the property (or leave "Named in the file"), pick the file, click **Check file** to see every row marked new, update, duplicate or problem, then click **Import**. The result appears on the page and in **Collection status**.
2. **API:** `POST /api/reviews/import/preview` (a dry run), then `POST /api/reviews/import`. Both take multipart `file` and an optional `property_id`.
3. **Command line:** `python -m app.cli import file.csv [--property <slug>]`.

| Column | Required | Notes |
|---|---|---|
| `review_date` (or `date`, `submitted_at`) | yes | A date, or an ISO timestamp, which is converted to the Sydney date. It can't be in the future or before 2000. |
| `score` (or `rating`) | yes | 1–10 with at most one decimal place; `8,5` is accepted |
| `property` (or `hotel`, `hotel_url`, …) | yes, unless chosen on the import | Property id, slug, name, alias or Booking.com URL |
| `external_id` (or `id`, `review_id`, `booking_review_id`) | no | Source review ID, used for duplicate detection |
| `title`, `liked_text`, `disliked_text`, `reviewer_name`, `reviewer_country`, `traveler_type`, `room_type`, `language` | no | Common aliases are accepted, e.g. `positive`/`negative` |

- **Formats.** JSON files can be a list of review objects or `{"reviews": [...]}`. `backend/sample_import.csv` is a **format example only**; its rows are invented.
- **Duplicates.**
  - A review is matched by `(property, source, external_id)`.
  - When it has no ID, it's matched by a SHA-256 fingerprint of its property, date, score, text and reviewer. The fingerprint ignores letter case and extra whitespace.
  - Re-importing a file is safe and only adds reviews that are new.
- **Edited reviews.** If an ID matches but the content has changed, the review is updated and analysed again.
- **Score-only reviews** are kept: they count towards ratings, get a sentiment from the score, and have no topics.
- **Invalid rows** are skipped and listed in the run's `errors`. The run ends as `partial`, or `failed` if no rows were valid.
- **Safety.** Each run is one transaction, and a failure rolls it back completely; the failed run is still recorded. Imports and re-analysis can't run at the same time (enforced by a Postgres advisory lock); a second attempt gets `409`.

## Review sources and compliance

| Source | Status |
|---|---|
| CSV / JSON import | Enabled |
| Synthetic demo generator | Enabled; data is labelled as synthetic |
| Booking.com API (`collectors/booking_api.py`) | **Disabled.** Only approved Connectivity Partners get API access. Once credentials and the API specification are issued, implement `fetch()` against the same interface; the latest review date of earlier runs is passed in for incremental collection. |
| Browser automation (`collectors/playwright.py`) | **Disabled.** No written permission has been confirmed, so it contains no scraping code and Playwright isn't installed. It refuses to run unless `BOOKING_AUTOMATION_AUTHORIZED=true`. Its docstring lists the conditions any future implementation must meet: normal navigation, public content only, and stopping at any access denial, CAPTCHA or block. |

`GET /api/collection/sources` reports why each source is disabled. A blocked collection attempt is recorded as `rejected`.

## API

All endpoints are under `/api`. Interactive docs are at `/docs`.

| Method & path | Purpose |
|---|---|
| `GET /health` | API and database status (`503` when the database is unreachable) |
| `GET /properties` | The four properties, with aliases and review counts |
| `GET /reviews` | Paginated reviews. Filters: `property_id`, `date_from`, `date_to`, `sentiment`, `topic` (+ `polarity`), `min_score`, `max_score`, `q` (text search); `sort` = newest, oldest, highest or lowest |
| `GET /reviews/{id}` | One review, with its original source record, content fingerprint, analysis details and matched keywords |
| `POST /reviews/import/preview` | Validate a CSV/JSON file and report what importing it would do for each row (new, update, duplicate, invalid). Nothing is saved |
| `POST /reviews/import` | Import a CSV/JSON file; returns the collection run |
| `POST /reviews/analyze` | Re-run analysis. Body: `{property_id?, review_ids?, only_missing?}` |
| `GET /dashboard/summary` | This week vs last week: averages, difference, % change, sentiment split. Params: `as_of`, `property_id` |
| `GET /analytics/properties` | Per property: average rating, review count, weekly change, sentiment %. Params: `date_from`, `date_to`, `as_of` |
| `GET /analytics/trends` | Daily or weekly counts, average rating and sentiment, plus totals for the whole period. Params: `granularity` (day/week), `date_from`, `date_to`, `property_id` |
| `GET /analytics/topics` | Topic frequency and complaint percentages, including how many negative reviews mention each topic. Params: `date_from`, `date_to`, `property_id` |
| `GET /collection/summary` | Reviews by origin (file import, automatic, demo), the last successful import and collection, and totals across all runs |
| `GET /collection/runs` | Import history (paginated), each run with its `origin`. Filters: `source`, `status`, `property_id`. Plus `GET /collection/runs/{id}` |
| `GET /collection/sources`, `POST /collection/sources/{source}/collect` | Source status, or trigger a collector (`403`/`503` while disabled) |

**Defaults.** When dates are omitted, analytics cover the last 12 reporting weeks (30 days for daily trends), ending today in Sydney time. Trends are capped at 104 weeks or 366 days.

**Errors** use one format: `{"error": {"code", "message", "details"}}`.

| Status | When |
|---|---|
| 404 | Unknown property, review or run |
| 409 | An import or analysis is already running |
| 413 | The file is too large |
| 422 | Invalid input |
| 503 | The database is unavailable |

## Known limitations

- **Demo data only.** No real Booking.com data has been imported, and there is no API or automation access. The dashboard runs on labelled demo data until a real export is imported.
- **Analysis accuracy is unmeasured.** See [Limitations](#limitations): the rules are English only and keyword-based, and haven't been checked against human-labelled reviews.
- **No authentication or user roles.** The app is meant to run on an internal network or behind an authenticating proxy. Anyone who can open it can import data.
- **Imports are synchronous and limited to 10 MB.** Each one is a single request and transaction, which is fine for exports of thousands of rows. Very large files would need a background job.
- **The import preview lists the first 200 rows.** Its totals always cover the whole file.
- **The property comparison makes one request per property.** That's fine for four properties; many more would need a combined endpoint.
- **No automated frontend tests in the repository.** The frontend is checked by lint, the TypeScript build, and a manual browser walkthrough of each page.
