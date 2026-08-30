# Product Contract

## 1. Product statement

JobCrazy is a single-user autonomous job-application system controlled from a web dashboard, Codex, Claude Code, a command-line interface, or Python. It discovers growth and marketing opportunities, applies deterministic eligibility rules, scores fit, generates grounded application documents, fills application forms, and submits when the system can do so confidently.

The primary path is total automation from discovery through confirmed submission. JobCrazy does not request routine approval and does not insert a human checkpoint before the final submit action. Only when automation cannot safely continue does JobCrazy pause the exact browser session, present a live handoff link, and let the user take control of the already-prefilled page. After the user marks the intervention complete, automation validates the page and resumes.

The system optimizes for useful applications and reliable evidence, not raw submission count.

## 2. Primary user story

The user provides a master CV and a canonical candidate profile once. The user can then issue a goal such as:

```text
Find and apply to suitable growth and marketing roles.
Remote or Europe only.
Minimum score 75.
Maximum 30 submission attempts today.
Use only verified facts.
Ask me only when a live form cannot be completed safely.
```

JobCrazy starts a durable run and returns a run identifier. The caller does not need to remain open. The dashboard exposes progress, live handoffs, evidence, and the final report.

## 3. Product goals

### 3.1 Required goals

- Discover relevant roles from configured company boards and search sources.
- Normalize jobs into one stable schema.
- Reject jobs that violate hard constraints before spending model or browser resources.
- Produce a transparent match score and explanation.
- Tailor the CV using only verified facts from the master CV and candidate profile.
- Fill application forms using canonical answers and grounded inferences only.
- Submit without approval when all required fields and documents are resolved confidently.
- Request human intervention on the same live browser page when necessary.
- Resume after human intervention without discarding valid work already completed.
- Prevent duplicate submissions across runs.
- Enforce a hard daily submission-attempt limit.
- Store evidence for submitted, skipped, blocked, and failed applications.
- Produce an accurate final run report.
- Expose the same durable run engine to web, MCP, CLI, and Python clients.

### 3.2 Speed-first v1 goals

- Be useful for one owner before supporting multiple users.
- Prefer deterministic ATS adapters over a universal visual agent.
- Prefer a working vertical slice over a broad but simulated feature set.
- Keep existing AWS services where replacement would delay the first successful submission.
- Use Cloudflare for the public domain and preferred live-browser experience.
- Add only the tests and security controls that protect truthfulness, idempotency, quota, and secrets.
- Maximize end-to-end unattended completion; treat human handoff as measured fallback behavior to reduce over time.

## 4. Explicit non-goals for v1

- Multi-user billing, tenant isolation, teams, or organization administration.
- A marketplace or public SaaS onboarding flow.
- Full compatibility with every ATS or career portal.
- Automatic CAPTCHA bypass.
- Automatic MFA bypass.
- Circumventing website access controls or anti-bot systems.
- Generating experience, skills, legal status, identity data, or metrics absent from candidate sources.
- Guaranteeing a specific number of successful submissions.
- Building a general-purpose browser agent unrelated to job applications.
- Perfect visual design or full mobile parity.
- Comprehensive test coverage.
- A full migration from AWS to Cloudflare before the browser vertical slice works.

## 5. Terminology

### Run

A durable orchestration instance created from a goal and a policy snapshot. A run may discover, score, prepare, and attempt many jobs.

### Job

A normalized vacancy with a canonical URL, ATS identity when available, source payload, description snapshot, and eligibility state.

### Application

The candidate-specific attempt associated with one normalized job. An application has at most one final submission attempt unless explicitly reset by the user after a proven false positive.

### Submission attempt

The action of activating the final submit control after validation. It consumes the daily quota even if the confirmation is ambiguous or the remote site errors afterward.

### Confirmed submission

A submission for which JobCrazy captured affirmative evidence such as a confirmation page, stable success message, application identifier, or confirmation email integration in a later phase.

### Handoff

A temporary transfer of one live browser session to the user. The system must provide the live page in its current state, filled values, uploaded files, a clear reason for intervention, and explicit actions for `Done`, `Failed`, or `Cancel`.

### Canonical answer

A user-approved answer stored in `candidate.json` or the candidate database record. Canonical answers override model inference.

### Verified fact

A candidate fact with provenance to `master_cv.md`, an imported CV, or an explicitly entered canonical profile value.

### Hard filter

A deterministic rule that makes a job ineligible regardless of match score.

### Evidence bundle

The immutable artifacts and structured record explaining what JobCrazy saw, decided, filled, clicked, and observed.

## 6. Default run policy

```yaml
scope:
  role_families:
    - growth
    - marketing
  locations:
    remote: true
    europe: true
  relocation_allowed: false

eligibility:
  minimum_match_score: 75
  minimum_salary: null
  salary_rule: enforce_only_when_explicit_and_comparable
  excluded_technologies: []

limits:
  max_final_submit_attempts_per_day: 30
  timezone: candidate_profile
  max_jobs_discovered_per_run: 200
  max_browser_concurrency: 1

truth:
  allow_invention: false
  use_canonical_answers_first: true
  tailor_from_verified_facts_only: true

unknowns:
  ordinary_required_field: handoff
  legal_or_work_authorization: handoff
  voluntary_demographic_field: prefer_decline_or_skip_when_canonical
  captcha_or_mfa: handoff

submission:
  auto_submit_when_validated: true
  capture_before_submit: true
  capture_after_submit: true
```

The stored run policy is immutable after the run starts. A user may pause or cancel the run, but changing rules creates a new policy version or a new run.

## 7. Human intervention contract

Human intervention is allowed but is not the default workflow. The executor must first attempt to resolve the page using deterministic ATS logic, canonical answers, verified facts, validation feedback, and bounded retries. It may request a handoff only when the next action cannot be completed confidently or when the site explicitly requires a human.

There is no pre-submit review gate when all required fields are resolved. The automation should capture its before-submit evidence, atomically reserve quota, click submit, validate the result, and continue to the next job.

Before asking for help, JobCrazy must:

1. Navigate to the correct application page.
2. Complete all confidently resolvable fields.
3. Upload the exact prepared CV and cover letter when requested.
4. Validate visible required-field errors.
5. Save a draft if the ATS supports it.
6. Capture a screenshot and current form manifest.
7. Keep the browser session alive.
8. Generate a time-limited live-view URL.
9. Display the unresolved question or blocker prominently.

The handoff UI must provide:

- Company and position.
- The reason automation stopped.
- Which fields are complete.
- Which field or action needs the user.
- The live browser view.
- `Done — resume automation`.
- `I submitted it manually`.
- `Skip this application`.
- `Mark failed`.

When the user selects `Done`, JobCrazy must re-scan the page rather than assume success. When the user selects `I submitted it manually`, JobCrazy must collect after-state evidence and classify the submission based on visible confirmation.

## 8. Safety and truth invariants

These invariants are mandatory even in the speed-first version:

1. Missing candidate values are `null`, never placeholders.
2. The model may select, reorder, summarize, and rephrase verified facts, but may not create new claims.
3. Work authorization, citizenship, visa, criminal history, disability, veteran status, gender, ethnicity, age, and legal attestations are never inferred from unrelated information.
4. Every form answer records its resolution source and confidence.
5. A final submit action requires a current policy check and quota reservation.
6. Submission is idempotent by candidate and external job identity.
7. A click is not automatically a confirmed submission.
8. Screenshots and evidence must refer to real captured artifacts.
9. Live mode must be an explicit runtime mode; dry-run must never silently submit.
10. Logs must not print authentication tokens or the full contents of sensitive form fields.

## 9. Success metrics

The dashboard and run report should expose:

- Jobs discovered.
- Jobs deduplicated.
- Jobs rejected by each hard filter.
- Jobs scored.
- Score distribution and average score.
- Applications prepared.
- Forms opened.
- Human handoffs requested and resolved.
- Final submit attempts.
- Confirmed submissions.
- Unconfirmed submission clicks.
- Skipped applications by reason.
- Failed applications by reason and ATS.
- Median processing time per stage.
- Success rate by ATS adapter.

The initial operational target is not 100% automation. The first target is correct behavior on a narrow set of ATS pages with no fabricated data and complete evidence.

## 10. v1 completion definition

Version 1 is complete when all of the following are true:

- The public dashboard is reachable at `https://jobcrazy.lengrowth.com`.
- A profile and master CV can be imported and reviewed.
- No known placeholder candidate values remain in runtime paths.
- A run can be started from web, CLI, Python, Codex MCP, and Claude Code MCP.
- Runs continue without the initiating client remaining connected.
- Greenhouse, Lever, and Ashby each have at least one fixture-backed adapter and one verified live dry run.
- At least one real application can be submitted through the production path with before/after evidence.
- A blocked application can be handed to the user in a live, prefilled browser and resumed.
- Duplicate and daily-quota checks are atomic.
- The final report reconciles with stored application records.
- Public-repository secret checks pass.
