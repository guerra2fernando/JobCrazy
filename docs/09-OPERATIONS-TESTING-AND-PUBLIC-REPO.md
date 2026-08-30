# Operations, Testing, and Public Repository

## 1. Operating posture

JobCrazy v1 is a single-user personal system. It does not need enterprise governance, exhaustive testing, or elaborate multi-tenant security. It does need enough correctness to avoid false candidate claims, duplicate submissions, quota overflow, exposed credentials, and unrecoverable browser ambiguity.

## 2. Minimal mandatory test suite

### 2.1 Truth tests

- Missing profile values remain unresolved.
- No fallback identity, phone, email, location, authorization, sponsorship, or experience values exist.
- Each generated material claim maps to verified fact IDs.
- A hallucinated metric causes document audit failure.
- Legal answers require exact canonical values.

### 2.2 Policy tests

- Remote restricted to an ineligible region is rejected.
- European eligible location passes.
- Required relocation is rejected.
- Explicit salary maximum below threshold is rejected.
- Missing salary follows policy and is not assumed.
- Excluded core requirement is rejected.
- Score 74 does not prepare; score 75 does.

### 2.3 Idempotency and quota tests

- URL variants map to the same application fingerprint.
- Concurrent attempts cannot create two applications for one fingerprint.
- Concurrent final-submit reservations cannot exceed 30.
- Reprocessing the same queue message does not submit again.
- `SUBMIT_CLICKED_UNCONFIRMED` cannot auto-retry.

### 2.4 Browser tests

- ATS fixture fields are discovered and classified.
- Values are verified after fill.
- Exact CV bytes are uploaded.
- Dry-run cannot activate final submit.
- Before/after screenshots contain real bytes.
- Confirmation classifier distinguishes success, validation failure, and ambiguity.
- Human-entered fields survive resume.

### 2.5 API/MCP tests

- `start_run` is idempotent and asynchronous.
- Read tools do not mutate state.
- Live mode is explicit.
- Invalid policy overrides fail before creating work.
- Handoff links require authentication and expire.

## 3. ATS fixtures

Store sanitized HTML fixtures or small local test forms that reproduce supported ATS structures. Never commit HTML captured from a real candidate's filled application.

Fixture set per adapter:

- Basic contact and upload form.
- Custom narrative question.
- Select/radio/checkbox controls.
- Optional demographic section.
- Unknown required legal question.
- Validation error.
- Success confirmation.
- Changed selector/layout regression.

Tests do not replace live dry runs because ATS behavior and anti-bot systems change.

## 4. Observability

Use structured JSON logs with:

```text
timestamp
level
service
environment
run_id
application_id
job_id
worker_id
browser_provider
ats_family
adapter_version
state
event
reason_code
duration_ms
```

Never log:

- Bearer tokens.
- AWS or Cloudflare credentials.
- Full candidate profile.
- Raw legal/demographic answers.
- Full live-view URLs.
- Full form payloads.

Useful metrics:

- Queue depth and age.
- Active/stale leases.
- Runs by status.
- Applications by terminal status.
- ATS/provider success rate.
- Handoff frequency and resolution time.
- Browser session duration.
- Quota consumed.
- Model calls and failures.
- Evidence upload failures.

## 5. Alerts for v1

Minimal alerts/notifications:

- Human handoff requested.
- Run completed.
- Run failed or stalled.
- Browser worker has no heartbeat.
- DLQ receives a message.
- Evidence upload fails after a submission attempt.
- Daily quota reaches 30.

Email, dashboard notification, or a simple webhook is sufficient initially.

## 6. Runbook

### Stop all new submissions

1. Set `LIVE_SUBMISSION_ENABLED=false` in production configuration.
2. Pause scheduled runs.
3. Stop enqueueing browser tasks.
4. Let an application already in `SUBMITTING` finish observation.
5. Do not purge queues until messages and states are reconciled.

### Stuck browser worker

1. Check the application lease heartbeat.
2. Inspect browser provider/session state.
3. Inspect the latest application event and evidence.
4. If no submit click occurred, allow lease expiry and retry.
5. If a submit click may have occurred, mark unconfirmed and do not retry automatically.

### Stuck handoff

1. Generate a fresh live-view URL if the session is active.
2. Extend within configured limits if the user requests it.
3. On expiry, capture state and mark failed/expired.
4. Close the provider session.
5. Continue other applications.

### Incorrect answer discovered

1. Pause the run.
2. Correct the canonical profile and create a new profile version.
3. Identify applications using the old answer through answer manifests.
4. Do not rewrite historical evidence.
5. Resume only new applications with the new profile version or start a new run.

### Suspected duplicate

1. Stop automatic retry.
2. Compare external ATS ID, confirmation evidence, and history.
3. Add a reconciliation event.
4. Correct fingerprint normalization if needed.

## 7. Public repository rules

### Never commit

```text
.env or real environment files
candidate.json with real data
PROFILE.md or GOAL.md containing private details
master_cv.md or original CV files
application PDFs
screenshots or session recordings
MongoDB dumps
Terraform state or tfvars
AWS credentials
Cloudflare API tokens
service tokens or JWT secrets
signed evidence URLs
```

### Safe to commit

- Source code.
- Architecture documentation.
- Fictional `.example` profile/goal files.
- Environment variable names with blank/example values.
- Sanitized ATS fixtures.
- Terraform modules without state/secrets.
- Wrangler configuration using bindings and secret names.

### Repository hygiene

- Run a secret scanner before the first push and in CI.
- Use GitHub secret scanning if available for the public repository.
- Pin GitHub Actions to trusted major versions initially; pin commits later if desired.
- Use GitHub OIDC for AWS deployments.
- Use scoped Cloudflare API tokens.
- Keep generated evidence directories ignored.
- Review `git diff --cached` before every push involving configuration.

If a secret is accidentally committed, rotate it immediately. Removing it from the latest commit is not sufficient because public Git history and caches may retain it.

## 8. Minimal security baseline

Even with one user:

- Require authentication for dashboard, API, MCP, evidence, and handoffs.
- Keep S3/R2 evidence private.
- Hash service tokens at rest.
- Use HTTPS only.
- Keep browser live-view links short-lived.
- Validate redirect and target domains in browser adapters.
- Do not expose arbitrary browsing through JobCrazy APIs.
- Use task roles instead of AWS keys in containers.
- Separate deployment credentials from runtime credentials.
- Add a global live-submission kill switch.

This is intentionally smaller than a multi-user security program.

## 9. Cost controls

- One browser at a time.
- Cap discovery results.
- Hard-filter before model calls where possible.
- Cache immutable job normalization.
- Use smaller/cheaper models for extraction and classification after validating quality.
- Close browser sessions promptly after terminal state.
- Limit session recording to debugging/configured runs if cost or retention becomes material.
- Set AWS budgets and Cloudflare usage alerts when production begins.

## 10. Operational review cadence

After each of the first ten live submissions, review:

- Submitted facts and answers.
- Before/after evidence.
- Confirmation classification.
- ATS adapter issues.
- Handoff cause.
- Duplicate identity.

After the system is trustworthy, review daily summary and only inspect failures, handoffs, and unconfirmed outcomes.

