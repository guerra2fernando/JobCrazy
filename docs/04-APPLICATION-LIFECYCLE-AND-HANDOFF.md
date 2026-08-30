# Application Lifecycle and Human Handoff

## 1. Purpose

This state machine prevents duplicate clicks, false success claims, abandoned live sessions, and applications that cannot be resumed after a human intervention.

Application state is durable. Browser processes and queue messages are disposable executors of that state.

## 2. Application statuses

### Pre-execution

```text
DISCOVERED
INELIGIBLE
SCORED_BELOW_THRESHOLD
QUEUED_FOR_PREPARATION
PREPARING_DOCUMENTS
DOCUMENTS_READY
QUEUED_FOR_BROWSER
```

### Browser execution

```text
BROWSER_STARTING
FORM_LOADING
FORM_INSPECTING
FORM_FILLING
FORM_VALIDATING
READY_TO_SUBMIT
WAITING_FOR_HUMAN
RESUMING_AFTER_HUMAN
SUBMITTING
SUBMIT_CLICKED_UNCONFIRMED
SUBMITTED_CONFIRMED
```

### Terminal alternatives

```text
SKIPPED_DUPLICATE
SKIPPED_POLICY
SKIPPED_QUOTA
SKIPPED_USER
SKIPPED_CLOSED
FAILED_DOCUMENT
FAILED_NAVIGATION
FAILED_FORM_CHANGED
FAILED_BLOCKED
FAILED_TECHNICAL
CANCELLED
```

`WAITING_FOR_HUMAN` is non-terminal. All other `SKIPPED_*`, `FAILED_*`, `SUBMITTED_CONFIRMED`, and `CANCELLED` states are terminal. `SUBMIT_CLICKED_UNCONFIRMED` is terminal for automatic retry purposes but may later be reconciled manually.

## 3. State transition rules

- Every transition is appended to an immutable event log and updates the current-state projection in one durable operation when possible.
- Transitions include `from`, `to`, timestamp, actor, reason code, worker ID, attempt number, and evidence IDs.
- A worker must acquire a lease before moving an application into an active execution state.
- A stale lease may be reclaimed only after its heartbeat deadline.
- A final submit action requires state `READY_TO_SUBMIT`, a valid lease, a policy re-check, no existing submission event, and a quota reservation.
- No transition directly from `FORM_FILLING` to `SUBMITTED_CONFIRMED` is allowed.
- A handoff completion returns to `RESUMING_AFTER_HUMAN`, never directly to success.

## 4. Browser execution algorithm

### 4.1 Preflight

1. Acquire application lease using compare-and-set.
2. Load immutable job, candidate, policy, score, and document versions.
3. Confirm run is active.
4. Confirm application is not terminal.
5. Recheck duplicate fingerprint.
6. Check whether daily quota remains, without reserving it yet.
7. Select browser provider and ATS adapter.
8. Create or reconnect to a session.
9. Record provider, session ID, adapter version, and attempt number.

### 4.2 Navigation

1. Navigate to the canonical application URL.
2. Detect closed/removed jobs.
3. Follow ATS-specific `Apply` navigation within a bounded number of steps.
4. Reject unexpected cross-domain navigation unless the domain is allowed by the adapter.
5. Wait for a stable form or known ATS state.
6. Capture `form_opened` evidence.

### 4.3 Inspection

Create a `FormManifest` containing:

- Current URL and page title.
- ATS family and detected version/variant.
- Form sections and steps.
- Fields with stable fingerprints.
- Labels, help text, input types, options, required status, and visibility.
- Existing/prepopulated values represented by hashes or redacted summaries.
- File-upload requirements.
- Consent/attestation controls.
- Submit controls.
- Detected CAPTCHA, login, MFA, or bot block.

Field fingerprint inputs should include section, normalized label, name, type, and nearby text. Do not rely only on volatile DOM IDs.

### 4.4 Resolution and fill

For each visible field:

1. Classify semantic type.
2. Resolve through the canonical answer service.
3. Store resolution metadata.
4. Fill only when resolution is automatic.
5. Trigger relevant blur/change events through normal Playwright operations.
6. Re-read the field to verify the result.
7. For select/autocomplete controls, verify the selected accessible name.
8. For uploads, verify the filename or upload completion state.

Never overwrite a human-entered value on resume unless the user explicitly requests reset.

### 4.5 Validation

Validation is mandatory before automatic submission:

- All visible mandatory fields have values.
- No visible validation errors remain.
- Required files show successful attachment.
- Required checkboxes are grounded and checked.
- No unresolved sensitive question exists.
- The job remains eligible under the policy snapshot.
- The score remains at or above threshold.
- The application is not a duplicate.
- The run is active.
- Quota remains available.

The adapter may click a `Next`, `Continue`, or equivalent step during filling. It may not activate the final submit control until it has positively identified that control and completed the final validation.

### 4.6 Automatic submit

When validation succeeds, no human approval is requested.

1. Capture a full-page or relevant-section `before_submit` screenshot.
2. Store a final form manifest and answer manifest.
3. Atomically reserve one daily submission slot using the application idempotency key.
4. Transition to `SUBMITTING`.
5. Activate the identified final submit control exactly once.
6. Record navigation, response, DOM, and network observations available to the adapter.
7. Capture `after_submit` evidence after the page settles or a bounded timeout expires.
8. Run confirmation classification.

### 4.7 Confirmation classification

Strong confirmation signals:

- Known ATS confirmation route.
- Explicit success heading/message.
- Application/reference identifier.
- Form replaced by confirmation content.
- Adapter-specific successful response observable without storing sensitive payloads.

Failure signals:

- Visible validation error.
- Known rejection/error response.
- Form remains active with unchanged values and an error banner.
- Session closes before any success evidence.

Ambiguous outcome:

- Submit click occurred but neither success nor clear failure can be proven.
- Store `SUBMIT_CLICKED_UNCONFIRMED`.
- Do not automatically click again.
- Offer user reconciliation from the dashboard.

## 5. When handoff is allowed

Automation is the first choice. Handoff is allowed only for a reason code such as:

```text
CAPTCHA
MFA
LOGIN_REQUIRED
UNKNOWN_REQUIRED_FIELD
UNKNOWN_LEGAL_QUESTION
AMBIGUOUS_ATTESTATION
UNSUPPORTED_WIDGET
FILE_UPLOAD_BLOCKED
ATS_LAYOUT_UNKNOWN
BOT_CHALLENGE
USER_REQUESTED_REVIEW
```

Before handoff, the executor performs bounded recovery:

- Reinspect once after waiting for async rendering.
- Try the ATS adapter's alternate selectors.
- Resolve newly exposed fields.
- Retry a failed non-submit interaction at most the configured safe count.

It must not loop indefinitely or repeatedly ask a model to guess.

## 6. Handoff creation

The executor must:

1. Stop taking browser actions except keep-alives and observation.
2. Save the current form manifest and filled-field verification.
3. Capture a `handoff_requested` screenshot.
4. Create a handoff record with a unique ID and expiry.
5. Generate a time-limited Cloudflare Live View URL.
6. Send structured instructions to the browser provider when supported.
7. Transition the application to `WAITING_FOR_HUMAN`.
8. Notify the dashboard.
9. Release or retain the queue worker according to implementation phase while keeping a durable resume path.

Example instruction:

```text
JobCrazy completed 14 of 15 required fields and uploaded the tailored CV.
Please answer “Are you legally authorized to work in Germany?” using your own legal knowledge.
Do not change other fields unless they are incorrect.
Select Done in JobCrazy when finished. Do not click final Submit unless you intend to mark the application as manually submitted.
```

## 7. Handoff session management

Cloudflare Live View links are time-limited. The UI should request a fresh link through the API if the prior link expires while the browser session remains alive.

The browser session needs:

- Periodic safe keep-alive commands.
- A maximum overall handoff duration configured for cost and resource control.
- An expiry path that captures final state before closing.
- A single active human operator.
- A visible countdown in the UI.

Default v1 values:

```text
Live-view URL validity: 5 minutes, refreshable
Handoff waiting window: 30 minutes
Keep-alive cadence: provider-specific, below inactivity timeout
Maximum handoff extensions: 2
```

These are configuration values, not promises about provider limits.

## 8. Handoff completion actions

### Done — resume automation

- Mark handoff completed.
- Requeue/wake application execution.
- Reconnect to the same session.
- Reinspect the page.
- Preserve human values.
- Validate all required fields.
- Continue automatically through submission when valid.

### I submitted it manually

- Mark the quota slot consumed.
- Reconnect and inspect the current page.
- Capture after-state evidence.
- Classify `SUBMITTED_CONFIRMED` only if confirmation is visible.
- Otherwise classify `SUBMIT_CLICKED_UNCONFIRMED` with actor `human`.

### Skip this application

- Capture current state.
- Close the browser session.
- Mark `SKIPPED_USER`.
- Continue the run.

### Mark failed

- Capture current state and user note.
- Close the session.
- Mark `FAILED_BLOCKED` or a selected reason.
- Continue the run.

## 9. Resume correctness

Resume must tolerate:

- Navigation to a different step during human control.
- Human changes to previously filled values.
- Session expiry.
- The human already submitting.
- A site redirecting to login or error.
- Fields added dynamically.

On resume, the system must not blindly replay prior actions. It derives the next action from current page state plus stored history.

If the session expired, attempt to reopen the application only when the ATS supports a saved draft or authenticated state and no submission may have occurred. Otherwise mark failed and preserve evidence.

## 10. Retry policy

Retryable examples:

- Navigation timeout before form interaction.
- Transient network failure.
- Browser provider capacity error.
- Temporary object-store or queue error.

Non-retryable examples:

- Confirmed submission.
- Submit-clicked unconfirmed.
- Duplicate application.
- Policy rejection.
- Job closed.
- User skip.

Retries use exponential backoff with jitter and a low maximum, initially three. Submit actions are never retried automatically under a new browser session unless the system has hard proof the click did not occur.

## 11. Cancellation

Cancellation stops discovery and prevents new preparation or submission work. In-flight behavior:

- Before `SUBMITTING`: capture and stop safely.
- During `SUBMITTING`: observe the result before closing; never interrupt in a way that makes outcome unknowable when avoidable.
- During handoff: invalidate the handoff, capture state, and close the session.

## 12. Browser concurrency

Use one concurrent browser session for v1. This simplifies:

- Quota enforcement.
- Human attention.
- Browser-provider usage.
- Debugging.
- ATS rate behavior.

Raise concurrency only after per-ATS success and blocker metrics are available.

