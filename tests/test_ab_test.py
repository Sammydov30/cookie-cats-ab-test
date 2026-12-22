"""Unit tests for the reusable A/B module + a data schema check."""
from pathlib import Path

import pandas as pd
import pytest

from src.ab_test import (
    srm_check,
    two_proportion_ztest,
    ab_test,
    required_sample_size,
    achieved_power,
    bootstrap_diff_ci,
)

DATA = Path(__file__).resolve().parents[1] / "data" / "cookie_cats.csv"


# --- SRM ------------------------------------------------------------------ #
def test_srm_even_split_is_fair():
    _, p = srm_check([5000, 5000])
    assert p > 0.99  # a perfect split can't look suspicious


def test_srm_detects_bad_split():
    _, p = srm_check([5000, 4000])
    assert p < 0.001  # a 10-point imbalance on 9k users is a clear SRM


# --- significance --------------------------------------------------------- #
def test_identical_rates_not_significant():
    res = ab_test(1000, 5000, 1000, 5000)
    assert not res.significant
    assert abs(res.abs_diff) < 1e-9
    assert res.ci_low < 0 < res.ci_high


def test_clear_difference_is_significant():
    res = ab_test(1000, 5000, 1500, 5000)  # 20% vs 30%
    assert res.significant
    assert res.p_value < 1e-10
    assert res.abs_diff > 0
    assert res.ci_low > 0  # CI entirely above zero


def test_ztest_sign_and_pvalue_bounds():
    z, p = two_proportion_ztest(1000, 5000, 1500, 5000)
    assert 0.0 <= p <= 1.0
    assert z != 0.0


def test_bad_counts_raise():
    with pytest.raises(ValueError):
        ab_test(6000, 5000, 100, 5000)  # successes > nobs


# --- bootstrap ------------------------------------------------------------ #
def test_bootstrap_brackets_point_estimate():
    low, high, point = bootstrap_diff_ci(1000, 5000, 1200, 5000, seed=1)
    assert low < point < high


def test_bootstrap_is_deterministic_with_seed():
    a = bootstrap_diff_ci(1000, 5000, 1200, 5000, seed=7)
    b = bootstrap_diff_ci(1000, 5000, 1200, 5000, seed=7)
    assert a == b


# --- power ---------------------------------------------------------------- #
def test_smaller_effect_needs_bigger_sample():
    big_effect = required_sample_size(0.19, mde_abs=0.03)
    small_effect = required_sample_size(0.19, mde_abs=0.01)
    assert small_effect > big_effect


def test_power_increases_with_sample():
    low = achieved_power(0.19, mde_abs=0.01, n_per_arm=5000)
    high = achieved_power(0.19, mde_abs=0.01, n_per_arm=45000)
    assert high > low
    assert 0 <= low <= 1 and 0 <= high <= 1


# --- data schema ---------------------------------------------------------- #
def test_dataset_schema():
    df = pd.read_csv(DATA)
    assert len(df) > 85_000
    assert set(["userid", "version", "sum_gamerounds",
                "retention_1", "retention_7"]).issubset(df.columns)
    assert set(df["version"].unique()) == {"gate_30", "gate_40"}
