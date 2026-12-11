# Do Poker Players Defend Enough? River Decisions vs. Game-Theoretic Break-Even Rates

ECE 225 (Probability & Statistics for Data Science, UC San Diego) final project — Zixiang Jin.

**Report:** [`report/report.pdf`](report/report.pdf)

## Question

When a player bets `s` times the pot on the river (the last betting round), pot odds give two
break-even rates, and both hold in a game-theoretic equilibrium:

| Decision | Break-even condition |
|---|---|
| A pure bluff is profitable if the opponent folds more often than | `alpha(s) = s / (1 + s)` |
| A call is profitable if the caller wins more often than | `beta(s) = s / (1 + 2s)` |

Using 21.6 million real online hands, the project tests whether players fold and call in
line with these rates, how the gaps depend on bet size, stake level, betting line and player
volume, and how much individual players differ.

## Main findings

* Players fold **+16.7 percentage points** more often than `alpha(s)`, in every bet-size bin,
  at every stake, on every site and in every betting line. A pure bluff earns 0.27 pots on average.
* Calls win 36–41% of the time whatever the bet size, well above `beta(s)`, so calls are
  profitable except against overbets (`s > 1.5`).
* The gaps do **not** shrink at higher stakes and **grow** with player volume.
* Under an empirical-Bayes beta-binomial model, 93% of players with at least 20 decisions are
  credibly over-folders.
* Professionals playing the Pluribus AI show the same +17 pp gap; Pluribus itself shows +7 pp.

![Fold and calling-win rates against the break-even curves](figures/fig2_rates_vs_theory.png)

## Methods

Cluster-robust tests of mean excess over the break-even rate (clustered by player), Wilson
intervals, Poisson cluster bootstrap, Benjamini–Hochberg and Bonferroni correction over all
30 tests, logistic regressions with clustered errors, an empirical-Bayes beta-binomial model
of individual players, a power analysis, and robustness checks (short stacks, rake, missing
outcomes).

## Data

[A Dataset of Poker Hand Histories](https://doi.org/10.5281/zenodo.13997158) (J. Kim, 2024),
Zenodo record 13997158, CC BY 4.0, in the open PHH format. The project uses:

* **HandHQ**: 21.6 million anonymized online no-limit hold'em hands from six sites,
  July 1–23, 2009, at stakes from 25NL ($0.10/$0.25) to 1000NL ($5/$10).
* **Pluribus**: the 10,000 six-player hands played by the Pluribus AI against professionals
  (Brown & Sandholm, 2019).

`data/river_bets.csv.gz` (27 MB) is the extracted table of 2.2 million heads-up river bets, with
player names replaced by integer ids. It is all `analysis.py` needs. The raw archive (1.9 GB) is
not stored here; to rebuild the table from scratch, download it:

```bash
mkdir -p data/raw
curl -L -o data/raw/poker-hand-histories.zip "https://zenodo.org/api/records/13997158/files/poker-hand-histories.zip/content"
```

The expected MD5 checksum is `0918a30f97bda0129897b7e0f1ec895a`.

## Reproducing the results

```bash
pip install -r requirements.txt

# Optional: rebuild the river-bet table from the raw archive (~12 min on 18 cores)
python src/extract_river.py data/raw/poker-hand-histories.zip data/raw/river_bets_full.csv.gz
python src/make_compact.py data/raw/river_bets_full.csv.gz data/river_bets.csv.gz
cp data/raw/river_bets_full_funnel.csv data/river_bets_funnel.csv

# Statistics, figures and the report
python src/analysis.py data/river_bets.csv.gz data/river_bets_funnel.csv
python src/make_report.py
```

| Script | What it does | Output |
|---|---|---|
| `src/extract_river.py` | Replays every hand action by action and records each heads-up river bet, the opponent's response and, for calls, who won | river-bet table and a funnel of counts |
| `src/evaluator.py` | Seven-card hand evaluator that settles showdowns (`python src/evaluator.py` runs its self-checks) | — |
| `src/make_compact.py` | Drops unused columns and replaces hashed player names with integer ids | `data/river_bets.csv.gz` |
| `src/analysis.py` | Hypothesis tests, bootstrap, regressions, empirical Bayes, figures | `figures/`, `results/` |
| `src/make_report.py` | Builds the PDF report; every number is read from `results/` | `report/report.pdf` |

## Repository layout

```
src/        extraction, evaluator, analysis and report scripts
data/       extracted river-bet table and extraction funnel
results/    tables (CSV), summary numbers (JSON) and the analysis log
figures/    figures used in the report
report/     final report (PDF)
```
