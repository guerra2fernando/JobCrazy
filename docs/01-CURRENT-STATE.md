# Current Repository State and Gap Analysis

## 1. Executive assessment

The repository is a broad CareerAgent prototype with useful domain models, a dashboard, discovery connectors, scoring and CV services, queue workers, and AWS Terraform. It should be evolved rather than discarded.

The critical missing component is a real, evidence-producing application executor. The existing browser path is a simulation. Several current fallback values also violate the new product contract and must be removed before any live submission.

## 2. Existing components worth retaining

### 2.1 Web application

Location: `apps/web`

Useful assets:

- Next.js App Router application.
- Authentication context and API client.
- Dashboard, jobs, applications, profile, settings, and review screens.
- Reusable UI components.
- Existing status and score visualizations.

Required changes:

- Add runs, live progress, evidence, and handoff screens.
- Replace review-only semantics with resumable live handoffs.
- Add profile import/provenance review.
- Add policy editor and daily quota display.
- Add accurate status names from the application state machine.
- Prepare the app for Cloudflare Workers deployment.
- Add a committed ESLint configuration; the current `next lint` command opens an interactive first-run prompt in CI/non-interactive environments.
- Resolve the current TypeScript errors around the unavailable `Geist` export for Next.js 14 and unsupported `asChild` props in navigation/menu components.

### 2.2 FastAPI backend

Location: `apps/api`

Useful assets:

- FastAPI application and route organization.
- JWT authentication.
- MongoDB connection and collection initialization.
- Profile, jobs, scoring, applications, review, and settings routes.
- Pydantic models and service boundaries.

Required changes:

- Add durable run orchestration endpoints.
- Filter every user-owned query by the authenticated user, even though v1 is single-user.
- Introduce policy snapshots and quota reservation.
- Add evidence and handoff endpoints.
- Add service-token authentication for MCP and CLI.
- Prevent long-running work from executing inside request handlers.
- Make response schemas consistent and versioned.

### 2.3 Discovery

Locations:

- `apps/api/services/discovery.py`
- `apps/api/services/search_discovery.py`
- `apps/api/services/normalizer.py`
- `workers/discovery/main.py`

Useful assets:

- Greenhouse, Lever, and Ashby discovery support.
- Search discovery layers.
- Normalized job representation.
- SHA-256 job hashing.
- SQS integration.

Required changes:

- Preserve external ATS job identifiers explicitly.
- Store the immutable raw source payload and retrieval timestamp.
- Canonicalize application URLs separately from discovery URLs.
- Apply hard filters before enqueueing expensive scoring when possible.
- Attach every discovered job to a run through a run-job relation rather than mutating one global job lifecycle.
- Make discovery terms candidate/run-specific.

### 2.4 Scoring

Locations:

- `apps/api/services/scoring.py`
- `packages/prompts/scoring_prompt.py`
- `workers/scoring/main.py`

Useful assets:

- Multi-dimensional scoring model.
- Bedrock integration with deterministic fallback.
- Score records and explanations.

Required changes:

- Separate hard eligibility from soft scoring.
- Change default auto-apply threshold from the legacy value to policy-controlled `75`.
- Version the prompt and scoring algorithm.
- Save the exact profile/policy/job snapshots used for each score.
- Prohibit fallback scoring from turning incomplete jobs into auto-apply candidates.
- Add role-family features suitable for growth and marketing rather than software-engineering-biased examples.

### 2.5 CV tailoring and fact checking

Locations:

- `apps/api/services/cv_service.py`
- `apps/api/services/fact_checker.py`
- `packages/prompts/stage1_tailor.py`
- `packages/prompts/stage2_factcheck.py`
- `workers/application/main.py`

Useful assets:

- Two-stage generation and audit concept.
- Versioned CV metadata and hashes.
- Application preparation worker.

Critical defects:

- The fallback CV contains generic software-engineering claims that may not exist in the profile.
- The fallback cover letter contains broad claims that may not be verified.
- Stored S3 keys may be created without an actual corresponding upload.
- The current implementation primarily stores Markdown, while browser forms normally require a real PDF or DOCX file.
- Cover letters are not audited with the same rigor as CVs.

Required changes:

- Build a verified fact ledger before generation.
- Render a real PDF and store its content hash, media type, byte size, and object key.
- Audit the CV and cover letter claim-by-claim.
- Fail closed when model output cannot be parsed or verified.
- Preserve the exact artifact submitted.

### 2.6 Browser automation

Locations:

- `packages/browser/agent.py`
- `packages/browser/form_interpreter.py`
- `packages/browser/state_machine.py`
- `workers/browser/main.py`

Useful assets:

- A preliminary state-machine abstraction.
- Form-field and browser-session models.
- A review-item concept.
- A separate browser worker image.

Critical defects that block live use:

- The agent creates a hard-coded list of fields instead of inspecting the page DOM.
- It does not launch Playwright in `BrowserAgent.execute_application`.
- Screenshot paths are synthetic strings, not captured files.
- Document upload is a state transition only; no actual upload occurs.
- Submission is a state transition only; no actual click occurs.
- Success is asserted without observing a confirmation page.
- The CLI defines `--dry-run` with `default=True`, so the flag cannot enable live mode.
- Missing first name, last name, email, phone, location, LinkedIn, portfolio, authorization, and years-of-experience values fall back to invented data.
- Unknown questions route to a review record but there is no durable same-session resume.

Required response:

- Treat the current browser agent as a scaffold only.
- Replace its execution internals with real Playwright/CDP operations.
- Replace fallback values with strict resolution results.
- Preserve the interface only where it remains useful.

### 2.7 Persistence

Location: `apps/api/db/collections.py`

Useful assets:

- Unique job hash.
- Unique `(user_id, job_id)` application index.
- Status and timestamp indexes.
- Browser-session and review-item collections.

Required changes:

- Add `runs`, `run_jobs`, `policy_versions`, `candidate_fact_sources`, `quota_reservations`, `evidence_artifacts`, and `handoffs`.
- Use an application fingerprint containing ATS and external job ID.
- Add atomic lease and idempotency fields.
- Add evidence integrity hashes.
- Add unique indexes for active handoffs and quota reservations.

### 2.8 Scheduling and queues

Locations:

- `apps/api/services/scheduler.py`
- `apps/api/services/sqs_service.py`
- `infrastructure/terraform/sqs.tf`

Useful assets:

- APScheduler for periodic discovery.
- SQS queues and dead-letter queues.
- Independent workers for major stages.

Required changes:

- Make the run, not the global job status, the orchestration unit.
- Persist orchestration state so an API restart does not lose the schedule or active run.
- Add a browser execution lease and heartbeat.
- Add explicit retry classification: retryable, blocked, handoff, or terminal.
- Ensure SQS acknowledgment happens only after the application state is durably updated.

### 2.9 Infrastructure

Locations:

- `infrastructure/terraform`
- `.github/workflows/deploy.yml`
- `docker`
- `docker-compose.yml`

Useful assets:

- ECS, ECR, ALB, SQS, S3, networking, and MongoDB Atlas Terraform.
- Separate Dockerfiles for API, general worker, and browser worker.
- GitHub Actions build and ECS deployment workflow.

Gaps:

- The local workspace was not initially a Git repository.
- The new public GitHub repository is empty at the time this assessment was written.
- The workflow assumes AWS roles and provisioned resources that may not exist yet.
- The frontend image is not built or deployed by the current workflow despite an ECR repository being declared.
- Terraform has not yet been validated against the authenticated AWS account.
- Cloudflare deployment configuration does not exist.
- `wrangler` is available via `npx`, not as a global command in the current environment.
- Docker is not currently discoverable on the shell `PATH` and must be verified before local image builds.

## 3. Public repository implications

The repository is public. Before the first push:

- Do not commit `.env`, AWS credentials, Cloudflare tokens, MongoDB URIs, API tokens, candidate data, CV files, screenshots, or application evidence.
- Keep only redacted examples such as `candidate.example.json`.
- Ensure Terraform state and variable files remain ignored.
- Add automated secret scanning in the lightweight CI phase.
- Treat Git history as permanent; never commit a secret with the intention of deleting it later.

## 4. Reuse versus rewrite decision

| Area | Decision | Reason |
|---|---|---|
| Next.js UI | Extend | Existing pages and components are useful. |
| FastAPI | Extend | Existing service and model organization reduces time to production. |
| MongoDB Atlas | Retain for v1 | Migration provides little immediate user value. |
| SQS/S3/Bedrock | Retain for v1 | Existing code and Terraform already depend on them. |
| Browser agent internals | Rewrite | Current behavior is simulated and unsafe. |
| Browser models/state machine | Refactor and reuse | The abstractions are useful after statuses are corrected. |
| Review queue | Replace with handoff queue | The product now requires a live, resumable session. |
| Cloudflare | Add at edge and browser provider | Provides the public hostname, live view, and human handoff. |
| Full Cloudflare-native backend | Defer | Avoids blocking v1 on a platform migration. |

## 5. First implementation rule

No deployment work should be used to hide missing browser functionality. The first milestone is a local, real Greenhouse dry run that captures actual screenshots and stops before submission. Once that works, connect it to queues, handoff, and production infrastructure.
