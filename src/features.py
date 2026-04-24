from __future__ import annotations

import warnings

import numpy as np
import pandas as pd


def build_model_frame(transactions: pd.DataFrame, accounts: pd.DataFrame) -> pd.DataFrame:
    df = transactions.merge(accounts, on="account_id", how="left")

    unmatched = df["account_id"][df["prior_chargebacks"].isna()].unique()
    if len(unmatched) > 0:
        warnings.warn(
            f"{len(unmatched)} transaction account_id(s) not found in accounts: "
            f"{sorted(unmatched.tolist())}"
        )

    # Buckets match the thresholds used in risk_rules.score_transaction.
    df["login_pressure"] = pd.cut(
        df["failed_logins_24h"],
        bins=[-1, 1, 4, np.inf],
        labels=["none", "elevated", "severe"],
    )

    return df
