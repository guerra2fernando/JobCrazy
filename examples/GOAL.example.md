# Example JobCrazy Goal

This file is fictional. Copy it to a private, ignored `GOAL.md` and replace it with the real goal.

## Objective

Autonomously find and apply to suitable growth and marketing jobs using my active candidate profile.

## Target roles

- Growth Manager
- Growth Marketing Manager
- Demand Generation Manager
- Lifecycle Marketing Manager
- Product Marketing Manager

## Operating rules

- Prefer total automation from discovery through confirmed submission.
- Remote or Europe only.
- Do not apply to jobs requiring relocation.
- Minimum match score: 75.
- Maximum final submission attempts per candidate-local calendar day: 30.
- Never apply twice to the same external job.
- Never invent candidate information.
- Use canonical answers before grounded inference.
- Tailor documents only from verified facts.
- Submit automatically when every mandatory field is resolved and validation passes.
- Request a live human handoff only when automation is genuinely blocked.
- Preserve the filled page and uploaded documents during handoff.
- Capture evidence for every application outcome.

## Run defaults

```yaml
mode: live
minimum_match_score: 75
max_final_submit_attempts_per_day: 30
max_browser_concurrency: 1
unknown_required_field: handoff
unknown_legal_question: handoff
```

