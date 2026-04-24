import warnings

import pandas as pd

from features import build_model_frame
from risk_rules import label_risk, score_transaction


BASELINE_TX = {
    "device_risk_score": 0,
    "is_international": 0,
    "amount_usd": 0,
    "velocity_24h": 0,
    "failed_logins_24h": 0,
    "prior_chargebacks": 0,
}


def _tx(**overrides):
    tx = dict(BASELINE_TX)
    tx.update(overrides)
    return tx


def _tx_row(**overrides):
    row = {
        "transaction_id": 1,
        "account_id": 1,
        "amount_usd": 10.0,
        "device_risk_score": 0,
        "is_international": 0,
        "velocity_24h": 1,
        "failed_logins_24h": 0,
    }
    row.update(overrides)
    return row


# ---------- label_risk thresholds ----------


def test_label_risk_low_band():
    assert label_risk(0) == "low"
    assert label_risk(29) == "low"


def test_label_risk_medium_band():
    assert label_risk(30) == "medium"
    assert label_risk(59) == "medium"


def test_label_risk_high_band():
    assert label_risk(60) == "high"
    assert label_risk(100) == "high"


# ---------- score_transaction: one signal at a time ----------


def test_clean_transaction_scores_zero():
    assert score_transaction(_tx()) == 0


def test_amount_tiers_add_expected_points():
    assert score_transaction(_tx(amount_usd=100)) == 0
    assert score_transaction(_tx(amount_usd=700)) == 10
    assert score_transaction(_tx(amount_usd=1200)) == 25


def test_high_device_risk_adds_more_than_medium():
    # Catches sign flip on device_risk_score >= 70.
    clean = score_transaction(_tx(device_risk_score=10))
    medium = score_transaction(_tx(device_risk_score=50))
    high = score_transaction(_tx(device_risk_score=80))
    assert clean == 0
    assert medium == 10
    assert high == 25
    assert high > medium > clean


def test_international_adds_risk():
    # Catches sign flip on is_international.
    assert score_transaction(_tx(is_international=1)) == 15
    assert score_transaction(_tx(is_international=0)) == 0


def test_high_velocity_adds_more_than_medium():
    # Catches sign flip on velocity_24h >= 6.
    clean = score_transaction(_tx(velocity_24h=1))
    medium = score_transaction(_tx(velocity_24h=4))
    high = score_transaction(_tx(velocity_24h=8))
    assert clean == 0
    assert medium == 5
    assert high == 20
    assert high > medium > clean


def test_failed_logins_tiers_add_expected_points():
    assert score_transaction(_tx(failed_logins_24h=0)) == 0
    assert score_transaction(_tx(failed_logins_24h=3)) == 10
    assert score_transaction(_tx(failed_logins_24h=6)) == 20


def test_prior_chargebacks_add_risk():
    # Catches sign flip on both prior_chargebacks tiers.
    clean = score_transaction(_tx(prior_chargebacks=0))
    one = score_transaction(_tx(prior_chargebacks=1))
    repeat = score_transaction(_tx(prior_chargebacks=3))
    assert clean == 0
    assert one == 5
    assert repeat == 20
    assert repeat > one > clean


# ---------- Robustness of is_international comparison ----------


def test_is_international_accepts_bool_and_numeric_string():
    # Catches the fragile `== 1` comparison: after the fix,
    # True/"1" should fire the rule and False/"0" should not.
    assert score_transaction(_tx(is_international=True)) == 15
    assert score_transaction(_tx(is_international="1")) == 15
    assert score_transaction(_tx(is_international=False)) == 0
    assert score_transaction(_tx(is_international="0")) == 0


# ---------- Score bounds ----------


def test_score_is_clamped_to_100():
    worst = _tx(
        device_risk_score=99,
        is_international=1,
        amount_usd=9999,
        velocity_24h=99,
        failed_logins_24h=99,
        prior_chargebacks=99,
    )
    assert score_transaction(worst) == 100


def test_score_is_never_negative():
    assert score_transaction(_tx()) >= 0


# ---------- End-to-end label for the worst case ----------


def test_worst_case_transaction_labels_high():
    worst = _tx(
        device_risk_score=85,
        is_international=1,
        amount_usd=1500,
        velocity_24h=8,
        failed_logins_24h=6,
        prior_chargebacks=3,
    )
    assert label_risk(score_transaction(worst)) == "high"


# ---------- features.build_model_frame ----------


def test_login_pressure_buckets_match_scorer_thresholds():
    # Catches the bucket mismatch: scorer treats >=2 as elevated
    # and >=5 as severe, so features must label the same rows the
    # same way.
    tx = pd.DataFrame(
        [
            _tx_row(transaction_id=1, failed_logins_24h=0),
            _tx_row(transaction_id=2, failed_logins_24h=1),
            _tx_row(transaction_id=3, failed_logins_24h=2),
            _tx_row(transaction_id=4, failed_logins_24h=4),
            _tx_row(transaction_id=5, failed_logins_24h=5),
            _tx_row(transaction_id=6, failed_logins_24h=50),
        ]
    )
    accounts = pd.DataFrame([{"account_id": 1, "prior_chargebacks": 0}])
    frame = build_model_frame(tx, accounts)
    assert frame["login_pressure"].astype(str).tolist() == [
        "none",
        "none",
        "elevated",
        "elevated",
        "severe",
        "severe",
    ]


def test_login_pressure_handles_values_above_100():
    # Catches the hard-coded upper bin edge of 100 that silently
    # produced NaN for extreme attack volumes.
    tx = pd.DataFrame([_tx_row(failed_logins_24h=500)])
    accounts = pd.DataFrame([{"account_id": 1, "prior_chargebacks": 0}])
    frame = build_model_frame(tx, accounts)
    assert frame["login_pressure"].isna().sum() == 0
    assert str(frame["login_pressure"].iloc[0]) == "severe"


def test_is_large_amount_column_removed():
    # Catches reintroduction of the duplicated amount flag that
    # was never consumed by the scorer.
    tx = pd.DataFrame([_tx_row(amount_usd=2000)])
    accounts = pd.DataFrame([{"account_id": 1, "prior_chargebacks": 0}])
    frame = build_model_frame(tx, accounts)
    assert "is_large_amount" not in frame.columns


def test_unmatched_account_emits_warning():
    # Catches the silent left-join for orphan transactions that
    # currently let them skip the prior_chargebacks rule.
    tx = pd.DataFrame([_tx_row(account_id=999)])
    accounts = pd.DataFrame([{"account_id": 1, "prior_chargebacks": 0}])
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        build_model_frame(tx, accounts)
    assert any(
        "not found in accounts" in str(w.message) for w in caught
    ), "expected a warning for an unmatched account_id"


def test_matched_accounts_do_not_warn():
    tx = pd.DataFrame([_tx_row(account_id=1)])
    accounts = pd.DataFrame([{"account_id": 1, "prior_chargebacks": 0}])
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        build_model_frame(tx, accounts)
    assert not any(
        "not found in accounts" in str(w.message) for w in caught
    )
