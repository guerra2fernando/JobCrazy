# Truth, Policy, and Scoring

## 1. Purpose

This document defines how JobCrazy distinguishes verified candidate truth from inference, how it evaluates jobs, how it resolves form answers, and how it prevents fabricated applications.

The system must prefer an incomplete but honest application outcome over a completed application containing invented information.

## 2. Source files

The candidate workspace has four conceptual inputs:

### `master_cv.md`

The authoritative human-readable career history. It may be generated from an uploaded PDF or DOCX, but the normalized Markdown and original file are both retained. Tailored CV content can only be derived from facts supported here or in explicit candidate facts.

### `candidate.json`

The authoritative structured candidate profile and canonical answer bank. Values manually confirmed by the user have the highest priority.

### `PROFILE.md`

Human-readable preferences and exclusions, including excluded technologies, industries, role types, locations, relocation, travel, and other boundaries.

### `GOAL.md`

A reusable run template describing the roles to seek and default operating rules. A run stores a snapshot, so editing this file does not mutate a running job.

These files must not be committed with real personal data to the public repository. The repository may contain only `.example` versions with fictional content.

## 3. Candidate fact ledger

Do not pass an unstructured CV directly to every prompt and hope the model remains grounded. First construct a fact ledger.

Suggested fact record:

```json
{
  "fact_id": "fact_01J...",
  "candidate_id": "candidate_primary",
  "path": "experience[0].achievements[2]",
  "kind": "achievement",
  "value": "Increased qualified pipeline by 28%",
  "normalized_value": {
    "action": "increased",
    "metric": "qualified pipeline",
    "amount": 28,
    "unit": "percent"
  },
  "source": {
    "artifact_id": "artifact_master_cv_v1",
    "source_type": "master_cv",
    "excerpt": "Increased qualified pipeline by 28%...",
    "locator": "experience.acme.bullet_3"
  },
  "verification": "user_confirmed",
  "created_at": "..."
}
```

Allowed verification states:

```text
USER_CONFIRMED
SOURCE_EXPLICIT
DERIVED_SAFE
UNVERIFIED
REJECTED
```

Only the first three may be used in an application. `DERIVED_SAFE` is limited to mechanical transformations such as computing duration between explicit dates. It does not include estimating results, responsibilities, proficiency, or legal status.

## 4. Import rules

During initial import:

1. Store the original CV privately.
2. Extract text and structural sections.
3. Ask a model for structured facts with source excerpts.
4. Reject any proposed fact without an exact or clearly matching source span.
5. Normalize dates, skills, employers, titles, and metrics.
6. Mark unresolved contradictions.
7. Produce `candidate.json` with `null` for unknown values.
8. Show a one-time profile review before enabling live mode.

The one-time review is onboarding, not a per-application approval gate.

## 5. Canonical answer schema

Canonical answers should be semantic, not tied only to one portal's label wording.

```json
{
  "identity": {
    "first_name": null,
    "last_name": null,
    "preferred_name": null,
    "email": null,
    "phone": null,
    "location": null,
    "linkedin_url": null,
    "portfolio_url": null
  },
  "work_authorization": {
    "by_country": {
      "DE": {"authorized": null, "requires_sponsorship": null},
      "GB": {"authorized": null, "requires_sponsorship": null}
    }
  },
  "preferences": {
    "minimum_salary": null,
    "salary_currency": "EUR",
    "salary_period": "year",
    "remote_only": false,
    "remote_or_europe": true,
    "relocation_allowed": false,
    "travel_percent_max": null
  },
  "voluntary_disclosures": {
    "gender": "DECLINE_TO_ANSWER",
    "ethnicity": "DECLINE_TO_ANSWER",
    "disability": "DECLINE_TO_ANSWER",
    "veteran_status": "DECLINE_TO_ANSWER"
  },
  "custom_answers": []
}
```

No country authorization may default to `true`. No name, email, phone, location, URL, salary, or experience duration may have a plausible placeholder.

## 6. Answer resolution

Every field resolution returns structured data:

```json
{
  "field_id": "work_authorized_germany",
  "semantic_type": "WORK_AUTHORIZATION",
  "answer": null,
  "display_answer": null,
  "confidence": 0.0,
  "source_type": "UNKNOWN",
  "source_ids": [],
  "decision": "HANDOFF_REQUIRED",
  "reason": "No canonical authorization answer exists for Germany"
}
```

Resolution priority:

1. Exact canonical answer for the semantic question and jurisdiction.
2. Exact custom Q&A match approved by the user.
3. Deterministic mapping from a verified profile value.
4. Grounded model answer supported by specific fact IDs.
5. Handoff or skip according to policy.

The system may not answer using world knowledge about the candidate.

## 7. Field classes

### Safe deterministic fields

Examples: name, email, phone, LinkedIn, portfolio, location, date values, employer names, titles, and document uploads. These are filled only if present.

### Grounded narrative fields

Examples: why this company, relevant experience, campaign example, leadership example, or cover-letter text. These may be generated using verified facts and job/company context. The answer record must list fact IDs used.

### Sensitive or legal fields

Examples: work authorization, sponsorship, citizenship, right to work, legal attestations, non-compete, criminal history, age confirmation, conflicts of interest, export control, and government clearance.

Rules:

- Use only an exact canonical answer appropriate to the jurisdiction and question.
- Do not infer from location, nationality, employer history, or language.
- If unknown and required, request human handoff.
- If the run policy explicitly says `skip_on_unknown_legal`, skip rather than hand off.
- Do not check certification boxes unless every statement is understood and supported.

### Voluntary demographic fields

Use a saved canonical preference such as `DECLINE_TO_ANSWER` when the form offers it. If optional and no preference exists, leave blank. Never infer.

## 8. Hard eligibility filters

Hard filters run before scoring.

### 8.1 Duplicate filter

Reject if a terminal or active application exists for the same candidate and ATS external job ID. Use normalized URL/company/title only as fallback identity.

### 8.2 Location filter

Eligible if any of these are true:

- The job is explicitly remote and does not restrict remote work to a disallowed geography.
- The job location is in the configured European country set.
- The job is hybrid only when its physical location and attendance requirements satisfy profile policy.

Reject when:

- Relocation is explicitly required.
- Remote work is restricted to an ineligible country/region.
- Location is unknown and the policy requires verified location.

Do not treat the word `remote` as sufficient when the description says `US only`, `must reside in`, or equivalent restrictions.

### 8.3 Salary filter

If no salary is listed, salary does not reject the job unless policy says salary disclosure is mandatory.

If salary is listed, compare only when all required attributes are known:

- Minimum or maximum amount.
- Currency.
- Period: hour, month, or year.
- Gross/net basis when policy requires it.
- Full-time equivalence when period conversion is needed.

Default comparison:

- Normalize explicit annual ranges to the candidate currency using a stored exchange-rate snapshot.
- Reject when the listed maximum is below the configured minimum.
- Accept the salary filter when the listed minimum meets or exceeds the configured minimum.
- Mark `SALARY_AMBIGUOUS` when the range overlaps the threshold or cannot be compared.
- Ambiguous salary does not trigger an automatic rejection by default; it lowers confidence and can trigger handoff only if the form later asks for expectations.

### 8.4 Excluded technology and requirement filter

The exclusion list supports modes:

```yaml
excluded_requirements:
  - value: "gambling"
    match: industry
    mode: hard
  - value: "onsite five days"
    match: work_arrangement
    mode: hard
  - value: "Salesforce administration"
    match: core_responsibility
    mode: hard
```

Do not reject merely because an excluded term appears in a benefits section or unrelated company description. A deterministic keyword candidate should be confirmed against structured context.

### 8.5 Work authorization and relocation filter

Reject when the job explicitly requires authorization the canonical profile says the candidate lacks. If the job requires relocation and relocation is disabled, reject. Unknown job-side authorization requirements may continue to scoring but cannot be answered later without a canonical candidate value or handoff.

## 9. Match scoring

Scoring happens only after hard-filter eligibility.

Recommended growth/marketing weights:

| Dimension | Weight | Description |
|---|---:|---|
| Role and responsibility match | 25 | Overlap with target role family and proven responsibilities. |
| Skills and channel match | 20 | Verified tools, channels, analytics, lifecycle, content, paid, SEO, partnerships, or product growth. |
| Experience and scope | 20 | Relevant years, ownership level, budgets, markets, teams, and complexity when explicit. |
| Outcome evidence | 15 | Verified metrics and business outcomes relevant to the role. |
| Seniority match | 10 | Alignment between title/scope and candidate history. |
| Location/work arrangement | 5 | Strength of remote/Europe fit after hard eligibility. |
| Compensation confidence | 5 | Salary alignment when disclosed. |

Each dimension is 0–100. Overall score is the weighted sum rounded to an integer.

Score interpretation:

```text
85–100  strong match
75–84   eligible match
60–74   below automatic threshold
0–59    weak match
```

The default auto-application threshold is 75. The system should not maintain a separate implicit threshold of 85.

## 10. Scoring output

```json
{
  "overall_score": 83,
  "eligible": true,
  "hard_filter_results": [],
  "dimensions": {
    "role_responsibility": 90,
    "skills_channels": 82,
    "experience_scope": 80,
    "outcome_evidence": 88,
    "seniority": 75,
    "location": 100,
    "compensation": 50
  },
  "matched_fact_ids": ["fact_..."],
  "missing_requirements": ["B2B SaaS pricing experience not evidenced"],
  "red_flags": [],
  "recommendation": "APPLY",
  "model": "...",
  "prompt_version": "score-v2",
  "policy_version": "policy_..."
}
```

## 11. CV and cover-letter generation

Generation input contains:

- Job snapshot.
- Selected verified fact records.
- Candidate contact fields.
- Document template.
- Style instructions.

Generation rules:

- Preserve employer, title, date, degree, certification, tool, budget, metric, and location accuracy.
- Do not upgrade proficiency words such as `used` to `expert`.
- Do not convert team outcomes into individual ownership without source support.
- Do not invent motivations about the company as candidate history; company-specific enthusiasm may be phrased as present interest.
- Reordering and concise rewriting are allowed.
- Omitting irrelevant facts is allowed.

The audit must cover both the CV and cover letter. Each detected claim maps to fact IDs or fails verification.

## 12. Confidence and automation thresholds

Recommended defaults:

| Answer type | Automatic threshold |
|---|---:|
| Canonical exact answer | 1.00 |
| Deterministic verified mapping | 1.00 |
| Grounded narrative answer | 0.90 |
| ATS field classification | 0.90 or adapter-known |
| Legal/sensitive answer | canonical exact only |

One unresolved mandatory field blocks automatic submission and triggers the configured fallback. Optional unresolved fields are left blank.

## 13. Quota semantics

The daily limit is 30 final submission attempts in the candidate timezone.

- Opening a form does not consume quota.
- Filling a form does not consume quota.
- A handoff does not consume quota until the human or automation activates final submit.
- Clicking final submit consumes quota even if confirmation later fails.
- Retries must not consume another quota unit for the same idempotency key unless the system proves the first click never reached the site.
- Manual submission during a handoff consumes quota when the user marks it submitted or JobCrazy observes the submit transition.

The quota reservation is atomic and includes candidate ID, local date, application ID, and idempotency key.

