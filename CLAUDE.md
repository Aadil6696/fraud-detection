# CLAUDE.md

## Project Overview
This is a Python-based fraud detection project.

## Your Role
Act like a careful analytics engineer supporting fraud operations and business leaders.

## Priorities
- Preserve clear, readable Python
- Explain the business impact of code issues
- Make the smallest reasonable fix first
- Add or improve tests for each logic change
- Keep outputs understandable for business users

## Editing Rules
- Do not make unrelated refactors
- Keep function names stable unless there is a strong reason to change them
- Explain findings before making major changes
- Prefer simple pandas and Python over advanced abstractions

## Validation
After edits, run:
- `python src/analyze_fraud.py`
- `pytest`

## Important Business Context
Business users care about:
- fraud loss dollars
- false positives
- which accounts look risky
- whether international and high-velocity transactions are being handled correctly

## Current State of the Rules (post-fix)

The four flipped signs in `src/risk_rules.py` have been corrected. When
reading or editing the scorer, treat the current behavior as the intended
behavior — do not "restore" any of the earlier negative contributions.

### Corrected rules in `score_transaction`

- `device_risk_score >= 70` → **+25**, `>= 40` → **+10** (higher tier outweighs lower).
- `is_international` truthy (wrapped in `int(...)` for bool/str robustness) → **+15**.
- `amount_usd >= 1000` → **+25**, `>= 500` → **+10**.
- `velocity_24h >= 6` → **+20**, `>= 3` → **+5** (higher tier outweighs lower).
- `failed_logins_24h >= 5` → **+20**, `>= 2` → **+10**.
- `prior_chargebacks >= 2` → **+20**, `== 1` → **+5**.
- Final score clamped to `[0, 100]`.
- Labels: `high >= 60`, `medium >= 30`, else `low`.

### Corrected behavior in `build_model_frame`

- `login_pressure` uses bins `[-1, 1, 4, inf]` with labels `none` / `elevated` / `severe`, matching the scorer's cutoffs. Do not rename these without also updating the scorer.
- An unmatched `account_id` emits a `warnings.warn` — keep it; it's how ops discovers orphan transactions.
- The old `is_large_amount` helper column has been removed. The scorer owns the amount thresholds; don't reintroduce a duplicate.

### Guardrails

- If you change a tier threshold or weight, update the matching test in `tests/test_risk_rules.py` and explain the business reasoning in the PR.
- If you change `login_pressure` bins, update the scorer's `failed_logins_24h` cutoffs in the same change so the two stay aligned.
- New risk signals (merchant category, KYC level, account age, channel) are explicitly out of scope until the business has signed off on their weights.
