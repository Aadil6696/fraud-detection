# NimbusPay Fraud Detection Assignment

NimbusPay is a digital payments company. Fraud losses increased during the last quarter, and the fraud operations team believes some of the Python code used to score and summarize risk is flawed.

## Quick start

```bash
pip install -r requirements.txt
python src/analyze_fraud.py
pytest
```

## Bugs fixed in this branch

The scoring code had four flipped signs that made the riskiest transactions
look safe. Two structural issues in feature building were also letting bad
data through silently.

### `src/risk_rules.py` — flipped signs corrected

| Signal | Before (buggy) | After (fixed) | Business reason |
| --- | --- | --- | --- |
| `device_risk_score >= 70` | `score -= 25` | `score += 25` | Risky devices (rooted phones, emulators, known-bad fingerprints) should raise risk, not lower it. |
| `is_international == 1` | `score -= 15` | `score += 15` | Cross-border / foreign-IP purchases are a classic card-not-present fraud pattern. |
| `velocity_24h >= 6` | `score -= 20` | `score += 20` | Bursts of activity signal card testing or account takeover. |
| `prior_chargebacks >= 2` | `score -= 20` | `score += 20` | Repeat-chargeback accounts are the most fraud-likely population. |
| `prior_chargebacks == 1` | `score -= 5` | `score += 5` | Same reason, smaller penalty for a single prior event. |

The `is_international` comparison was also hardened (`int(tx["is_international"]) == 1`) so that bool or numeric-string values from future ETL changes still trigger the rule instead of silently doing nothing.

### `src/features.py` — consistency and robustness fixes

- **`login_pressure` buckets now match the scorer's thresholds.** Bins are `[-1, 1, 4, inf]` with labels `none` / `elevated` / `severe`, aligning with the scorer's `>= 2` and `>= 5` cutoffs. Previously a "low pressure" label in reports could describe the same transaction the scorer flagged as elevated risk.
- **Upper bin edge changed from `100` to `np.inf`.** An account with 101+ failed logins in 24h (an obvious attack) no longer silently becomes `NaN`.
- **Unmatched accounts now surface a warning.** When a transaction's `account_id` is missing from `accounts.csv`, a `warnings.warn` fires so ops can investigate instead of the orphan silently scoring clean.
- **Unused `is_large_amount` column removed.** The scorer already owns the amount thresholds; keeping two sources of truth invited drift.

### Tests

`tests/test_risk_rules.py` now has 19 tests: one per tier per signal, monotonic ordering checks for each flipped-sign rule, bool/string robustness for `is_international`, bucket alignment and edge-case checks for `build_model_frame`, and warning behavior for matched and unmatched accounts. Each bug from the review fails at least one test on the original code.

### Impact on the sample data

After the fixes, the top of the risk report looks like this:

| `risk_label` | transactions | total USD | chargebacks | chargeback rate |
| --- | --- | --- | --- | --- |
| high | 7 | 4,234.98 | 7 | 1.00 |
| medium | 4 | 5,780.00 | 1 | 0.25 |
| low | 9 | 2,117.09 | 0 | 0.00 |

All seven `high` predictions are real chargebacks, and no `low` predictions are chargebacks — on the buggy code, most of these landed in `low`.
