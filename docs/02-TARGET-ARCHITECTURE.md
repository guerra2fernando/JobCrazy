# Target Architecture

## 1. Architectural objective

The architecture must make one long-running JobCrazy run available through several clients without placing orchestration responsibility in those clients. Codex, Claude Code, Python, the CLI, and the web dashboard invoke the same API. Closing the initiating client must not stop the run.

The v1 architecture is intentionally hybrid:

- Cloudflare owns `jobcrazy.lengrowth.com`, the web edge, browser session visibility, and the preferred Browser Run execution provider.
- AWS retains the existing Python application services, MongoDB connectivity, SQS orchestration, S3 evidence, and Bedrock inference until migration has clear value.
- Cloudflare Browser Run is integrated behind a browser-provider interface because Cloudflare documents that Browser Run requests are always identifiable as bot traffic. A local/AWS Chromium provider remains a planned fallback for ATS sites that reject Browser Run.

## 2. System context

```text
┌──────────────────────────────────────────────────────────────┐
│ Control surfaces                                             │
│ Web dashboard · Codex MCP · Claude Code MCP · CLI · Python   │
└─────────────────────────────┬────────────────────────────────┘
                              │ HTTPS / Streamable HTTP MCP
┌─────────────────────────────▼────────────────────────────────┐
│ Cloudflare edge                                               │
│ jobcrazy.lengrowth.com                                        │
│ TLS · static/Next frontend · API proxy · optional Access      │
└─────────────────────────────┬────────────────────────────────┘
                              │ authenticated origin request
┌─────────────────────────────▼────────────────────────────────┐
│ JobCrazy API and run controller                               │
│ FastAPI · policy · profile · run APIs · handoff APIs · MCP    │
└───────────────┬──────────────────┬───────────────────────────┘
                │                  │
          MongoDB Atlas           SQS
                │                  │
┌───────────────▼──────────────────▼───────────────────────────┐
│ Execution workers                                             │
│ Discovery · Eligibility/Scoring · Documents · Browser         │
└───────────────┬──────────────────┬───────────────────────────┘
                │                  │
        Bedrock / model API       BrowserProvider
                                   ├─ Cloudflare Browser Run
                                   └─ AWS/local Chromium fallback
                                          │
                                   Greenhouse / Lever / Ashby
                                          │
                          S3 evidence · live handoff · reports
```

## 3. Architectural principles

### 3.1 Server-side durability

`start_run` creates persistent state and enqueues work. It never tries to finish the run inside an HTTP or MCP request. Every stage can be retried after process restarts.

### 3.2 Automation first

The happy path has no approval stage:

```text
eligible → score ≥ threshold → prepare → validate → submit → confirm
```

Handoff is a side branch entered only for a blocker:

```text
form execution → blocker → prefill/save → live handoff → resume → submit/confirm
```

### 3.3 Deterministic gates around probabilistic models

Models help parse, rank, and phrase. Deterministic code owns location rules, salary rules, exclusions, duplicate prevention, confidence thresholds, quota, state transitions, and final submission eligibility.

### 3.4 Adapter-first browser automation

Each supported ATS gets a deterministic adapter. A generic form agent is a fallback, not the default.

### 3.5 Evidence before assertion

The database must never claim that a screenshot, file upload, or submission exists unless the corresponding artifact or observed browser state exists.

### 3.6 Provider isolation

Browser, model, queue, and object-store implementations sit behind interfaces. This makes the Cloudflare/AWS boundary movable without changing product behavior.

## 4. Components

### 4.1 Cloudflare edge application

Responsibilities:

- Serve the frontend at `jobcrazy.lengrowth.com`.
- Terminate TLS through a Cloudflare Custom Domain.
- Proxy `/api/*` and `/mcp` to the private or guarded API origin.
- Preserve streaming responses for run events and MCP.
- Add a correlation ID when absent.
- Optionally enforce Cloudflare Access for the single-user dashboard.
- Never embed origin credentials in browser-delivered JavaScript.

Deployment choice:

- Attempt a non-destructive vinext compatibility migration for the existing Next.js application.
- If Next.js 14 compatibility blocks vinext, use the Cloudflare OpenNext adapter or deploy a static export while retaining FastAPI rendering responsibilities.
- Do not upgrade the entire frontend framework solely to deploy v1 unless compatibility requires it.

### 4.2 JobCrazy API

Responsibilities:

- Candidate profile and verified fact management.
- Goal and policy validation.
- Run creation, pause, resume, cancel, and reporting.
- Job and application queries.
- Handoff creation and completion endpoints.
- Evidence metadata and signed object access.
- MCP transport and tool implementation.
- Service-token and user authentication.

The API should remain stateless between requests except for database and queue state.

### 4.3 Run controller

The run controller is a service layer, not necessarily a new deployable in Phase 1.

Responsibilities:

- Snapshot the goal, candidate profile version, policy version, and model configuration.
- Create stage tasks.
- Track stage counts and run status.
- Stop enqueueing new submission work after cancel or quota exhaustion.
- Mark the run complete only when no active or retryable work remains.
- Reconcile stuck tasks by lease expiry.

Suggested run statuses:

```text
CREATED
QUEUED
DISCOVERING
PROCESSING
WAITING_FOR_HUMAN
PAUSED
CANCELLING
COMPLETED
COMPLETED_WITH_ERRORS
CANCELLED
FAILED
```

A run may remain `PROCESSING` while one application waits for a human if other applications can continue. Use `WAITING_FOR_HUMAN` only when all remaining work is blocked by handoffs.

### 4.4 Discovery worker

Inputs:

- Run ID.
- Search and board configuration.
- Candidate role/location preferences.
- Discovery budget.

Outputs:

- Normalized job records.
- Run-job relations.
- Duplicate counts.
- Eligibility tasks.

It must preserve external ATS IDs and raw payload snapshots.

### 4.5 Eligibility and scoring worker

Processing order:

1. Check duplicate submission history.
2. Evaluate hard filters using deterministic rules.
3. Reject or flag missing job information.
4. Calculate match score.
5. Persist breakdown and decision.
6. Enqueue document preparation for eligible jobs meeting the threshold.

Hard-filter rejection must not be overridden by a high model score.

### 4.6 Document worker

Responsibilities:

- Load the immutable candidate fact ledger and job snapshot.
- Select relevant verified facts.
- Produce CV and optional cover letter drafts.
- Audit every material claim.
- Render actual PDF artifacts.
- Upload the artifacts.
- Persist hashes and provenance.
- Enqueue browser execution only after artifacts are retrievable.

### 4.7 Browser executor

Responsibilities:

- Acquire a single application lease.
- Re-check eligibility, duplicate status, run cancellation, and quota availability.
- Select the ATS adapter.
- Create or reconnect to a browser session.
- Navigate and identify the application form.
- Resolve, fill, and validate fields.
- Upload exact prepared artifacts.
- Capture evidence before final submit.
- Reserve daily quota atomically.
- Submit without approval when validation passes.
- Confirm the outcome and capture after evidence.
- Trigger a handoff only for a genuine blocker.
- Heartbeat its lease and browser session.
- Store action logs without sensitive raw values.

### 4.8 Browser provider interface

Proposed interface:

```python
class BrowserProvider(Protocol):
    async def create_session(self, *, recording: bool) -> BrowserSession: ...
    async def reconnect(self, session_id: str) -> BrowserSession: ...
    async def create_live_view(self, session_id: str, expires_in: int) -> str: ...
    async def request_handoff(self, session_id: str, instructions: str) -> HandoffHandle: ...
    async def capture(self, session_id: str, label: str, full_page: bool) -> CapturedArtifact: ...
    async def close(self, session_id: str) -> None: ...
```

Provider implementations:

#### Cloudflare Browser Run

Primary v1 provider because it offers Live View, structured human handoff, and session recording. The worker may connect through CDP from an external Node helper or a small Cloudflare Worker. Python support must be validated; if the current Python Playwright client cannot use required Cloudflare-specific CDP commands reliably, isolate provider interaction in a TypeScript browser service rather than forcing it into FastAPI.

Constraints:

- Browser Run traffic is identifiable as bot traffic.
- Keep-alive is an inactivity timeout; active sessions require periodic commands.
- Live-view URLs must be treated as credentials and stored only until expiry.
- Session recordings mask input values by default and are supplementary evidence, not a replacement for structured answer logs.

#### AWS/local Chromium

Fallback provider for sites incompatible with Browser Run.

Phase 1 can use local Playwright for development. The production fallback may run the existing browser Docker image on ECS. Human live takeover for this provider is deferred unless Browser Run rejection rates make it necessary; a later implementation can add a secured CDP/noVNC bridge.

### 4.9 ATS adapters

Proposed contract:

```python
class AtsAdapter(Protocol):
    family: str
    async def matches(self, page, job) -> bool: ...
    async def open_application(self, page, job) -> None: ...
    async def inspect(self, page) -> FormManifest: ...
    async def fill(self, page, resolved_answers, files) -> FillResult: ...
    async def validate(self, page) -> ValidationResult: ...
    async def submit(self, page) -> SubmitObservation: ...
    async def confirm(self, page) -> ConfirmationResult: ...
```

Adapter order:

1. Greenhouse.
2. Lever.
3. Ashby.
4. Generic accessible-form fallback.
5. Workday after v1.

Adapters own selectors and ATS-specific navigation. Shared services own truth resolution, policy, quota, evidence, and status.

### 4.10 Handoff coordinator

Responsibilities:

- Create one active handoff per application.
- Preserve session ID, target/page ID, reason, and form manifest.
- Ask the browser provider for a time-limited live URL.
- Notify the web dashboard through polling or server-sent events.
- Accept `completed`, `submitted_manually`, `skipped`, or `failed` responses.
- Wake the application task.
- Expire stale handoffs and classify them deterministically.

Cloudflare structured handoff is preferred. If direct workflow suspension is not implemented initially, persist the handoff and requeue the application on completion.

### 4.11 Evidence service

Responsibilities:

- Upload bytes before creating finalized metadata.
- Calculate SHA-256 hashes.
- Generate short-lived signed download URLs.
- Redact or limit artifact exposure in public-facing logs.
- Maintain an application evidence manifest.

S3 remains the v1 store. R2 migration is optional because its S3-compatible API makes it a low-risk later change.

### 4.12 Reporting service

Reports are computed from durable records, not log messages. The report groups results by run, status, ATS, score, and reason. Counts must reconcile to the run-job relation table.

## 5. End-to-end sequence

```text
1. Client calls start_run(goal, policy overrides).
2. API snapshots profile and policy; returns run_id.
3. Discovery stores normalized jobs and run-job rows.
4. Eligibility rejects hard mismatches.
5. Scoring ranks eligible jobs.
6. Document worker prepares and audits files for score >= 75.
7. Browser worker fills and validates the ATS form.
8a. Fully resolved: capture → quota reserve → submit → confirm.
8b. Blocked: capture → create live handoff → human acts → resume at validation.
9. Application reaches a terminal state.
10. Run completes when every run-job row is terminal or intentionally deferred.
11. Client retrieves the reconciled report.
```

## 6. Scaling assumptions for v1

- One user.
- One active run by default.
- One concurrent browser session by default.
- Up to 200 discovered jobs per run.
- Up to 30 final submission attempts per day.
- Browser work is serialized initially to simplify session and quota correctness.
- Discovery and scoring may run concurrently in bounded batches.

These constraints eliminate the need for complex distributed coordination while preserving interfaces that can scale later.

## 7. Cloudflare-native future option

After v1 is stable, the backend may migrate incrementally:

- S3 → R2.
- SQS → Cloudflare Queues.
- APScheduler/run controller → Cloudflare Workflows and Cron Triggers.
- MongoDB → D1 only if relational migration is justified.
- FastAPI → Workers or Cloudflare Containers.
- Bedrock → provider-neutral model gateway or Workers AI where quality is adequate.

This is not a v1 prerequisite.

