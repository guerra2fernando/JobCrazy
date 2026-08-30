# Next-Agent Implementation Prompt

Use the following prompt to begin implementation. It is intentionally scoped to the first real vertical slice and repository/deployment preparation. The next agent should not try to implement every roadmap phase in one pass.

```text
GOAL:
Begin implementing JobCrazy from the documentation in this repository and carry the first safe vertical slice as far as possible. JobCrazy is a single-user, automation-first job application agent. Total unattended automation is the primary path; human live-browser handoff is only a fallback for genuine blockers.

REPOSITORY:
https://github.com/guerra2fernando/JobCrazy

PUBLIC TARGET:
https://jobcrazy.lengrowth.com

START BY READING, IN ORDER:
1. docs/README.md
2. docs/00-PRODUCT-CONTRACT.md
3. docs/01-CURRENT-STATE.md
4. docs/02-TARGET-ARCHITECTURE.md
5. docs/03-TRUTH-POLICY-AND-SCORING.md
6. docs/04-APPLICATION-LIFECYCLE-AND-HANDOFF.md
7. docs/05-API-CLI-MCP-CONTRACT.md
8. docs/06-DATA-AND-EVIDENCE.md
9. docs/07-CLOUDFLARE-AWS-DEPLOYMENT.md
10. docs/08-PHASED-IMPLEMENTATION-PLAN.md
11. docs/09-OPERATIONS-TESTING-AND-PUBLIC-REPO.md

EXECUTION PRIORITY:
1. Verify the Git repository, public-repository hygiene, tool availability, and current code behavior.
2. Implement Phase 1 from docs/08-PHASED-IMPLEMENTATION-PLAN.md: strict candidate truth, removal of every invented fallback, real PDF artifacts, real Playwright DOM inspection, a deterministic Greenhouse adapter, real uploads, real screenshots, and an enforced dry-run barrier before final submit.
3. Add only the minimal tests needed for truth, dry-run safety, form filling, duplicate identity, and evidence integrity.
4. Run and demonstrate the Greenhouse dry-run acceptance criteria with a fixture and, when safe and available, a public real form without submitting.
5. Prepare the Cloudflare frontend/browser and AWS deployment configuration only where it does not distract from the real browser vertical slice.
6. Do not enable live submission until all Phase 1 gates pass.

NON-NEGOTIABLE INVARIANTS:
- Never invent candidate facts or use placeholder personal values.
- Missing values remain null/unresolved.
- Never infer legal, citizenship, visa, sponsorship, demographic, or work-authorization answers.
- Total automation is the default when all mandatory fields are grounded.
- Human handoff is a fallback, not a routine approval gate.
- Dry-run mode must be structurally unable to click final submit.
- Do not claim screenshots, uploads, or submissions unless real artifacts/observations exist.
- Never submit twice after an ambiguous submit outcome.
- Preserve duplicate prevention and the future 30-attempt daily quota contract.
- Do not commit secrets, candidate data, CVs, screenshots, Terraform state, or evidence to this public repository.
- Preserve user-authored changes and avoid destructive Git operations.

PLATFORM DIRECTION:
- Cloudflare owns jobcrazy.lengrowth.com and is the preferred Browser Run/Live View provider.
- Keep the existing AWS-native FastAPI, MongoDB Atlas, SQS, S3, Bedrock, and ECS design for v1 where that is faster than rewriting.
- Browser execution must sit behind a provider interface because Cloudflare Browser Run is identifiable as bot traffic; retain a local/AWS Chromium fallback path.
- AWS CLI and Cloudflare Wrangler authentication are expected to be available, but inspect and plan before applying infrastructure.
- Use npx wrangler if wrangler is not globally installed.

WORKING STYLE:
- Inspect before editing.
- Maintain a short execution plan and update it as work completes.
- Make implementation changes, run focused verification, and keep documentation synchronized.
- Prefer a narrow working Greenhouse slice over broad simulated ATS coverage.
- If blocked by credentials, external account setup, or a destructive infrastructure decision, complete all safe local work and report the exact blocker.
- Do not stop at a high-level plan: implement and verify the next concrete phase.

END-OF-RUN HANDOFF:
- Summarize files changed and behavior implemented.
- List commands/tests run and results.
- State which Phase 1 acceptance criteria pass or fail.
- Identify any public-repository or deployment risks.
- Give the exact next implementation step.
```

