# JobCrazy Documentation

This directory is the implementation contract for JobCrazy. It describes the intended product, the current repository gaps, the target architecture, the application policy, human handoff, integration surfaces, deployment, and the phased delivery plan.

JobCrazy is initially a single-user system for the repository owner. It discovers suitable jobs, evaluates them against verified candidate facts and explicit preferences, prepares grounded application material, completes forms, requests human intervention when necessary, and records evidence for every outcome.

## Read this first

The current repository contains a substantial prototype, but it does **not** yet perform real browser submissions. In particular, `packages/browser/agent.py` simulates a fixed form, screenshot paths are placeholders, and `packages/browser/form_interpreter.py` contains invented fallback values. The existing README describes the intended system more strongly than the implementation currently warrants.

Do not enable live submission until the Phase 1 acceptance criteria in [08-PHASED-IMPLEMENTATION-PLAN.md](./08-PHASED-IMPLEMENTATION-PLAN.md) pass.

## Documents

1. [00-PRODUCT-CONTRACT.md](./00-PRODUCT-CONTRACT.md) — scope, principles, terminology, and v1 success criteria.
2. [01-CURRENT-STATE.md](./01-CURRENT-STATE.md) — repository inventory, reusable components, defects, and gaps.
3. [02-TARGET-ARCHITECTURE.md](./02-TARGET-ARCHITECTURE.md) — control plane, execution plane, browser providers, Cloudflare/AWS boundary, and component responsibilities.
4. [03-TRUTH-POLICY-AND-SCORING.md](./03-TRUTH-POLICY-AND-SCORING.md) — candidate truth model, hard filters, scoring, canonical answers, salary rules, and non-fabrication.
5. [04-APPLICATION-LIFECYCLE-AND-HANDOFF.md](./04-APPLICATION-LIFECYCLE-AND-HANDOFF.md) — state machine, browser behavior, human takeover, retries, resumption, and terminal outcomes.
6. [05-API-CLI-MCP-CONTRACT.md](./05-API-CLI-MCP-CONTRACT.md) — REST, Python, CLI, MCP, web, events, and example commands.
7. [06-DATA-AND-EVIDENCE.md](./06-DATA-AND-EVIDENCE.md) — collections, identifiers, idempotency, evidence bundle, screenshots, reports, and retention.
8. [07-CLOUDFLARE-AWS-DEPLOYMENT.md](./07-CLOUDFLARE-AWS-DEPLOYMENT.md) — `jobcrazy.lengrowth.com`, Cloudflare Workers, Browser Run, AWS backend, secrets, CI/CD, and rollback.
9. [08-PHASED-IMPLEMENTATION-PLAN.md](./08-PHASED-IMPLEMENTATION-PLAN.md) — ordered milestones, deliverables, acceptance criteria, and stop/go gates.
10. [09-OPERATIONS-TESTING-AND-PUBLIC-REPO.md](./09-OPERATIONS-TESTING-AND-PUBLIC-REPO.md) — minimal tests, observability, operations, public-repository hygiene, and incident handling.
11. [10-NEXT-AGENT-IMPLEMENTATION-PROMPT.md](./10-NEXT-AGENT-IMPLEMENTATION-PROMPT.md) — ready-to-paste implementation prompt for the next agent.

## Locked v1 decisions

- Single user only.
- Public product URL: `https://jobcrazy.lengrowth.com`.
- Cloudflare owns the public edge, frontend deployment, and preferred remote browser/human-handoff provider.
- The existing AWS-native Python backend may remain on AWS for v1 to minimize rewrites.
- MongoDB Atlas, AWS SQS, S3, and Bedrock remain acceptable for v1.
- Greenhouse, Lever, and Ashby are the first supported ATS families.
- Workday is deferred until the first three adapters work reliably.
- Maximum 30 final submission attempts per calendar day in the configured candidate timezone.
- Minimum eligible score is 75 unless a run overrides it within an allowed policy range.
- A human may intervene midway through a live browser session.
- Total automation is always attempted first; human handoff is an exception path, never a routine approval gate.
- Before handoff, JobCrazy fills every field it can answer and uploads prepared documents.
- Unknown legal or work-authorization questions always require handoff or a configured skip; they are never guessed.
- No invented candidate facts, placeholder personal data, or guessed answers are allowed.
- Every attempted application produces an evidence record and terminal status.

## Documentation precedence

When documents conflict, use this order:

1. `00-PRODUCT-CONTRACT.md`
2. `03-TRUTH-POLICY-AND-SCORING.md`
3. `04-APPLICATION-LIFECYCLE-AND-HANDOFF.md`
4. API and data contracts
5. Deployment and roadmap documents
6. Existing source-code comments and the legacy root README
