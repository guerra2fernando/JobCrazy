# Cloudflare and AWS Deployment

## 1. Deployment outcome

The production application is publicly reached at:

```text
https://jobcrazy.lengrowth.com
```

Cloudflare owns the hostname, TLS, frontend Worker, and preferred Browser Run/handoff experience. The v1 backend may run on AWS because the repository already uses Python, ECS, SQS, S3, Bedrock, and MongoDB Atlas.

This is a deliberate hybrid architecture, not a failed Cloudflare deployment.

## 2. Verified local tooling state

At documentation time:

- GitHub CLI is authenticated to `guerra2fernando`.
- The remote repository `guerra2fernando/JobCrazy` exists, is public, and is empty.
- AWS CLI authentication works for the intended deployment account.
- Wrangler authentication works for Cloudflare account `Lengrowth`.
- Wrangler is available through `npx wrangler`; no global `wrangler` executable is on `PATH`.
- Cloudflare permissions include Workers, Queues, D1, R2-related services, Containers, and Browser Run.
- `jobcrazy.lengrowth.com` currently resolves through Cloudflare addresses.
- Docker was not discoverable on the current shell `PATH`; verify Docker Desktop or the CI build environment before local container builds.
- The first GitHub Actions run was accepted but neither validation job started because GitHub reported that the account is locked due to a billing issue. Resolve the GitHub account billing lock before relying on hosted CI/CD.

These are observations, not configuration committed to the repository. Account IDs and user identifiers must not be baked into source files unless they are intentionally non-secret configuration; prefer deployment variables.

## 3. Environments

Use two environments initially:

```text
development  local services and dry-run browser
production   jobcrazy.lengrowth.com and live submission
```

Add staging only when live changes become risky enough to justify its cost. Dry-run mode in production remains useful for validating real deployment behavior without submitting.

## 4. Cloudflare components

### 4.1 Frontend Worker

Name suggestion: `jobcrazy-web`

Responsibilities:

- Serve the Next.js dashboard.
- Route/proxy API and MCP traffic.
- Attach the Custom Domain.
- Add basic security and cache headers.
- Never cache authenticated API/MCP responses.

Recommended migration procedure:

1. Run the current Cloudflare-recommended Next.js compatibility check.
2. Attempt a non-destructive vinext initialization for the existing app.
3. Keep the normal Next.js development scripts until the Cloudflare build is verified.
4. If vinext cannot support the current Next.js 14 app, use OpenNext or a static export instead of broad application rewrites.
5. Deploy initially to a `workers.dev` preview.
6. Run smoke checks.
7. Attach `jobcrazy.lengrowth.com` as a Custom Domain.

The exact framework command may evolve; pin versions in `package-lock.json` after the compatibility experiment.

### 4.2 Custom Domain

Wrangler concept:

```jsonc
{
  "routes": [
    {
      "pattern": "jobcrazy.lengrowth.com",
      "custom_domain": true
    }
  ]
}
```

Before deployment, inspect existing DNS records for the hostname. A Cloudflare Custom Domain cannot be attached over a conflicting existing CNAME. Do not delete or replace DNS records until the target Worker is verified on its preview hostname and the exact record conflict is understood.

### 4.3 Browser Run

Name suggestion for a dedicated orchestration Worker: `jobcrazy-browser`

Responsibilities:

- Acquire/connect Browser Run sessions.
- Expose internal authenticated commands to the AWS browser executor or consume browser tasks directly.
- Enable session recording for diagnostic runs.
- Generate Live View links.
- Execute structured `Cloudflare.handoff` commands.
- Report handoff completion.

Do not expose a raw, unauthenticated CDP relay publicly.

Browser Run caveat:

Cloudflare documents that Browser Run requests are always identified as bot traffic. Therefore:

- Test each ATS in dry-run mode.
- Track block rates by provider and ATS.
- Keep `BrowserProvider` pluggable.
- Route incompatible ATS families to the AWS/local Chromium fallback when implemented.
- Do not attempt to misrepresent or bypass site defenses.

### 4.4 Optional Cloudflare Access

Because this is a single-user private dashboard on a public hostname, Cloudflare Access is a convenient outer gate. It is optional for the first deployment if application JWT authentication is already working, but recommended because it reduces public login exposure with little code.

Access must not block server-to-server MCP/API traffic unexpectedly. Use a service token or separate protected path policy when enabled.

## 5. AWS components retained for v1

### 5.1 ECS/Fargate

Services:

```text
jobcrazy-api
jobcrazy-worker-discovery
jobcrazy-worker-scoring
jobcrazy-worker-application
jobcrazy-worker-browser
```

For cost and speed, the first three general workers may be combined into one worker service with command-based dispatch. Keep the browser worker separate because it has different dependencies and resource behavior.

The current Terraform names use `career-agent`; renaming every resource is not required before functionality works. New public-facing names should use `jobcrazy`; infrastructure renaming can happen without destructive replacement only after reviewing the Terraform plan.

### 5.2 Application Load Balancer

The API origin needs HTTPS or a Cloudflare-to-origin strategy. Options:

1. Public HTTPS ALB restricted by application/service token.
2. Public ALB behind a Cloudflare proxied origin hostname.
3. Cloudflare Tunnel from the origin environment in a later phase.

Fastest v1 is a public HTTPS ALB plus an unguessable service credential and normal JWT/service-token authentication. Do not rely on obscurity alone.

### 5.3 SQS

Queues:

```text
discovery
scoring
document-preparation
browser-application
dead-letter queues
```

Add run ID and idempotency key to every message. Ensure visibility timeout exceeds expected stage duration or is extended by heartbeat.

### 5.4 S3

Use a private bucket with blocked public access. Store CVs, descriptions, answer manifests, screenshots, and evidence manifests. The API produces signed downloads.

### 5.5 Bedrock

Retain Bedrock initially. Model IDs in the current `.env.example` are historical and must be validated before deployment. Model choice is configuration, and stored application evidence records the actual model and prompt version.

### 5.6 MongoDB Atlas

Retain for v1. Confirm network access from ECS and create indexes during controlled startup/migration rather than relying on every API replica to race index creation.

## 6. Configuration and secrets

### Public configuration

Safe examples:

```text
ENVIRONMENT=production
AWS_REGION=us-east-1
MONGODB_DB_NAME=jobcrazy
FRONTEND_URL=https://jobcrazy.lengrowth.com
JOBCRAZY_PUBLIC_URL=https://jobcrazy.lengrowth.com
DEFAULT_TIMEZONE=Asia/Tbilisi
DEFAULT_DAILY_SUBMISSION_LIMIT=30
DEFAULT_MINIMUM_MATCH_SCORE=75
```

### Secrets

```text
MONGODB_URI
JWT_SECRET
JOBCRAZY_SERVICE_TOKEN_HASH
AWS credentials or task role
CLOUDFLARE_BROWSER_API_TOKEN
CLOUDFLARE_ACCOUNT_ID when treated as deployment config
SERPAPI_KEY
GOOGLE_CSE_KEY
RESEND_API_KEY
```

Use AWS task roles for AWS service access. Store AWS runtime secrets in Secrets Manager or Parameter Store. Store Cloudflare deployment secrets in GitHub Actions secrets and Worker secrets. Never add real values to `.env.example`.

## 7. Public GitHub repository setup

Initial repository actions:

```bash
git init -b main
git remote add origin https://github.com/guerra2fernando/JobCrazy.git
git add .
git commit -m "Document JobCrazy autonomous application architecture"
git push -u origin main
```

Before `git add`:

- Inspect `git status --ignored`.
- Scan tracked candidates for `.env`, candidate files, CVs, screenshots, state, and credentials.
- Run a secret scanner if available.
- Confirm `.gitignore` covers generated Cloudflare, Python, Node, Terraform, and evidence artifacts.

Do not run the current deployment workflow on the first documentation push unless required AWS secrets and infrastructure are prepared. Either temporarily make deployment manual or add a path/flag/environment gate.

## 8. CI/CD phases

### Phase A: documentation and validation

On pull requests and pushes:

- Python syntax/lint.
- Frontend type check/build when affected.
- Minimal unit tests.
- Secret scan.
- No automatic production deployment.

### Phase B: preview deploy

- Build the Cloudflare frontend preview.
- Build Docker images in GitHub Actions.
- Do not submit applications.
- Run API health and dry-run smoke tests.

### Phase C: controlled production deploy

- Deploy backend infrastructure or images.
- Wait for API readiness.
- Deploy Cloudflare frontend/edge.
- Run authenticated smoke checks.
- Run one configured browser dry run.
- Require an explicit workflow dispatch for live-mode enablement initially.

### Phase D: normal production deploy

After stable operation, deploy on merge to `main` with rollback protection. Live application runs remain independent scheduled/runtime operations and do not start merely because code was deployed.

## 9. Infrastructure validation order

1. Initialize Git and establish a clean baseline.
2. Verify required CLI versions.
3. Run Terraform formatting and validation without applying.
4. Inspect authenticated AWS account and region.
5. Import or reconcile any existing resources before applying.
6. Produce and review a Terraform plan.
7. Provision storage, queues, secrets placeholders, networking, and compute.
8. Deploy API in a non-live mode.
9. Verify database migrations/indexes.
10. Deploy workers with final submission disabled.
11. Deploy Cloudflare frontend preview.
12. Attach the production custom domain.
13. Configure Browser Run.
14. Complete dry-run ATS smoke tests.
15. Enable live mode through a separate environment flag.

## 10. Suggested feature flags

```text
LIVE_SUBMISSION_ENABLED=false
HUMAN_HANDOFF_ENABLED=true
BROWSER_PROVIDER=cloudflare
GENERIC_ATS_FALLBACK_ENABLED=false
WORKDAY_ENABLED=false
SCHEDULED_RUNS_ENABLED=false
MAX_BROWSER_CONCURRENCY=1
```

Turn on live submission only after the Greenhouse live gate passes. Enable ATS families individually.

## 11. Rollback

Application deployment rollback:

- Keep prior ECS task definitions and Cloudflare Worker versions.
- Roll back frontend and API independently.
- Pause new runs before backend rollback when schema behavior changed.

Operational kill switch:

- Set `LIVE_SUBMISSION_ENABLED=false`.
- Pause scheduled runs.
- Allow active `SUBMITTING` applications to reach an observed outcome.
- Stop new browser tasks.

Data rollback:

- Prefer forward fixes and immutable events.
- Never delete or rewrite submission evidence to make status appear clean.
- Use reconciliation events for corrections.

## 12. Full Cloudflare migration option

After v1:

- Move S3 artifacts to R2.
- Move SQS tasks to Cloudflare Queues with DLQs.
- Use Workflows for durable run orchestration and wait-for-event handoffs.
- Move the API to Workers or Containers.
- Evaluate D1 only after mapping MongoDB access patterns.

Migration must preserve API contracts, state-machine invariants, idempotency, and evidence IDs.

## 13. Current platform references

- [Cloudflare Next.js on Workers](https://developers.cloudflare.com/workers/framework-guides/web-apps/nextjs/)
- [Cloudflare Workers Custom Domains](https://developers.cloudflare.com/workers/configuration/routing/custom-domains/)
- [Cloudflare Browser Run Playwright](https://developers.cloudflare.com/browser-run/playwright/)
- [Connect to Browser Run from an external Node environment](https://developers.cloudflare.com/browser-run/cdp/playwright/)
- [Cloudflare Browser Run Human in the Loop](https://developers.cloudflare.com/browser-run/features/human-in-the-loop/)
- [Cloudflare Browser Run session recording](https://developers.cloudflare.com/browser-run/features/session-recording/)
- [Cloudflare Workflows wait-for-event example](https://developers.cloudflare.com/workflows/examples/wait-for-event/)
- [Cloudflare Queues dead-letter queues](https://developers.cloudflare.com/queues/configuration/dead-letter-queues/)

These links are the implementation-time source of truth for current APIs and limits. Recheck them before writing provider-specific code.
