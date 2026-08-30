# API, CLI, Python, MCP, and Web Contract

## 1. Design rule

All clients control the same durable server-side run. The web dashboard is not privileged orchestration logic, and MCP is not a separate agent implementation.

The first response to `start_run` must be fast and contain a run ID. Long work proceeds asynchronously.

## 2. Authentication for v1

Two authentication modes are sufficient:

- Browser session/JWT for the dashboard.
- One revocable service token for CLI, Python, and MCP.

The service token is stored in the user's local environment or client credential store, never in Git. A later multi-user version can add OAuth.

## 3. REST API

Base path: `/api/v1`

### 3.1 Profile

```text
POST /profile/import
GET  /profile
PUT  /profile
GET  /profile/facts
PUT  /profile/facts/{fact_id}
GET  /profile/validation
POST /profile/activate
```

`POST /profile/import` accepts multipart CV upload or Markdown. It returns an import job ID. Activation is refused while required identity fields are absent, but dry-run exploration may still be allowed.

### 3.2 Policies and goals

```text
GET  /goals
POST /goals
GET  /goals/{goal_id}
PUT  /goals/{goal_id}
GET  /policies
POST /policies
GET  /policies/{policy_id}
```

Policies are versioned. Editing creates a new version.

### 3.3 Runs

```text
POST /runs
GET  /runs
GET  /runs/{run_id}
POST /runs/{run_id}/pause
POST /runs/{run_id}/resume
POST /runs/{run_id}/cancel
GET  /runs/{run_id}/events
GET  /runs/{run_id}/report
```

Create request:

```json
{
  "goal_id": "goal_growth_marketing",
  "policy_id": "policy_default_v3",
  "mode": "live",
  "overrides": {
    "minimum_match_score": 75,
    "max_final_submit_attempts": 30
  },
  "idempotency_key": "client-generated-uuid"
}
```

Create response:

```json
{
  "run_id": "run_01J...",
  "status": "QUEUED",
  "mode": "live",
  "created_at": "...",
  "links": {
    "self": "/api/v1/runs/run_01J...",
    "events": "/api/v1/runs/run_01J.../events",
    "report": "/api/v1/runs/run_01J.../report"
  }
}
```

Valid modes:

```text
discover_only
prepare_only
dry_run_browser
live
```

Only `live` can activate a final submit control.

### 3.4 Applications

```text
GET  /applications
GET  /applications/{application_id}
GET  /applications/{application_id}/answers
GET  /applications/{application_id}/evidence
POST /applications/{application_id}/retry
POST /applications/{application_id}/reconcile
```

`retry` must refuse submitted, unconfirmed-click, duplicate, and quota-terminal applications unless a user supplies an explicit administrative override and reason.

### 3.5 Handoffs

```text
GET  /handoffs
GET  /handoffs/{handoff_id}
POST /handoffs/{handoff_id}/live-view
POST /handoffs/{handoff_id}/complete
POST /handoffs/{handoff_id}/submitted-manually
POST /handoffs/{handoff_id}/skip
POST /handoffs/{handoff_id}/fail
```

Live-view response:

```json
{
  "handoff_id": "handoff_01J...",
  "application_id": "app_01J...",
  "live_view_url": "https://...time-limited...",
  "expires_at": "...",
  "reason_code": "UNKNOWN_LEGAL_QUESTION",
  "instructions": "Answer the highlighted work authorization question, then select Done.",
  "completed_fields": 14,
  "total_required_fields": 15
}
```

Do not return a stored expired URL. Generate a new time-limited URL on request.

### 3.6 Health and readiness

```text
GET /health/live
GET /health/ready
GET /health/dependencies
```

`ready` checks database connectivity and configuration presence without calling every external provider. `dependencies` is authenticated and reports queue, storage, model, and browser-provider checks.

## 4. Event stream

Use server-sent events or bounded polling for the dashboard. Events contain summaries, never raw secrets or full answers.

```json
{
  "event_id": "evt_01J...",
  "run_id": "run_01J...",
  "type": "application.handoff_requested",
  "timestamp": "...",
  "data": {
    "application_id": "app_01J...",
    "company": "Example",
    "position": "Growth Manager",
    "reason_code": "CAPTCHA"
  }
}
```

Event types include:

```text
run.started
run.progress
run.paused
run.completed
job.discovered
job.rejected
job.scored
application.prepared
application.browser_started
application.handoff_requested
application.submitting
application.submitted
application.skipped
application.failed
```

## 5. CLI

Executable name: `jobcrazy`

Suggested commands:

```bash
jobcrazy profile import ./my-cv.pdf
jobcrazy profile validate
jobcrazy profile show
jobcrazy goal validate ./GOAL.md
jobcrazy run start --goal ./GOAL.md --mode live
jobcrazy run status <run-id>
jobcrazy run watch <run-id>
jobcrazy run report <run-id> --format table
jobcrazy handoff list
jobcrazy handoff open <handoff-id>
jobcrazy run cancel <run-id>
```

CLI configuration:

```text
JOBCRAZY_API_URL=https://jobcrazy.lengrowth.com/api/v1
JOBCRAZY_TOKEN=<local secret>
```

The CLI must not embed AWS or Cloudflare credentials. It talks only to the JobCrazy API.

## 6. Python SDK

Package shape:

```python
from jobcrazy import JobCrazy

client = JobCrazy(
    base_url="https://jobcrazy.lengrowth.com/api/v1",
    token=os.environ["JOBCRAZY_TOKEN"],
)

run = client.runs.start(
    goal="growth and marketing roles; remote or Europe",
    mode="live",
    minimum_match_score=75,
    max_final_submit_attempts=30,
)

for event in client.runs.watch(run.id):
    print(event.type, event.summary)

report = client.runs.report(run.id)
```

The initial SDK can be a thin typed HTTP wrapper. Do not duplicate decision logic in the SDK.

## 7. MCP server

Transport:

- Remote Streamable HTTP at `https://jobcrazy.lengrowth.com/mcp` for Codex and Claude Code.
- Optional local STDIO wrapper that forwards to the API for development.

MCP server instructions should begin with a compact rule:

```text
JobCrazy runs autonomous job searches and applications server-side. Starting a live run may submit real applications without approval. Always show the selected goal, live/dry-run mode, score threshold, and daily submission limit before calling start_run. Use run_status or run_report after starting; do not wait inside start_run.
```

### 7.1 MCP tools

#### `jobcrazy_profile_status`

Read-only. Returns whether the active profile is valid for live automation, missing canonical fields, and active policy summary.

#### `jobcrazy_start_run`

Write/destructive classification because it may cause external submissions.

Inputs:

```json
{
  "goal": "string or saved goal ID",
  "mode": "discover_only | prepare_only | dry_run_browser | live",
  "minimum_match_score": 75,
  "max_final_submit_attempts": 30,
  "idempotency_key": "uuid"
}
```

Returns immediately with run ID and normalized policy.

#### `jobcrazy_run_status`

Read-only. Returns counts, current stage, active application, handoff count, quota use, and latest event cursor.

#### `jobcrazy_run_report`

Read-only. Returns final or current reconciled report.

#### `jobcrazy_list_handoffs`

Read-only. Returns pending handoffs without exposing live URLs.

#### `jobcrazy_get_handoff`

Read-only but sensitive. Returns instructions and a short-lived live-view link.

#### `jobcrazy_complete_handoff`

Write. Marks human work done and resumes automation.

#### `jobcrazy_cancel_run`

Write. Initiates safe cancellation.

#### `jobcrazy_get_application`

Read-only. Returns a redacted application summary and evidence links.

### 7.2 Codex configuration example

```toml
[mcp_servers.jobcrazy]
url = "https://jobcrazy.lengrowth.com/mcp"
bearer_token_env_var = "JOBCRAZY_TOKEN"
required = true
tool_timeout_sec = 60

[mcp_servers.jobcrazy.tools.jobcrazy_start_run]
approval_mode = "approve"
```

The user may choose automatic approval for the live-run tool after confirming the configuration. The server remains responsible for quota and policy enforcement.

### 7.3 Claude Code configuration example

```bash
claude mcp add --transport http jobcrazy \
  https://jobcrazy.lengrowth.com/mcp \
  --header "Authorization: Bearer ${JOBCRAZY_TOKEN}"
```

Keep the token in environment expansion or a local secret facility, not a checked-in `.mcp.json` literal.

## 8. Web dashboard

Required v1 pages:

### Dashboard

- Active run and progress.
- Today's quota: attempted/30.
- Confirmed submissions.
- Pending handoffs.
- Recent failures.
- Start-run control with live-mode warning.

### Profile

- Upload/import CV.
- Review extracted facts and provenance.
- Edit canonical answers.
- Show unknown sensitive answers.
- Activate profile.

### Goals and policy

- Role families and keywords.
- Locations and remote constraints.
- Salary threshold/currency.
- Exclusions.
- Score threshold.
- Daily limit.
- Unknown-field behavior.

### Run detail

- Stage counts.
- Event timeline.
- Jobs and decisions.
- Applications.
- Pause/cancel.
- Final report.

### Handoff

- Live browser view in a new tab or embedded where permitted.
- Company, role, blocker, completed fields, and instructions.
- Done, submitted manually, skip, and fail actions.

### Application evidence

- Job description snapshot.
- Score and reasons.
- Submitted CV download.
- Redacted answers with provenance.
- Before/after screenshots.
- State transitions.
- Final status.

## 9. Example user prompts

### Codex or Claude Code

```text
Use JobCrazy to start a live autonomous run for my saved growth and marketing goal. Use the active candidate profile, minimum score 75, remote or Europe only, no relocation, and at most 30 final submission attempts today. Submit automatically when all mandatory answers are grounded. If a human blocker occurs, keep the prefilled browser session alive and notify me with the handoff link. Return the run ID now and summarize the final report when I ask later.
```

### Dry run

```text
Run JobCrazy in dry_run_browser mode against up to five eligible Greenhouse jobs. Fill and validate the real forms, capture evidence, but do not activate any final submit control.
```

## 10. MCP implementation references

- [Codex and ChatGPT MCP configuration](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)
- [Claude Code MCP configuration](https://docs.anthropic.com/en/docs/claude-code/mcp)

Recheck current client authentication and transport behavior during implementation. The API contract in this document should remain stable even if client configuration syntax changes.
