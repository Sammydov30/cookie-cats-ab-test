# Data — Cookie Cats A/B test

`cookie_cats.csv` (~90,189 rows, one per player) is the Cookie Cats mobile-game
A/B test dataset, originally published on
[Kaggle](https://www.kaggle.com/datasets/yufengsui/mobile-games-ab-testing).
It is small (~2.7 MB) and committed here so the analysis runs out of the box.

| column | meaning |
|---|---|
| `userid` | unique player id |
| `version` | `gate_30` (control: first gate at level 30) or `gate_40` (variant: gate at level 40) |
| `sum_gamerounds` | rounds played in the first 14 days after install |
| `retention_1` | did the player return 1 day after install? |
| `retention_7` | did the player return 7 days after install? |

Players were randomised to a group when they installed the game while the test
was running.
