# CareerAgent — Phases 6-8 Design Spec

> Covers: search-based job discovery (Google/DuckDuckGo/LinkedIn), discovery config UI, resume upload, and AI-native browser application agent.

---

## Phase 6 — Search-Based Job Discovery

### Problem

Current discovery only hits Greenhouse / Lever / Ashby public board APIs. Misses:
- Companies using Workday, iCIMS, SAP SuccessFactors, Taleo, SmartRecruiters
- LinkedIn postings
- Any job not on the 3 supported boards

### Three-layer strategy

**Layer 1 — SerpAPI Google Jobs engine (primary)**
- SerpAPI `google_jobs` engine returns structured JSON: title, company, location, apply_link, description, schedule_type, work_from_home, salary_range
- No scraping complexity. Covers LinkedIn jobs when they surface in Google Jobs
- $50/mo for 5k searches
- Fallback engines: `bing`, `duckduckgo`

**Layer 2 — DuckDuckGo HTML scrape → LinkedIn public pages (free)**
- DuckDuckGo HTML endpoint (`duckduckgo.com/html/`) is not bot-protected
- Query: `site:linkedin.com/jobs/view "senior software engineer" "remote"`
- Extracts LinkedIn job URLs from results
- Playwright fetches each public LinkedIn job page (accessible without login)
- Claude Haiku extracts structured job data from raw HTML — no selectors, no regex
- Rate limit: 1 req/3s, rotate User-Agent strings

**Layer 3 — Google Custom Search JSON API (free: 100 req/day)**
- Query example: `site:greenhouse.io OR site:lever.co "software engineer" "remote" after:2026-07-01`
- Finds board URLs for companies not in configured board list
- Normalizer detects board type from URL pattern, routes to existing fetchers

### Search query builder

Auto-built from user profile:
```
("{title1}" OR "{title2}") ("{loc1}" OR "remote") ({skill1} OR {skill2} OR {skill3}) -internship -junior
```
Sources: `target_titles[]`, `target_locations[]`, top 3 skills from `skills[]`

User can override with manual keyword string in settings.

### New service

```
apps/api/services/search_discovery.py  — SearchDiscoveryService
```

Key methods:
- `search_google_jobs(query, page)` → SerpAPI call
- `search_duckduckgo(query)` → aiohttp GET, parse result links
- `fetch_and_extract_job(url)` → Playwright page fetch → Claude Haiku extraction
- `discover_via_search(profile, config, dry_run)` → orchestrates all layers, deduplicates, stores

### Claude Haiku job extraction prompt

For any HTML page (LinkedIn, Workday, custom careers page):
```
Extract job posting data from the HTML below. Return JSON only:
{ title, company, location, is_remote, salary_min, salary_max, description, apply_url, requirements[] }
Extract ONLY what is explicitly stated. Null for missing fields.
HTML: {html_truncated_to_8k_chars}
```

### `POST /api/v1/jobs/discover` extended

New body field:
```json
{ "sources": "boards|search|all", "dry_run": false }
```
Default: `"boards"` (backwards compatible). `"all"` runs both in parallel.

### New env vars

```
SERPAPI_KEY=
GOOGLE_CSE_KEY=
GOOGLE_CSE_ID=
PLAYWRIGHT_HEADLESS=true
```

---

## Phase 7 — Resume Upload + Discovery Config Frontend

### 7A — Resume Upload

**Backend route** (new):
```
POST /api/v1/profile/upload-resume
Content-Type: multipart/form-data
Field: file (.pdf | .txt | .md)

Response 200:
{ "parsed": UserProfileDocument, "warnings": string[] }
```

Pipeline:
1. pdfplumber extracts text from PDF (or reads .txt/.md directly)
2. Text → existing `ProfileParserService.parse_resume_text()` → Claude Haiku extracts all fields
3. Returns parsed profile + list of fields that couldn't be extracted (`warnings`)
4. Frontend shows diff: "these fields will be filled/overwritten" + confirm button
5. On confirm: `PUT /api/v1/profile/me`

New dep: `pdfplumber>=0.10.0`

**Frontend** (on existing `/profile` page):
- "Import from Resume" card at top
- File input (accept=".pdf,.txt,.md")
- Upload → loading → diff preview modal
- Confirm/Cancel

### 7B — Discovery Config UI (`/settings` page)

New page: `apps/web/app/settings/page.tsx`

**Tab 1: Job Board Targets**
- Table: Source | Board ID | Delete button
- Add row form: source dropdown (greenhouse/lever/ashby) + ID input + Add
- Saves to backend on change

**Tab 2: Search Discovery**
- Toggle: enable search-based discovery
- Checkboxes: SerpAPI / DuckDuckGo / Google CSE
- Auto-generated query preview (read-only, built from profile)
- Manual keyword override textarea
- Max results slider: 10–200

**Tab 3: Schedule**
- Radio: Manual only / Every 6h / Every 12h / Daily
- Stored per-user, APScheduler triggers background task

**Backend routes** (new):
```
GET  /api/v1/settings/discovery
PUT  /api/v1/settings/discovery
```

`user_settings` MongoDB collection schema:
```json
{
  "user_id": "...",
  "board_configs": [
    {"source": "greenhouse", "board_token": "stripe"}
  ],
  "search_config": {
    "enabled": true,
    "use_serpapi": true,
    "use_duckduckgo": true,
    "use_google_cse": false,
    "keyword_override": null,
    "max_results": 50
  },
  "schedule_hours": null
}
```

Discovery trigger endpoint reads this instead of hardcoded fallback.

---

## Phase 8 — AI-Native Browser Application Agent

### Core design principle

**Zero platform-specific code.** No CSS selectors, no XPath, no regex on page content, no ATS-specific modules. Every form on every ATS is handled by the same vision+action loop:

1. Screenshot current page
2. Claude vision decides next action
3. Playwright executes using semantic selectors (role/label/text)
4. Repeat until submitted or stuck

Handles Workday, iCIMS, Greenhouse, Lever, Taleo, SmartRecruiters, custom forms — without writing a single platform-specific line.

### Architecture

Separate Python process (own Docker container / ECS task):

```
apps/worker/
├── main.py                   — SQS long-poll loop
├── browser_agent.py          — Vision+action loop
├── actions.py                — Playwright semantic executor
├── application_context.py    — Loads job+cv+profile from MongoDB
└── requirements.txt          — playwright, anthropic, motor, boto3
```

### browser_agent.py — Core loop

```python
class BrowserApplicationAgent:
    MAX_STEPS = 40

    async def run(self, application_id: str, provided_answers: dict = {}) -> AgentResult:
        ctx = await ApplicationContext.load(application_id, db)

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True)
            page = await browser.new_page()
            await page.goto(ctx.job.url)

            history = []
            for step in range(self.MAX_STEPS):
                screenshot_b64 = base64.b64encode(
                    await page.screenshot(full_page=False)
                ).decode()

                action = await self._decide_action(ctx, screenshot_b64, history, provided_answers)

                if action.type == "done":
                    await self._mark_submitted(application_id)
                    return AgentResult(success=True)

                if action.type == "unknown_answer":
                    await self._create_review_item(application_id, action)
                    await self._mark_needs_attention(application_id)
                    return AgentResult(success=False, paused=True, review_item_id=...)

                await self._execute_action(page, action)
                history.append({"step": step, "action": action.model_dump()})

            await self._mark_failed(application_id, "max_steps_exceeded")
            return AgentResult(success=False)
```

### _decide_action — Claude vision call

```python
SYSTEM_PROMPT = """
You are an autonomous job application agent controlling a real browser.
You see a screenshot. Return the next single action as JSON.

Candidate profile (ONLY use these facts, never invent anything):
{profile_summary}

Pre-answered questions (use these exact values if field matches):
{provided_answers}

Rules:
1. Never fabricate any fact not in the candidate profile.
2. If a required field cannot be answered from the profile or provided_answers → type=unknown_answer.
3. Do not check marketing/newsletter consent boxes.
4. If you see a CAPTCHA → type=unknown_answer, question_text="CAPTCHA detected".
5. On confirmation/thank-you page → type=done.

Return ONLY this JSON, no other text:
{
  "type": "click|type|select|scroll|wait|done|unknown_answer",
  "target_description": "human description of element",
  "value": "text to type or option label (null for click/scroll/wait)",
  "question_text": "full question if type=unknown_answer",
  "field_context": "surrounding label context if type=unknown_answer",
  "reasoning": "one sentence"
}
"""

async def _decide_action(self, ctx, screenshot_b64, history, provided_answers) -> Action:
    response = await anthropic_client.messages.create(
        model="claude-opus-4-5",
        max_tokens=512,
        system=SYSTEM_PROMPT.format(
            profile_summary=ctx.profile_summary(),
            provided_answers=json.dumps(provided_answers),
        ),
        messages=[{
            "role": "user",
            "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": screenshot_b64}},
                {"type": "text", "text": f"Step {len(history)+1}. Last 5 actions: {json.dumps(history[-5:])}"}
            ]
        }]
    )
    return Action.model_validate_json(response.content[0].text)
```

### actions.py — Semantic Playwright executor

Playwright's `get_by_role`, `get_by_label`, `get_by_text` use accessible names — NOT CSS selectors or regex against page source. Claude's `target_description` is passed as the accessible name pattern.

```python
async def execute_action(page: Page, action: Action):
    desc = action.target_description

    if action.type == "click":
        for locator in [
            page.get_by_role("button", name=re.compile(desc, re.I)),
            page.get_by_role("link", name=re.compile(desc, re.I)),
            page.get_by_text(re.compile(desc, re.I)),
        ]:
            if await locator.count() > 0:
                await locator.first.click()
                return

    elif action.type == "type":
        for locator in [
            page.get_by_label(re.compile(desc, re.I)),
            page.get_by_placeholder(re.compile(desc, re.I)),
            page.get_by_role("textbox", name=re.compile(desc, re.I)),
        ]:
            if await locator.count() > 0:
                await locator.first.fill(action.value or "")
                return

    elif action.type == "select":
        locator = page.get_by_label(re.compile(desc, re.I))
        await locator.first.select_option(label=action.value)

    elif action.type == "scroll":
        await page.evaluate("window.scrollBy(0, 500)")

    elif action.type == "wait":
        await page.wait_for_timeout(2000)
```

Note: `re.compile` above is used as Playwright's accessible-name matcher — it matches element labels/roles in the accessibility tree, NOT raw HTML text. This is semantic, not brittle.

### Review queue resume flow

When agent pauses with `unknown_answer`:
1. `ReviewItem` created in MongoDB (existing schema)
2. User resolves on `/review` page
3. `POST /api/v1/review/{id}/resolve` saves `{ answer, remember_for_future }`
4. **New**: if `remember_for_future=true`, also appends to `application.custom_qa_answers`
5. **New**: review resolve endpoint re-enqueues application to SQS with `provided_answers`

SQS resume message:
```json
{
  "event": "APPLICATION_RESUME",
  "application_id": "...",
  "provided_answers": {
    "Do you require visa sponsorship?": "No",
    "Years of Python experience?": "8"
  }
}
```

Worker receives this, re-navigates to job URL, runs loop again — this time Claude will fill the previously unknown fields from `provided_answers`.

### CAPTCHA handling

Phase 8 initial: CAPTCHA → `unknown_answer` → human solves via review queue.
Phase 9 (future): integrate 2captcha/CapSolver API, attempt auto-solve before human fallback.

### Model selection

| Task | Model | Why |
|---|---|---|
| Browser action decisions | `claude-opus-4-5` | Best vision accuracy on form UI |
| HTML job extraction (search) | `claude-haiku-4-5-20251001` | High volume, cheap, fast |
| CV tailoring (existing) | Bedrock Claude Sonnet | Stays on Bedrock for AWS cost allocation |
| Fact checker (existing) | Bedrock Claude Haiku | Stays on Bedrock |

### Worker SQS loop

```python
# apps/worker/main.py
async def main():
    sqs = SQSService()
    while True:
        messages = await sqs.receive_messages(
            settings.SQS_BROWSER_APP_QUEUE_URL, max_messages=1, wait_time=20
        )
        for msg in messages:
            body = json.loads(msg["Body"])
            agent = BrowserApplicationAgent(db=db)
            provided = body.get("provided_answers", {})
            await agent.run(body["application_id"], provided_answers=provided)
            await sqs.delete_message(settings.SQS_BROWSER_APP_QUEUE_URL, msg["ReceiptHandle"])

asyncio.run(main())
```

### Worker Dockerfile

```dockerfile
FROM mcr.microsoft.com/playwright/python:v1.47.0-noble
WORKDIR /app
COPY apps/worker/requirements.txt .
RUN pip install -r requirements.txt
COPY . .
CMD ["python", "-m", "apps.worker.main"]
```

---

## Missing infra before each phase can run

| Phase | Needs |
|---|---|
| 6 (SerpAPI) | `SERPAPI_KEY` |
| 6 (DDG+Playwright) | `playwright install chromium` in API container |
| 6 (Google CSE) | `GOOGLE_CSE_KEY`, `GOOGLE_CSE_ID` |
| 7A (resume upload) | `pdfplumber` pip install |
| 7B (settings) | No new infra — MongoDB `user_settings` collection auto-created |
| 8 (browser agent) | `ANTHROPIC_API_KEY`, SQS `browser-app-queue`, ECS task or EC2 for worker, Playwright worker Docker image |

---

## Build order

```
Phase 6a — SearchDiscoveryService (SerpAPI + DDG + Claude extraction)
Phase 6b — Extend /jobs/discover sources param + load configs from user_settings
Phase 7a — POST /api/v1/profile/upload-resume + pdfplumber
Phase 7b — Resume upload UI on /profile page  
Phase 7c — /settings page UI + GET/PUT /api/v1/settings/discovery backend
Phase 8a — apps/worker/browser_agent.py + actions.py + application_context.py
Phase 8b — apps/worker/main.py SQS loop + Dockerfile
Phase 8c — Review resolve → re-enqueue resume flow
```
