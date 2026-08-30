# Phased Implementation Plan

## 1. Delivery strategy

The shortest credible route to production is a narrow real pipeline, followed by integrations and deployment. Do not spend the first phase polishing the dashboard or migrating cloud services while browser submission remains simulated.

Every phase has a stop/go gate. A phase is complete only when its acceptance criteria are demonstrated with stored evidence.

## Phase 0 — Repository and contract baseline

### Objective

Make the public repository safe, versioned, and truthful before implementation begins.

### Work

1. Initialize Git on `main` and connect the empty GitHub repository.
2. Inspect ignored and untracked files for secrets and personal data.
3. Add the documentation set as the implementation contract.
4. Add a prominent prototype-status notice to the root README.
5. Ensure examples contain fictional data only.
6. Add placeholders for `candidate.example.json`, `PROFILE.example.md`, and `GOAL.example.md` without real candidate content.
7. Gate the existing GitHub deployment workflow so documentation or early code pushes do not attempt an unprepared ECS deployment.
8. Record tool prerequisites and current environment observations.

### Deliverables

- Public Git repository with clean history.
- Detailed architecture and product documents.
- Safe example configuration.
- No real candidate information.

### Acceptance criteria

- `git status` is understood and clean after commit.
- Git remote points to `guerra2fernando/JobCrazy`.
- A secret scan reports no committed credentials.
- README does not claim that simulated submission is production-ready.
- CI can run without requiring production deployment secrets.

### Stop/go gate

Do not import a real CV or create real `.env` values until ignore rules and repository scanning are verified.

## Phase 1 — Truth foundation and real Greenhouse dry run

### Objective

Replace fabricated values and simulated browser behavior with a real, non-submitting vertical slice.

### Workstream 1: strict candidate truth

1. Add versioned candidate/profile models and fact provenance.
2. Implement CV import to normalized Markdown and candidate facts.
3. Add exact source excerpts for extracted facts.
4. Replace all invented browser/form fallback values with `UNRESOLVED` results.
5. Remove generic software-engineering fallback claims from CV and cover-letter generation.
6. Add canonical-answer lookup with semantic field types.
7. Implement profile validation and activation.
8. Create private local sample candidate data outside Git for development.

### Workstream 2: real artifacts

1. Render a real PDF CV.
2. Upload or locally persist it through the artifact interface.
3. Verify hash, byte size, and readable PDF output.
4. Audit both CV and cover letter against fact IDs.
5. Store exact artifact metadata.

### Workstream 3: browser core

1. Replace the simulated field list with Playwright DOM inspection.
2. Implement `BrowserProvider` with local Chromium first.
3. Implement the Greenhouse adapter.
4. Implement field fingerprints and a form manifest.
5. Fill basic identity/contact fields and upload the PDF.
6. Handle text, textarea, select, radio, checkbox, autocomplete, and file inputs used by target fixtures.
7. Verify filled values.
8. Capture real screenshots.
9. Detect and record validation errors.
10. Identify the final submit control but block activation in dry-run mode.
11. Fix CLI mode selection so `dry_run_browser` and `live` are explicit and mutually exclusive.

### Workstream 4: minimum evidence

Store:

- Job description snapshot.
- Score and policy snapshot.
- CV artifact.
- Form manifest.
- Answer manifest with provenance.
- Form-opened screenshot.
- Before-submit dry-run screenshot.
- Final status `DRY_RUN_READY` or the appropriate failure/handoff reason.

### Minimal tests

- Missing identity fields never receive placeholders.
- Missing legal answers never default to `Yes` or `No`.
- Tailored claims require fact IDs.
- Dry-run mode cannot call the final submit method.
- Application fingerprint deduplicates URL variants.
- A fixture Greenhouse form fills expected fields and uploads the exact file.

### Acceptance criteria

- A real Greenhouse page or controlled fixture is opened with Playwright.
- Fields are discovered from the DOM, not constructed in code.
- The exact prepared PDF is attached.
- All automatic answers have provenance.
- A real before-submit screenshot exists and its hash matches stored metadata.
- No final submit action occurs in dry-run mode.
- An unknown mandatory legal question produces a handoff-required decision, not a guess.

### Stop/go gate

Do not enable any live submission until the browser dry run reaches a valid final form state on at least three representative Greenhouse forms and all artifacts can be inspected.

## Phase 2 — Automatic Greenhouse submission and durable run engine

### Objective

Submit automatically when validation succeeds, enforce quota/idempotency, and keep runs alive independently of clients.

### Workstream 1: run orchestration

1. Add `runs` and `run_jobs` collections.
2. Snapshot profile, policy, goal, and model configuration.
3. Add idempotent `POST /runs`.
4. Convert pipeline stages to run-scoped queue messages.
5. Add stage progress and reconciliation.
6. Add pause, resume, and safe cancellation.
7. Add worker leases and heartbeats.

### Workstream 2: eligibility and quota

1. Implement deterministic hard filters.
2. Change scoring threshold to the policy value, default 75.
3. Implement external-job-based application fingerprints.
4. Add unique application index.
5. Add atomic daily quota reservation.
6. Recheck policy, duplicate, and quota immediately before submit.

### Workstream 3: live submission

1. Implement Greenhouse final-submit identification.
2. Capture before-submit evidence.
3. Reserve quota.
4. Click final submit once.
5. Implement confirmation classifier.
6. Capture after-submit evidence.
7. Separate confirmed, unconfirmed, and failed outcomes.
8. Prevent automatic retry after a submit click.

### Workstream 4: report

1. Add run report endpoint.
2. Reconcile counts from run-job and application records.
3. Group results by ATS, status, score, and reason.
4. Display quota consumption.

### Acceptance criteria

- A run can start through REST and continue after the client disconnects.
- Hard-ineligible jobs never reach preparation.
- A duplicate cannot create a second active application.
- The 31st final submit attempt for the configured local date is rejected atomically.
- A complete eligible Greenhouse form submits without human approval.
- Before and after screenshots and exact answers are stored.
- Success is recorded only after confirmation evidence.
- A submit-clicked ambiguous result is not retried.

### Live gate

Start with one allowlisted real job/application chosen by the user. Then raise the live run limit gradually:

```text
1 → 3 → 5 → 10 → 30
```

The gate can be configuration, not a long-lived product restriction.

## Phase 3 — Cloudflare Browser Run and human handoff

### Objective

Make Cloudflare Browser Run the preferred production provider and enable same-session human takeover as an exception path.

### Workstream 1: provider integration

1. Create the Cloudflare browser service or provider module.
2. Connect through supported Playwright/CDP APIs.
3. Capture provider session IDs.
4. Enable session recording for debugging or configured runs.
5. Implement safe keep-alive and reconnect.
6. Add provider selection configuration.
7. Measure ATS bot/challenge behavior.

### Workstream 2: structured handoff

1. Add handoff collection and API.
2. Detect allowed blocker reasons.
3. Prefill and validate all resolvable fields before stopping.
4. Generate a short-lived Live View link.
5. Use structured Cloudflare handoff commands when available.
6. Add dashboard pending-handoff notification.
7. Implement Done, submitted manually, skip, and fail actions.
8. Reconnect and reinspect after completion.
9. Resume automatic submission when valid.
10. Expire and clean up abandoned sessions.

### Workstream 3: provider fallback

1. Record block/success metrics by ATS and provider.
2. Retain local Playwright for development.
3. Document and stub the ECS Chromium fallback.
4. Route by policy only after measured incompatibility.

### Acceptance criteria

- A Browser Run session opens a Greenhouse form and captures real evidence.
- A test blocker creates a live handoff with the already-filled form.
- The user can change one field in the live session.
- JobCrazy reconnects to the same page, preserves the human value, validates, and resumes.
- An expired link can be refreshed while the session remains alive.
- An abandoned handoff reaches a deterministic terminal state.
- Normal fully-resolved applications still submit automatically without handoff.

## Phase 4 — Codex, Claude Code, CLI, Python, and web controls

### Objective

Expose the durable run engine consistently across all requested control surfaces.

### Workstream 1: MCP

1. Implement Streamable HTTP MCP endpoint.
2. Add server instructions emphasizing live-mode impact and asynchronous runs.
3. Implement profile status, start, status, report, handoff, application, and cancel tools.
4. Mark tool metadata accurately as read-only or mutating.
5. Add bearer-token authentication.
6. Test with Codex.
7. Test with Claude Code.
8. Provide local and remote configuration examples.

### Workstream 2: CLI and Python

1. Create a thin Python SDK.
2. Create CLI commands over the SDK.
3. Add JSON and human-readable output.
4. Add run watch through SSE or polling.
5. Add browser-opening behavior for handoff URLs.

### Workstream 3: web dashboard

1. Add run creation and mode selection.
2. Show total automation as the default live path.
3. Add run progress and report.
4. Add handoff queue and live-view open action.
5. Add application evidence viewer.
6. Add profile provenance and canonical-answer editor.
7. Add daily quota display and kill switch.

### Acceptance criteria

- Codex starts a live run and receives a run ID without waiting for completion.
- Claude Code can do the same through the remote MCP endpoint.
- Python and CLI report the same counts as the web UI.
- A handoff link can be opened from the web and CLI.
- Closing Codex/Claude/CLI does not stop the run.
- No client needs AWS or Cloudflare credentials.

## Phase 5 — Lever and Ashby

### Objective

Expand deterministic ATS support without weakening evidence and truth guarantees.

### Lever adapter

- Detect hosted and embedded Lever forms.
- Handle multi-select and custom questions.
- Upload documents.
- Detect confirmation state.
- Add fixtures for representative variants.

### Ashby adapter

- Detect Ashby application routes and dynamic controls.
- Handle autocomplete and multi-step forms.
- Upload documents.
- Detect confirmation state.
- Add fixtures for representative variants.

### Shared requirements

- Reuse the same field resolver.
- Reuse policy, quota, idempotency, handoff, and evidence services.
- Track adapter version on every application.
- Fall back to generic inspection only when explicitly enabled.

### Acceptance criteria per ATS

- Three representative dry runs reach ready-to-submit state.
- One controlled real submission succeeds with evidence.
- One unknown-required-field scenario creates a resumable handoff.
- Duplicate and unconfirmed-submit behavior matches Greenhouse.

## Phase 6 — Production deployment at `jobcrazy.lengrowth.com`

### Objective

Deploy the validated application behind Cloudflare with the existing AWS backend.

### Workstream 1: repository/CI

1. Add validation CI and secret scanning.
2. Make production deploy manual initially.
3. Configure GitHub OIDC for AWS instead of long-lived keys.
4. Configure Cloudflare deployment token as a GitHub secret.
5. Build immutable image tags.

### Workstream 2: AWS

1. Format and validate Terraform.
2. Reconcile account, region, naming, and existing resources.
3. Plan before apply.
4. Provision or reuse MongoDB Atlas, SQS, S3, ECR, ECS, ALB, logs, and secrets.
5. Deploy with `LIVE_SUBMISSION_ENABLED=false`.
6. Verify health and dry-run worker behavior.

### Workstream 3: Cloudflare

1. Validate frontend compatibility.
2. Deploy preview Worker.
3. Configure API/MCP origin proxy.
4. Configure Browser Run binding/service.
5. Inspect existing DNS for `jobcrazy.lengrowth.com`.
6. Attach Custom Domain only after preview passes.
7. Optionally configure Cloudflare Access.

### Workstream 4: activation

1. Import the real candidate profile privately.
2. Validate canonical answers.
3. Run production `discover_only`.
4. Run production `dry_run_browser` against one job per enabled ATS.
5. Enable live Greenhouse only.
6. Submit one controlled application.
7. Enable Lever/Ashby after their gates pass.
8. Enable scheduled runs last.

### Acceptance criteria

- Public URL serves the dashboard over HTTPS.
- API and MCP are reachable only with valid authentication.
- Evidence objects are private.
- Browser Run handoff works from the production dashboard.
- Kill switch stops new submission actions.
- One end-to-end production application is confirmed.
- Rollback instructions are tested at least at the application-version level.

## Phase 7 — Scheduling and unattended daily operation

### Objective

Produce the “wake up to a report” experience.

### Work

1. Add one daily schedule in the candidate timezone.
2. Prevent overlapping active runs unless explicitly allowed.
3. Start with discovery and processing windows that avoid duplicate work.
4. Notify on handoff and final report.
5. Continue processing other jobs while one handoff waits.
6. Stop final submissions at the daily quota.
7. Generate a concise daily summary plus detailed evidence links.

### Acceptance criteria

- A scheduled run starts without a connected client.
- It never exceeds 30 final submit attempts for the local date.
- Pending handoffs generate a notification and appear in the dashboard.
- Unhandled handoffs do not corrupt or block unrelated applications.
- The daily report reconciles exactly.

## Phase 8 — Workday and generic fallback

### Objective

Increase coverage after the core adapters are reliable.

### Workday considerations

- Account creation and login.
- Tenant-specific variations.
- Multi-page navigation.
- Repeated profile fields.
- Session expiration.
- CAPTCHA/MFA frequency.
- Resume parsing and manual corrections.

Build Workday as its own adapter family. Do not treat it as a minor selector extension.

### Generic fallback

- Accessibility-tree and DOM-based form discovery.
- Bounded model-assisted semantic classification.
- No model-generated selectors executed without validation.
- Mandatory dry-run for an unseen domain/ATS signature before live submit, unless explicitly overridden.

### Acceptance criteria

- Generic fallback cannot submit when final control confidence is low.
- New ATS signatures are versioned and observable.
- Workday handoff preserves account/session state where possible.

## Phase 9 — Reliability and optional Cloudflare-native migration

### Reliability work

- Adapter fixture library and regression runs.
- Provider routing based on measured success.
- Confirmation reconciliation through email where desired.
- Better retry and failure replay tooling.
- Cost metrics.
- Artifact retention controls.
- More robust deployment rollbacks.

### Optional platform migration

- S3 to R2.
- SQS to Cloudflare Queues.
- Run orchestration to Workflows.
- API to Workers or Containers.

Migrate one provider at a time behind existing interfaces.

## 2. Priority order summary

```text
P0  Truth and real browser dry run
P0  Automatic Greenhouse submission with evidence
P0  Quota and duplicate guarantees
P0  Cloudflare Browser Run + fallback handoff
P1  MCP/CLI/Python/web control surfaces
P1  Lever and Ashby
P1  Production domain and scheduled daily runs
P2  Workday and generic ATS
P3  Full Cloudflare-native backend migration
```

## 3. Definition of “fast in production”

Fast does not mean skipping the four controls that prevent irreversible mistakes:

- No invention.
- No duplicate application.
- No quota overflow.
- No second submit after ambiguous outcome.

Everything else can be implemented minimally and improved after real usage data exists.

