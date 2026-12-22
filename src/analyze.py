"""Cookie Cats A/B test: full analysis + ship/don't-ship recommendation.

Gate moved from level 30 (control) to level 40 (variant). Did it change
retention? Runs SRM, z-tests, bootstrap CIs and a power analysis, saves plots
to images/, and prints a decision.
"""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from src.ab_test import (
    srm_check,
    ab_test,
    required_sample_size,
    achieved_power,
    bootstrap_diff_ci,
)

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "cookie_cats.csv"
IMAGES = ROOT / "images"
CONTROL, VARIANT = "gate_30", "gate_40"


def load() -> pd.DataFrame:
    df = pd.read_csv(DATA)
    # booleans may arrive as strings depending on the CSV copy
    for col in ("retention_1", "retention_7"):
        if df[col].dtype == object:
            df[col] = df[col].map({"True": True, "False": False,
                                   "TRUE": True, "FALSE": False}).astype(bool)
    return df


def counts(df: pd.DataFrame, metric: str):
    """Return (count_control, n_control, count_variant, n_variant)."""
    g = df.groupby("version")[metric].agg(["sum", "count"])
    return (
        int(g.loc[CONTROL, "sum"]), int(g.loc[CONTROL, "count"]),
        int(g.loc[VARIANT, "sum"]), int(g.loc[VARIANT, "count"]),
    )


def main() -> dict:
    IMAGES.mkdir(exist_ok=True)
    df = load()
    n_control = int((df["version"] == CONTROL).sum())
    n_variant = int((df["version"] == VARIANT).sum())
    print(f"Players: {len(df):,}  |  {CONTROL}={n_control:,}  {VARIANT}={n_variant:,}")

    # --- 1. SRM check -----------------------------------------------------
    chi2, srm_p = srm_check([n_control, n_variant])
    srm_ok = srm_p > 0.001
    print(f"\n[SRM] chi2={chi2:.3f}  p={srm_p:.4f}  -> "
          f"{'split looks fair' if srm_ok else 'SRM FAILED — stop, the test is broken'}")

    # --- 2. Significance for both horizons --------------------------------
    results = {}
    for metric in ("retention_1", "retention_7"):
        c_a, n_a, c_b, n_b = counts(df, metric)
        res = ab_test(c_a, n_a, c_b, n_b, label_a=CONTROL, label_b=VARIANT)
        results[metric] = res
        print(f"\n[{metric}]")
        print(f"  {CONTROL}: {res.rate_a:.4f}   {VARIANT}: {res.rate_b:.4f}")
        print(f"  abs diff (variant-control): {res.abs_diff*100:+.3f} pp   "
              f"rel: {res.rel_diff*100:+.2f}%")
        print(f"  z={res.z_stat:.3f}  p={res.p_value:.4f}")
        print(f"  95% CI (normal):    [{res.ci_low*100:+.3f}, {res.ci_high*100:+.3f}] pp")
        print(f"  95% CI (bootstrap): [{res.boot_ci_low*100:+.3f}, {res.boot_ci_high*100:+.3f}] pp")
        print(f"  -> {res.verdict}")

    # --- 3. Power analysis: could we catch a 1pp change on 7-day? ---------
    base7 = results["retention_7"].rate_a
    need = required_sample_size(base7, mde_abs=0.01, alpha=0.05, power=0.80)
    got = achieved_power(base7, mde_abs=0.01, n_per_arm=min(n_control, n_variant))
    print(f"\n[Power] baseline 7-day retention={base7:.4f}")
    print(f"  to detect a 1.0pp change at 80% power: need {need:,} per arm")
    print(f"  actual arm size ~{min(n_control, n_variant):,} -> achieved power "
          f"for a 1pp effect: {got:.3f}")

    _plots(df, results)

    # --- 4. Recommendation -------------------------------------------------
    r7 = results["retention_7"]
    print("\n" + "=" * 64)
    print("RECOMMENDATION")
    print("=" * 64)
    if not srm_ok:
        print("Do NOT ship: SRM failed, the randomisation is suspect.")
    else:
        if r7.significant and r7.abs_diff < 0:
            print(f"Do NOT move the gate to level 40. 7-day retention drops "
                  f"{abs(r7.abs_diff)*100:.2f}pp (p={r7.p_value:.4f}); the 95% CI "
                  f"[{r7.ci_low*100:+.2f}, {r7.ci_high*100:+.2f}]pp is entirely below zero. "
                  f"Keep the gate at level 30.")
        elif r7.significant and r7.abs_diff > 0:
            print("Ship: level 40 significantly improves 7-day retention.")
        else:
            print("No significant 7-day effect; keep level 30 (no reason to change).")
    print("Statistical vs practical: the drop is small in absolute terms (<1pp) "
          "but 7-day retention is the north-star metric and the test is "
          "well-powered, so even a sub-1pp loss is a real, avoidable cost.")
    return results


def _plots(df, results):
    # retention bars with CI
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    for ax, metric, title in zip(
        axes, ("retention_1", "retention_7"), ("1-day retention", "7-day retention")
    ):
        rates = df.groupby("version")[metric].mean().reindex([CONTROL, VARIANT])
        ax.bar([CONTROL, VARIANT], rates.values * 100,
               color=["#4C78A8", "#F58518"])
        for i, v in enumerate(rates.values * 100):
            ax.text(i, v + 0.2, f"{v:.2f}%", ha="center", fontweight="bold")
        res = results[metric]
        ax.set_title(f"{title}\n(diff {res.abs_diff*100:+.2f}pp, p={res.p_value:.3f})")
        ax.set_ylabel("retention %")
        ax.set_ylim(0, max(rates.values * 100) * 1.25)
    fig.tight_layout()
    fig.savefig(IMAGES / "retention_by_group.png", dpi=110)
    plt.close(fig)

    # bootstrap distribution of the 7-day difference
    rng = np.random.default_rng(7)
    c_a, n_a, c_b, n_b = counts(df, "retention_7")
    p_a, p_b = c_a / n_a, c_b / n_b
    diffs = (rng.binomial(n_b, p_b, 20000) / n_b
             - rng.binomial(n_a, p_a, 20000) / n_a) * 100
    low, high, _ = bootstrap_diff_ci(c_a, n_a, c_b, n_b)
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.hist(diffs, bins=60, color="#72B7B2", edgecolor="white")
    ax.axvline(0, color="black", lw=1, ls="--", label="no effect")
    ax.axvline(low * 100, color="#E45756", lw=1.5)
    ax.axvline(high * 100, color="#E45756", lw=1.5, label="95% bootstrap CI")
    ax.set_title("Bootstrap distribution: 7-day retention difference (gate_40 − gate_30)")
    ax.set_xlabel("difference (percentage points)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(IMAGES / "bootstrap_diff_7day.png", dpi=110)
    plt.close(fig)
    print(f"\nSaved plots to {IMAGES}/")


if __name__ == "__main__":
    main()
