# Data and Evidence Model

## 1. Goals

The data model must answer five questions reliably:

1. Why did JobCrazy decide to apply or not apply?
2. Which exact candidate facts and policy version did it use?
3. What did it submit?
4. What happened in the browser?
5. Has this job already consumed quota or been submitted?

MongoDB remains the v1 database. Schemas below are logical contracts; implementation may use embedded subdocuments where size and access patterns make sense.

## 2. Identifier strategy

Use sortable application-generated IDs such as UUIDv7 or ULID at API boundaries. Existing Mongo ObjectIds may remain internally during migration, but new public APIs should not require callers to understand ObjectIds.

Primary identities:

```text
candidate_id
profile_version_id
policy_version_id
goal_version_id
run_id
job_id
external_job_id
run_job_id
score_id
application_id
browser_session_id
handoff_id
artifact_id
quota_reservation_id
event_id
```

## 3. Application fingerprint

Preferred fingerprint input:

```text
candidate_id | ats_family | ats_tenant/company token | external_job_id
```

Fallback when no external ID exists:

```text
candidate_id | normalized canonical URL | normalized company | normalized title | location scope
```

Store fingerprint version and raw components. The unique database index is `(candidate_id, application_fingerprint)`.

Redirects, tracking parameters, source tags, and locale query parameters must not create new fingerprints.

## 4. Core collections

### 4.1 `candidates`

Single owner record containing identity reference, active profile version, timezone, and lifecycle status. Sensitive profile content should live in versioned records, not be duplicated across every document.

### 4.2 `profile_versions`

```json
{
  "profile_version_id": "profile_...",
  "candidate_id": "candidate_primary",
  "status": "ACTIVE",
  "source_artifact_ids": ["artifact_..."],
  "canonical_profile": {},
  "content_hash": "sha256:...",
  "created_at": "...",
  "activated_at": "..."
}
```

Profile versions are immutable after activation.

### 4.3 `candidate_facts`

Stores the fact ledger described in the truth policy. Index `(profile_version_id, kind)` and unique `fact_id`.

### 4.4 `policy_versions`

Stores normalized policy YAML/JSON, hash, creator, and timestamps. Immutable after use by a run.

### 4.5 `goal_versions`

Stores role scope, discovery sources, keywords, negative keywords, and reference to default policy.

### 4.6 `runs`

```json
{
  "run_id": "run_...",
  "candidate_id": "candidate_primary",
  "profile_version_id": "profile_...",
  "policy_version_id": "policy_...",
  "goal_version_id": "goal_...",
  "mode": "live",
  "status": "PROCESSING",
  "idempotency_key": "...",
  "progress": {
    "discovered": 0,
    "eligible": 0,
    "prepared": 0,
    "submit_attempted": 0,
    "submitted_confirmed": 0,
    "handoffs_pending": 0,
    "skipped": 0,
    "failed": 0
  },
  "created_at": "...",
  "started_at": "...",
  "completed_at": null
}
```

Progress is a cache and must be reconcilable from source records.

### 4.7 `jobs`

Store canonical job data plus source identity:

- ATS family and tenant.
- External job ID.
- Canonical job and application URLs.
- Company, title, location, work arrangement, and salary.
- Full description and requirements.
- Raw source artifact or payload hash.
- First and last seen timestamps.
- Closed timestamp when observed.

Do not use one global mutable job status to represent each run's decision.

### 4.8 `run_jobs`

Relation between run and job:

- Eligibility result.
- Hard-filter reasons.
- Score ID.
- Application ID.
- Current processing stage.
- Terminal decision.

Unique index `(run_id, job_id)`.

### 4.9 `scores`

Stores versioned breakdown, explanations, matched fact IDs, model metadata, job snapshot hash, profile hash, and policy hash.

### 4.10 `applications`

```json
{
  "application_id": "app_...",
  "candidate_id": "candidate_primary",
  "job_id": "job_...",
  "run_id": "run_...",
  "application_fingerprint": "v1:sha256:...",
  "status": "FORM_FILLING",
  "score_id": "score_...",
  "document_artifact_ids": ["artifact_cv_..."],
  "attempt_number": 1,
  "submission_idempotency_key": "...",
  "submission_actor": null,
  "submitted_at": null,
  "final_reason_code": null,
  "created_at": "...",
  "updated_at": "..."
}
```

### 4.11 `application_events`

Append-only state and action events. Index `(application_id, sequence)` uniquely and `(run_id, created_at)`.

### 4.12 `form_manifests`

Stores redacted form structure, field fingerprints, validation state, and page metadata at meaningful checkpoints.

### 4.13 `answer_manifests`

For each answer:

- Field fingerprint and semantic type.
- Redacted display value or safe summary.
- Value hash for later comparison.
- Resolution source.
- Fact IDs or canonical answer path.
- Confidence.
- Resolver version.
- Actor: automation or human.

Sensitive raw values should not be copied into general logs. The canonical profile remains the source of truth.

### 4.14 `browser_sessions`

- Provider.
- Provider session ID.
- ATS adapter/version.
- Current URL/domain.
- State.
- Lease owner and heartbeat.
- Started/ended timestamps.
- Recording reference when available.
- Related artifact IDs.

### 4.15 `handoffs`

```json
{
  "handoff_id": "handoff_...",
  "application_id": "app_...",
  "browser_session_id": "browser_...",
  "status": "PENDING",
  "reason_code": "CAPTCHA",
  "instructions": "...",
  "unresolved_field_fingerprints": ["field_..."],
  "requested_at": "...",
  "expires_at": "...",
  "completed_at": null,
  "completion_action": null
}
```

Do not persist reusable live-view URLs. Generate them on demand and record only issuance metadata.

### 4.16 `quota_reservations`

```json
{
  "candidate_id": "candidate_primary",
  "local_date": "2026-08-30",
  "application_id": "app_...",
  "idempotency_key": "...",
  "status": "CONSUMED",
  "reserved_at": "...",
  "consumed_at": "..."
}
```

Create a unique index on `(candidate_id, local_date, application_id)` and atomically maintain or count daily reservations. A transaction or compare-and-set counter can enforce the limit.

### 4.17 `evidence_artifacts`

Metadata:

- Artifact ID.
- Application/run ID.
- Kind.
- Storage provider/bucket/key.
- SHA-256.
- Media type.
- Byte size.
- Capture timestamp.
- Browser URL/domain where relevant.
- Redaction status.
- Upload status.

## 5. Evidence bundle

Every application receives a manifest even if it is skipped before the browser stage.

Required fields:

```yaml
identity:
  application_id:
  run_id:
  job_id:
  company:
  position:
  canonical_url:
  ats_family:
  external_job_id:

job:
  description_artifact_id:
  normalized_snapshot_hash:

decision:
  eligible:
  hard_filter_results:
  match_score:
  score_breakdown:
  policy_version_id:
  profile_version_id:

documents:
  cv_artifact_id:
  cover_letter_artifact_id:
  fact_audit_artifact_id:

form:
  manifest_artifact_ids: []
  answers_manifest_id:

browser:
  provider:
  session_id:
  adapter_version:
  recording_reference:
  before_submit_screenshot_id:
  after_submit_screenshot_id:

outcome:
  final_status:
  reason_code:
  submission_actor:
  submit_attempted_at:
  confirmed_at:
  confirmation_text_summary:
  final_url:
```

## 6. Artifact layout

Private object keys:

```text
candidates/{candidate_id}/profiles/{profile_version_id}/...
runs/{run_id}/jobs/{job_id}/description.json
runs/{run_id}/applications/{application_id}/documents/cv-{hash}.pdf
runs/{run_id}/applications/{application_id}/documents/cover-letter-{hash}.pdf
runs/{run_id}/applications/{application_id}/screenshots/001-form-opened.png
runs/{run_id}/applications/{application_id}/screenshots/010-before-submit.png
runs/{run_id}/applications/{application_id}/screenshots/011-after-submit.png
runs/{run_id}/applications/{application_id}/manifests/answers.json
runs/{run_id}/applications/{application_id}/manifest.json
```

The bucket is private. The API issues short-lived signed URLs after authentication.

## 7. Screenshot policy

- Capture real browser bytes and verify non-zero size before finalizing metadata.
- Use PNG by default.
- Capture form-opened, blocker/handoff, before-submit, after-submit, and failure states.
- Avoid excessive screenshots of every keystroke.
- Screenshots can contain personal data; never expose their object keys as public URLs.
- Session recording supplements but does not replace before/after screenshots.

## 8. Final report contract

```json
{
  "run_id": "run_...",
  "status": "COMPLETED_WITH_ERRORS",
  "applications_attempted": 30,
  "successfully_submitted": 26,
  "submit_clicked_unconfirmed": 1,
  "skipped": 8,
  "failed": 3,
  "human_handoffs": {
    "requested": 4,
    "completed": 3,
    "expired": 1
  },
  "average_match_score": 83.2,
  "by_ats": {
    "greenhouse": {"attempted": 12, "confirmed": 11},
    "lever": {"attempted": 8, "confirmed": 7},
    "ashby": {"attempted": 10, "confirmed": 8}
  },
  "quota": {
    "date": "2026-08-30",
    "timezone": "Asia/Tbilisi",
    "consumed": 30,
    "limit": 30
  }
}
```

`applications_attempted` means final submission attempts and cannot exceed the daily limit for the run date. Forms opened but abandoned are represented separately as `forms_opened` if desired.

## 9. Retention for v1

Recommended simple defaults:

- Application records and structured evidence: retain indefinitely until manually deleted.
- Submitted CVs and cover letters: retain indefinitely for application history.
- Screenshots: 180 days, configurable.
- Session recordings: provider default plus explicit metadata; export only when needed.
- Live-view URLs: never persist beyond ephemeral response/cache needs.
- Raw model prompts/responses: retain redacted diagnostic versions for 30 days or disable if they contain excessive profile data.

