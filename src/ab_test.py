"""Reusable A/B testing toolkit.

Pure functions that take counts and return verdicts — no dependency on the
Cookie Cats data, so this module drops into any two-group conversion test.

Core ideas
----------
* **SRM (Sample Ratio Mismatch)** — a chi-square goodness-of-fit test on the
  group sizes. If the randomiser was fair the split matches the intended ratio;
  a failing SRM means the experiment is broken and the metrics can't be trusted.
* **Two-proportion z-test** — the standard significance test for a difference
  in conversion rates.
* **Bootstrap CI** — a distribution-free confidence interval for the difference,
  useful as a sanity check against the normal-approximation z-test.
* **Power / sample size** — how many users per arm are needed to detect a given
  effect, so we know whether a null result means "no effect" or "too small a test".
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Sequence

import numpy as np
from scipy import stats
from statsmodels.stats.proportion import (
    proportions_ztest,
    confint_proportions_2indep,
)
from statsmodels.stats.power import NormalIndPower
from statsmodels.stats.proportion import proportion_effectsize


# --------------------------------------------------------------------------- #
# Design checks
# --------------------------------------------------------------------------- #
def srm_check(counts: Sequence[int], expected_ratio: Sequence[float] | None = None):
    """Sample Ratio Mismatch chi-square test.

    counts: observed group sizes, e.g. [n_control, n_treatment].
    expected_ratio: intended split, default even. Returns (chi2, p_value).
    A small p (< 0.001 is the usual alarm) means the split is suspicious.
    """
    counts = np.asarray(counts, dtype=float)
    k = len(counts)
    if expected_ratio is None:
        expected_ratio = np.ones(k) / k
    expected_ratio = np.asarray(expected_ratio, dtype=float)
    expected_ratio = expected_ratio / expected_ratio.sum()
    expected = counts.sum() * expected_ratio
    chi2, p = stats.chisquare(counts, f_exp=expected)
    return float(chi2), float(p)


# --------------------------------------------------------------------------- #
# Significance
# --------------------------------------------------------------------------- #
def two_proportion_ztest(count_a: int, n_a: int, count_b: int, n_b: int):
    """Two-sided z-test for p_b - p_a. Returns (zstat, p_value)."""
    # statsmodels order: [a, b]; the sign of z is a-vs-b but p is two-sided.
    zstat, p = proportions_ztest([count_a, count_b], [n_a, n_b])
    return float(zstat), float(p)


def diff_confint(count_a: int, n_a: int, count_b: int, n_b: int, alpha: float = 0.05):
    """Normal-approximation CI for (p_b - p_a). Returns (low, high)."""
    low, high = confint_proportions_2indep(
        count_b, n_b, count_a, n_a, method="wald", alpha=alpha
    )
    return float(low), float(high)


def bootstrap_diff_ci(
    count_a: int,
    n_a: int,
    count_b: int,
    n_b: int,
    alpha: float = 0.05,
    n_boot: int = 10_000,
    seed: int = 42,
):
    """Bootstrap CI for (p_b - p_a) by resampling Bernoulli outcomes.

    Distribution-free: no normal approximation, which matters when a rate is
    near 0/1 or a group is small. Returns (low, high, point_estimate).
    """
    rng = np.random.default_rng(seed)
    p_a, p_b = count_a / n_a, count_b / n_b
    # Resample each arm's successes from a Binomial — equivalent to resampling
    # the 0/1 rows with replacement, but far faster.
    boot_a = rng.binomial(n_a, p_a, n_boot) / n_a
    boot_b = rng.binomial(n_b, p_b, n_boot) / n_b
    diffs = boot_b - boot_a
    low, high = np.quantile(diffs, [alpha / 2, 1 - alpha / 2])
    return float(low), float(high), float(p_b - p_a)


# --------------------------------------------------------------------------- #
# Power
# --------------------------------------------------------------------------- #
def required_sample_size(
    baseline_rate: float,
    mde_abs: float,
    alpha: float = 0.05,
    power: float = 0.80,
    ratio: float = 1.0,
):
    """Users needed PER ARM to detect an absolute lift `mde_abs` at `power`.

    baseline_rate: control conversion rate.
    mde_abs: minimum detectable effect, absolute (0.01 = one percentage point).
    """
    effect = proportion_effectsize(baseline_rate + mde_abs, baseline_rate)
    analysis = NormalIndPower()
    n = analysis.solve_power(
        effect_size=abs(effect), alpha=alpha, power=power, ratio=ratio,
        alternative="two-sided",
    )
    return int(np.ceil(n))


def achieved_power(
    baseline_rate: float,
    mde_abs: float,
    n_per_arm: int,
    alpha: float = 0.05,
):
    """Power actually achieved for detecting `mde_abs` given the arm size."""
    effect = proportion_effectsize(baseline_rate + mde_abs, baseline_rate)
    analysis = NormalIndPower()
    return float(
        analysis.solve_power(
            effect_size=abs(effect), nobs1=n_per_arm, alpha=alpha,
            ratio=1.0, alternative="two-sided",
        )
    )


# --------------------------------------------------------------------------- #
# One-call verdict
# --------------------------------------------------------------------------- #
@dataclass
class ABResult:
    rate_a: float
    rate_b: float
    abs_diff: float           # p_b - p_a
    rel_diff: float           # (p_b - p_a) / p_a
    z_stat: float
    p_value: float
    ci_low: float
    ci_high: float
    boot_ci_low: float
    boot_ci_high: float
    significant: bool
    verdict: str

    def to_dict(self):
        return asdict(self)


def ab_test(
    count_a: int,
    n_a: int,
    count_b: int,
    n_b: int,
    alpha: float = 0.05,
    label_a: str = "A",
    label_b: str = "B",
) -> ABResult:
    """Run the full battery and return a verdict.

    A is the control, B the variant. `significant` is purely statistical;
    the verdict also states the direction so a reader can weigh practical size.
    """
    if min(count_a, n_a, count_b, n_b) < 0 or count_a > n_a or count_b > n_b:
        raise ValueError("counts must satisfy 0 <= successes <= nobs")

    rate_a, rate_b = count_a / n_a, count_b / n_b
    z, p = two_proportion_ztest(count_a, n_a, count_b, n_b)
    ci_low, ci_high = diff_confint(count_a, n_a, count_b, n_b, alpha)
    b_low, b_high, _ = bootstrap_diff_ci(count_a, n_a, count_b, n_b, alpha)
    sig = p < alpha
    direction = "higher" if rate_b > rate_a else "lower"

    if sig:
        verdict = (
            f"Significant: {label_b} is {direction} than {label_a} "
            f"(p={p:.4f}, {100*alpha:.0f}% CI excludes 0)."
        )
    else:
        verdict = (
            f"Not significant (p={p:.4f}); the CI for the difference includes 0. "
            f"No evidence {label_b} differs from {label_a}."
        )

    return ABResult(
        rate_a=rate_a,
        rate_b=rate_b,
        abs_diff=rate_b - rate_a,
        rel_diff=(rate_b - rate_a) / rate_a if rate_a else float("nan"),
        z_stat=z,
        p_value=p,
        ci_low=ci_low,
        ci_high=ci_high,
        boot_ci_low=b_low,
        boot_ci_high=b_high,
        significant=sig,
        verdict=verdict,
    )
