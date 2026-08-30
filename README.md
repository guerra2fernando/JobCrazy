# JobCrazy — Autonomous Job Application Agent

> **Prototype status:** Job discovery, scoring, document preparation, the dashboard, and AWS infrastructure scaffolding exist, but real browser submission is not yet implemented. The current browser agent simulates form fields, uploads, screenshots, and submission. Do not use live mode until the Phase 1 and Phase 2 gates in the [implementation plan](docs/08-PHASED-IMPLEMENTATION-PLAN.md) pass.

The current implementation contract and phased roadmap are indexed in [docs/README.md](docs/README.md). Those documents take precedence over legacy phase comments in the source code and the older intended-state descriptions below.

JobCrazy is intended to discover jobs, score them against a verified profile, tailor grounded application material, and submit applications through real browser automation.

---

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│  Next.js 14 Frontend (apps/web)                         │
│  Dashboard · Jobs · Applications · Profile · Settings   │
└──────────────────────┬──────────────────────────────────┘
                       │ REST
┌──────────────────────▼──────────────────────────────────┐
│  FastAPI Backend (apps/api)                             │
│  Auth · Profile · Jobs · Scoring · Applications        │
│  Review Queue · Settings · Rate Limiting                │
└──┬──────────────────┬──────────────────┬────────────────┘
   │ SQS              │ SQS              │ SQS
┌──▼──────┐    ┌──────▼──────┐   ┌──────▼──────┐
│ Scoring │    │  CV / App   │   │  Browser    │
│ Worker  │    │  Worker     │   │  Worker     │
└─────────┘    └─────────────┘   └─────────────┘
   MongoDB Atlas · AWS Bedrock (Claude) · AWS S3 · AWS SQS
```

---

## Core Pipeline

### 1. Job Discovery (multi-source)

**Board connectors** — direct API integrations with no auth required:
- **Greenhouse** — `/v1/boards/{token}/jobs`
- **Lever** — `/v0/postings/{company_id}`
- **Ashby** — `jobPosting.list` POST endpoint

**Search-based discovery** — three-layer search strategy:
- **Layer 1** — SerpAPI Google Jobs (structured JSON)
- **Layer 2** — DuckDuckGo HTML scrape → LinkedIn public pages via Playwright; Claude Haiku extracts structured data from raw HTML
- **Layer 3** — Google Custom Search JSON API → detects board URLs → feeds back into board connectors

All sources normalize to a unified `JobDocument` schema, deduplicate via `job_hash` (SHA-256), and store to MongoDB. New jobs are enqueued to SQS for scoring.

**Scheduled discovery** — per-user interval jobs (APScheduler) reload settings from MongoDB each run, so config changes take effect without restart.

---

### 2. AI Job Scoring

Evaluates candidate fit against user profile using **Amazon Bedrock (Claude 3.5 Sonnet / Claude 3 Haiku)** with deterministic heuristic fallback for offline/dev environments.

Scoring dimensions (weighted):
| Dimension | Weight |
|---|---|
| Skill match | 35% |
| Experience match | 25% |
| Seniority match | 15% |
| Location / remote fit | 15% |
| Salary match | 10% |

Output per job: `overall_score` (0–100), `interview_probability`, per-dimension breakdown, reasons, missing requirements, red flags, and one of three recommendations:

- `AUTO_APPLY` — score ≥ 85, no red flags → enqueue for CV generation
- `REVIEW` — score ≥ 70 → surface in review queue
- `SKIP` — below threshold

---

### 3. CV Tailoring + Dual-Stage Fact Checking

**Stage 1 — Tailoring (Claude 3.5 Sonnet):** Reorders and emphasizes existing profile bullet points for the target role. Never invents degrees, metrics, dates, or tools.

**Stage 2 — Fact-Check Audit (Claude 3 Haiku, temperature=0):** A separate auditor LLM cross-verifies every claim in the tailored CV against the ground-truth profile. Hallucinations → `FAIL` → Stage 1 retries (up to 3 attempts).

**Cover letter** is generated separately after CV passes audit.

Final `ApplicationDocument` includes:
- Tailored CV markdown (versioned, S3 key stored)
- Cover letter text
- Full `FactCheckResultDocument` (passed, flagged hallucinations, confidence score)
- Status: `PREPARED` (passes audit) or `NEEDS_ATTENTION`

`PREPARED` applications are enqueued to the browser submission SQS queue.

---

### 4. Browser Automation Worker

Playwright-based worker consumes the browser SQS queue and submits applications to job portals. Unresolvable portal questions output `UNKNOWN_ANSWER` and pause into the review queue — the system never guesses.

---

### 5. Review Queue

Human-in-the-loop queue for:
- Jobs scored `REVIEW` (score 70–84)
- Applications with `NEEDS_ATTENTION` (failed fact-check after max retries)
- Browser submissions that hit `UNKNOWN_ANSWER`

---

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 14 (App Router), TypeScript, Tailwind CSS, shadcn/ui |
| Backend | Python 3.11, FastAPI, Pydantic v2 |
| Database | MongoDB Atlas (Motor async driver) |
| AI / LLM | AWS Bedrock — Claude 3.5 Sonnet + Claude 3 Haiku |
| Queue | AWS SQS (5 queues: scoring, CV generation, browser, review, discovery) |
| Storage | AWS S3 (CV markdown, cover letters) |
| Browser automation | Playwright (Chromium, headless) |
| Scheduling | APScheduler (AsyncIOScheduler) |
| Auth | JWT (HS256), bcrypt, Resend email (password reset) |
| Infrastructure | AWS ECS (Fargate), ECR, Terraform, MongoDB Atlas |
| CI/CD | GitHub Actions → ECR → ECS |

---

## Project Structure

```
JobCrazy/
├── apps/
│   ├── api/                    # FastAPI backend
│   │   ├── routes/             # auth, jobs, scoring, applications, review, settings, profile
│   │   ├── services/           # discovery, search_discovery, scoring, cv_service,
│   │   │                       # fact_checker, scheduler, sqs_service, email_service
│   │   ├── models/             # Pydantic models (job, profile, application, score, user)
│   │   ├── db/                 # MongoDB connection + collection index setup
│   │   └── middleware/         # Rate limiting (120 req/min)
│   └── web/                    # Next.js 14 frontend
│       ├── app/                # pages: dashboard, jobs, applications, profile, settings, review
│       ├── components/         # shadcn/ui components + nav
│       └── lib/                # API client, auth context
├── packages/
│   └── prompts/                # Bedrock prompt templates (scoring, Stage 1 tailor, Stage 2 fact-check)
├── workers/                    # SQS worker processes (scoring, application, browser, discovery)
├── docker/                     # Dockerfiles per service
├── infrastructure/
│   └── terraform/              # ECS cluster, ECR repos, SQS queues, IAM roles
└── .github/workflows/
    └── deploy.yml              # Lint → type-check → build+push ECR → deploy ECS
```

---

## Local Setup

### Prerequisites

- Python 3.11+
- Node.js 20+
- MongoDB (local or Atlas URI)
- AWS credentials (for Bedrock; SQS/S3 optional in dev)

### Backend

```bash
cd apps/api
cp .env.example .env        # fill in values
pip install -r requirements.txt
python -m apps.api.main     # or: uvicorn apps.api.main:app --reload
```

API available at `http://localhost:8000`. Swagger docs at `/docs`.

### Frontend

```bash
cd apps/web
cp .env.local.example .env.local   # set NEXT_PUBLIC_API_URL=http://localhost:8000
npm install
npm run dev
```

Frontend available at `http://localhost:3000`.

---

## Environment Variables

See `.env.example` for full reference. Key variables:

| Variable | Description |
|---|---|
| `MONGODB_URI` | MongoDB connection string |
| `AWS_REGION` | AWS region (default `us-east-1`) |
| `BEDROCK_MODEL_ID` | Claude 3.5 Sonnet model ID |
| `BEDROCK_HAIKU_MODEL_ID` | Claude 3 Haiku model ID |
| `SQS_*_QUEUE_URL` | SQS queue URLs (5 queues; leave empty to disable in dev) |
| `JWT_SECRET` | Generate with `openssl rand -hex 32` |
| `RESEND_API_KEY` | Email delivery for password reset |
| `SERPAPI_KEY` | SerpAPI key for Google Jobs search layer |
| `GOOGLE_CSE_KEY` / `GOOGLE_CSE_ID` | Google Custom Search (optional, 100 req/day free) |
| `DISCOVERY_CONFIGS` | JSON array of board configs (`[{"source":"greenhouse","board_token":"stripe"}]`) |

---

## API Endpoints

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/v1/auth/register` | Register user |
| `POST` | `/api/v1/auth/login` | Login, get JWT tokens |
| `POST` | `/api/v1/auth/refresh` | Refresh access token |
| `GET/PUT` | `/api/v1/profile` | Candidate profile (skills, experience, preferences) |
| `GET` | `/api/v1/jobs` | Paginated job list with status/source filters |
| `POST` | `/api/v1/jobs/discover` | Trigger manual discovery run |
| `POST` | `/api/v1/scoring/score-pending` | Batch score all `DISCOVERED` jobs |
| `POST` | `/api/v1/scoring/score/{job_id}` | Score single job |
| `POST` | `/api/v1/applications/prepare` | Generate tailored CV + cover letter for a job |
| `GET` | `/api/v1/applications` | Paginated application list |
| `GET` | `/api/v1/applications/{id}` | Application detail (CV markdown, cover letter, audit result) |
| `GET` | `/api/v1/review` | Review queue items |
| `PUT` | `/api/v1/settings/discovery` | Update discovery schedule + board configs |
| `GET` | `/health` | Service health |
| `GET` | `/health/db` | MongoDB connectivity check |

---

## CI/CD

Push to `main` triggers:

1. **API lint + type check** — ruff, mypy
2. **Web lint + type check** — ESLint, tsc
3. **Build + push** — 3 Docker images to ECR (api, worker, browser)
4. **Deploy** — force-new ECS deployment across 5 services (api, scoring worker, application worker, browser worker, discovery worker)
5. **Wait** — polls until API service is stable

---

## Safety Guarantees

- **Non-fabrication** — Stage 1 prompt explicitly prohibits inventing any facts not present in the candidate profile
- **Dual-stage audit** — independent LLM at temperature=0 re-reads the CV against ground truth; retries on failure
- **Never-guess policy** — browser worker outputs `UNKNOWN_ANSWER` for ambiguous portal fields and routes to human review
- **Deduplication** — SHA-256 `job_hash` unique index prevents duplicate job storage across all discovery sources
- **Rate limiting** — 120 requests/minute per IP enforced at middleware level
