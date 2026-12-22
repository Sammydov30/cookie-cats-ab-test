# Cookie Cats A/B Test — should the first gate move to level 40?

> A mobile game moved its first forced-pause "gate" from level 30 to level 40.
> Did that help or hurt player retention?
>
> **Result:** moving the gate to level 40 **lowers 7-day retention by 0.82pp**
> (19.02% → 18.20%, p = 0.0016, 95% CI [−1.33, −0.31]pp). The test is well
> powered (0.97 for a 1pp effect). **Recommendation: keep the gate at level 30.**

![retention by group](images/retention_by_group.png)

## Problem
Retention is the north-star metric for a free mobile game — players who come
back are players who might spend. The team hypothesised that pushing the first
gate later (level 40 instead of 30) would let players get more invested before
being asked to wait, improving retention. We ran a randomised A/B test to find
out before shipping the change to everyone.

## Data
The [Cookie Cats A/B dataset](data/README.md): **90,189 players**, randomised on
install to `gate_30` (control, 44,700) or `gate_40` (variant, 45,489), with
1-day and 7-day return flags. See [data/README.md](data/README.md).

## Approach
1. **SRM (Sample Ratio Mismatch) check** — chi-square on the group sizes, *before*
   looking at any metric. A broken randomiser invalidates everything downstream.
2. **Two-proportion z-test** for `retention_1` and `retention_7`.
3. **Bootstrap confidence intervals** for each difference — distribution-free,
   as a cross-check on the normal approximation.
4. **Power analysis** — was the test big enough to detect a 1pp change?
5. A written **ship / don't-ship** decision separating *statistical* from
   *practical* significance.

All of the statistics live in a reusable module, [`src/ab_test.py`](src/ab_test.py),
that takes raw counts and returns a verdict — it has no dependency on this
dataset, so it drops into any two-group test.

## Results

| metric | control (gate_30) | variant (gate_40) | diff | p-value | 95% CI | verdict |
|---|---:|---:|---:|---:|---:|---|
| 1-day retention | 44.82% | 44.23% | −0.59pp | 0.074 | [−1.24, +0.06]pp | not significant |
| 7-day retention | 19.02% | 18.20% | **−0.82pp** | **0.0016** | [−1.33, −0.31]pp | **significant drop** |

- **SRM:** χ² = 6.90, p = 0.0086 — passes the strict SRM alarm threshold
  (p < 0.001), so the split is usable, though the imbalance is larger than a
  clean 50/50 would usually give (worth a note, not a blocker).
- **Power:** to detect a 1.0pp change in 7-day retention at 80% power we'd need
  ~24,658 players per arm; we had ~44,700, giving **0.97 power** — so the null
  result on 1-day retention is a genuine "no meaningful effect", not an
  underpowered test.

![bootstrap difference](images/bootstrap_diff_7day.png)

## Recommendation
**Keep the gate at level 30.** 7-day retention — the metric that matters most —
drops a small but statistically solid 0.82pp when the gate moves to level 40,
and the whole 95% CI sits below zero. The effect is under one percentage point,
but on a well-powered test of the north-star metric that is a real, avoidable
loss, so there is no case for shipping the change.

## Run it
```bash
pip install -r requirements.txt
python -m src.analyze        # prints every test + the recommendation, saves plots
pytest -q                    # unit tests for the ab_test module + data schema
```
Or with Docker:
```bash
docker build -t cookie-cats-ab . && docker run --rm cookie-cats-ab
```

## Interview notes (STAR)
- **S:** The team wanted to move the first gate from level 30 to level 40 to
  boost retention, but shipping blind risked hurting the north-star metric.
- **T:** Decide, from a randomised test, whether the change helps, hurts, or does
  nothing — with the uncertainty quantified.
- **A:** Validated the design first (SRM chi-square), then measured both
  retention horizons with two-proportion z-tests and bootstrap CIs, and ran a
  power analysis to size the test. Packaged the stats into a reusable module.
- **R:** Found a significant 0.82pp drop in 7-day retention (p = 0.0016) and
  recommended keeping level 30 — a *don't-ship* call backed by a well-powered test.

**Follow-ups I can answer:**
- *Why check SRM first?* If the split isn't what you intended, the randomiser is
  broken and every downstream p-value is meaningless — you stop before analysing.
- *z-test vs bootstrap — why both?* The z-test assumes a normal approximation;
  the bootstrap makes no such assumption. They agree here, which is reassuring.
- *Why is a sub-1pp drop worth acting on?* Statistical significance says it's
  real; the power analysis says we'd have caught it even if smaller; and 7-day
  retention compounds across millions of installs.
- *What would I watch next?* Segment by engagement (`sum_gamerounds`) — the gate
  may hurt casual players more than committed ones, which could change the call.

## Limitations & next steps
- **Single test window** — one cohort; retention can shift with seasonality, so
  I'd re-run before a permanent rollout.
- **Only two horizons** — 1- and 7-day; 14/30-day retention and revenue would
  give a fuller picture of the gate's long-run effect.
- **No segmentation** — the headline is an average; the effect may differ by
  player engagement, which is the natural next analysis.
