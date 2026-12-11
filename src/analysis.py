"""Statistical analysis of heads-up river bets against game-theoretic break-even rates.

Reads the output of extract_river.py and writes figures to figures/ and tables
and summary numbers to results/.

Usage:
    python src/analysis.py data/river_bets.csv.gz data/river_bets_funnel.csv

Theory. Let the pot be P and the (effective) bet be sP.
  * A pure bluff risks sP to win P, so it breaks even when the opponent folds
    with probability alpha(s) = s / (1 + s).
  * A call risks sP to win P + sP, so it breaks even when the caller wins with
    probability beta(s) = s / (1 + 2s).
In a game-theoretic equilibrium both indifference conditions hold, so the
observed fold rate and calling win rate are compared with alpha(s) and beta(s).
"""

import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import optimize, stats
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import proportion_confint

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIG = os.path.join(ROOT, "figures")
RES = os.path.join(ROOT, "results")

STAKES = ["25NL", "50NL", "100NL", "200NL", "400NL", "600NL", "1000NL"]
S_MIN, S_MAX = 0.10, 3.0
BIN_EDGES = [0.10, 0.30, 0.45, 0.60, 0.80, 1.05, 1.50, 3.00]
BOOT = 1000
VOLUME_EDGES = [1, 10, 50, 200, 10**9]
VOLUME_LABELS = ["1-9", "10-49", "50-199", "200+"]
RNG = np.random.default_rng(225)

# Colors from the validated reference palette (blue, orange) plus neutral ink.
BLUE, ORANGE, INK, MUTED, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e5e5e5"

plt.rcParams.update({
    "font.family": "serif", "font.serif": ["Times New Roman", "DejaVu Serif"],
    "font.size": 8.5, "axes.titlesize": 9, "axes.labelsize": 8.5,
    "xtick.labelsize": 7.5, "ytick.labelsize": 7.5, "legend.fontsize": 7.5,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.edgecolor": MUTED, "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": MUTED,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6,
    "savefig.dpi": 300, "savefig.bbox": "tight",
})


def alpha(s):
    return s / (1 + s)


def beta(s):
    return s / (1 + 2 * s)


def load(path):
    df = pd.read_csv(path, dtype={"hand": str, "bettor": str, "opponent": str})
    df["fold"] = (df["response"] == "fold").astype(int)
    df["alpha"] = alpha(df["s"])
    df["beta"] = beta(df["s"])
    # Player ids are hashed per site, so a cluster is a (site, id) pair.
    df["opp_id"] = df["site"] + ":" + df["opponent"]
    df["bet_id"] = df["site"] + ":" + df["bettor"]
    return df


def cluster_mean_test(d, groups):
    """Mean of d with a cluster-robust standard error; returns (mean, se, p)."""
    fit = smf.ols("d ~ 1", data=pd.DataFrame({"d": d})).fit(
        cov_type="cluster", cov_kwds={"groups": pd.factorize(groups)[0]})
    return fit.params.iloc[0], fit.bse.iloc[0], fit.pvalues.iloc[0]


def cluster_boot_ci(d, groups, reps=BOOT):
    """Poisson cluster bootstrap 95% CI for the mean of d."""
    codes, _ = pd.factorize(groups)
    sums = np.bincount(codes, weights=d)
    cnts = np.bincount(codes).astype(float)
    est = []
    for _ in range(reps):
        w = RNG.poisson(1.0, size=len(sums))
        est.append((w @ sums) / (w @ cnts))
    return np.percentile(est, [2.5, 97.5])


def by_bin(df, value, theory, groups):
    """Per bet-size bin: observed rate, Wilson CI, theory, gap and cluster-robust test."""
    rows = []
    cut = pd.cut(df["s"], BIN_EDGES, right=False)
    for interval, g in df.groupby(cut, observed=True):
        k, n = g[value].sum(), len(g)
        lo, hi = proportion_confint(k, n, method="wilson")
        gap, se, p = cluster_mean_test(g[value] - g[theory], g[groups])
        rows.append({
            "bin": f"{interval.left:.2f}-{interval.right:.2f}", "s_mean": g["s"].mean(), "n": n,
            "rate": k / n, "ci_lo": lo, "ci_hi": hi, "theory": g[theory].mean(),
            "gap": gap, "gap_se": se, "p": p,
        })
    return pd.DataFrame(rows)


def by_stake(df, value, theory, groups):
    rows = []
    for stake in STAKES:
        g = df[df["stake"] == stake]
        if g.empty:
            continue
        d = (g[value] - g[theory]).to_numpy()
        gap, se, p = cluster_mean_test(d, g[groups])
        lo, hi = cluster_boot_ci(d, g[groups])
        rows.append({"stake": stake, "bb": g["bb"].median(), "n": len(g), "rate": g[value].mean(),
                     "theory": g[theory].mean(), "gap": gap, "boot_lo": lo, "boot_hi": hi, "p": p})
    return pd.DataFrame(rows)


def stake_trend(df, value, theory, groups):
    """OLS of (outcome - theory) on log10(big blind), clustered by player."""
    data = pd.DataFrame({"d": df[value] - df[theory], "lbb": np.log10(df["bb"] * 100)})
    fit = smf.ols("d ~ lbb", data=data).fit(
        cov_type="cluster", cov_kwds={"groups": pd.factorize(df[groups])[0]})
    return {"slope": fit.params["lbb"], "se": fit.bse["lbb"], "p": fit.pvalues["lbb"]}


def logit(df, formula, groups):
    fit = smf.logit(formula, data=df).fit(
        disp=0, cov_type="cluster", cov_kwds={"groups": pd.factorize(df[groups])[0]})
    ci = fit.conf_int()
    out = pd.DataFrame({"coef": fit.params, "se": fit.bse, "p": fit.pvalues,
                        "or": np.exp(fit.params), "or_lo": np.exp(ci[0]), "or_hi": np.exp(ci[1])})
    return out, fit


def empirical_bayes(df, min_n=20):
    """Beta-binomial model of individual players' fold rates against ~half-to-pot bets."""
    g = df[(df["s"] >= 0.4) & (df["s"] < 0.8)]
    per = g.groupby("opp_id").agg(k=("fold", "sum"), n=("fold", "size"), a=("alpha", "mean"))
    per = per[per["n"] >= min_n]

    def nll(theta):
        a, b = np.exp(theta)
        return -stats.betabinom.logpmf(per["k"], per["n"], a, b).sum()

    res = optimize.minimize(nll, x0=np.log([2.0, 3.0]), method="Nelder-Mead")
    a0, b0 = np.exp(res.x)
    post_a, post_b = a0 + per["k"], b0 + per["n"] - per["k"]
    per["raw"] = per["k"] / per["n"]
    per["post_mean"] = post_a / (post_a + post_b)
    per["p_over"] = stats.beta.sf(per["a"], post_a, post_b)   # P(fold rate > alpha | data)
    prior_sd = np.sqrt(a0 * b0 / ((a0 + b0) ** 2 * (a0 + b0 + 1)))
    summary = {
        "players": int(len(per)), "decisions": int(per["n"].sum()), "median_n": float(per["n"].median()),
        "prior_a": a0, "prior_b": b0, "prior_mean": a0 / (a0 + b0), "prior_sd": prior_sd,
        "alpha_mean": float(per["a"].mean()),
        "share_overfold_95": float((per["p_over"] > 0.95).mean()),
        "share_underfold_95": float((per["p_over"] < 0.05).mean()),
        "raw_sd": float(per["raw"].std()), "post_sd": float(per["post_mean"].std()),
    }
    return per, summary


# ----------------------------------------------------------------- figures

def fig_bet_sizes(df):
    fig, ax = plt.subplots(figsize=(3.4, 2.0))
    groups = {"25-50NL": ["25NL", "50NL"], "100-200NL": ["100NL", "200NL"],
              "400-1000NL": ["400NL", "600NL", "1000NL"]}
    bins = np.arange(S_MIN, 1.5001, 0.025)
    for (label, stakes), color, ls in zip(groups.items(), [BLUE, ORANGE, INK], ["-", "-", "--"]):
        s = df.loc[df["stake"].isin(stakes), "s"]
        # Share of all bets in each bin, so the three groups are comparable.
        h, e = np.histogram(s, bins=bins)
        ax.step(e[:-1], h / len(s), where="post", color=color, lw=1.2, ls=ls, label=f"{label} (n={len(s):,})")
    ax.set_xlim(S_MIN, 1.5)
    ax.set_ylim(0, 0.24)
    ax.set_xlabel("Bet size s (bet / pot); bets above 1.5 pot not shown")
    ax.set_ylabel("Share of bets (bin width 0.025)")
    ax.legend(frameon=False, loc="upper right")
    fig.savefig(os.path.join(FIG, "fig1_bet_sizes.png"))
    plt.close(fig)


def fig_rates(fold_bins, win_bins):
    fig, axes = plt.subplots(2, 1, figsize=(3.4, 4.1))
    grid = np.linspace(S_MIN, S_MAX, 200)
    panels = [
        (axes[0], fold_bins, alpha, "Opponent fold rate", "(a) Folding vs. bluff break-even s/(1+s)"),
        (axes[1], win_bins, beta, "Caller win rate", "(b) Calling vs. call break-even s/(1+2s)"),
    ]
    for ax, t, f, ylabel, title in panels:
        ax.plot(grid, f(grid), color=MUTED, lw=1.4, ls="--", label="Break-even (equilibrium)")
        ax.errorbar(t["s_mean"], t["rate"], yerr=[t["rate"] - t["ci_lo"], t["ci_hi"] - t["rate"]],
                    fmt="o", ms=4.5, color=BLUE, ecolor=BLUE, elinewidth=1.2, capsize=2,
                    label="Observed (95% CI)")
        ax.set_xscale("log")
        ax.set_xticks([0.2, 0.33, 0.5, 0.75, 1, 1.5, 2])
        ax.set_xticklabels(["0.2", "1/3", "1/2", "3/4", "1", "1.5", "2"])
        ax.set_xlabel("Bet size s (bet / pot, log scale)")
        ax.set_ylabel(ylabel)
        ax.set_title(title, loc="left")
        ax.set_ylim(0, 0.9)
        ax.legend(frameon=False, loc="upper left")
    fig.tight_layout(h_pad=1.2)
    fig.savefig(os.path.join(FIG, "fig2_rates_vs_theory.png"))
    plt.close(fig)


def fig_stakes(fold_stake, win_stake, vol_table):
    fig, axes = plt.subplots(2, 1, figsize=(3.4, 3.7))
    series = [(BLUE, "o", -0.1, "Fold rate - s/(1+s)"), (ORANGE, "s", 0.1, "Caller win rate - s/(1+2s)")]

    ax = axes[0]
    x = np.arange(len(STAKES))
    for t, (color, marker, dx, label) in zip([fold_stake, win_stake], series):
        t = t.set_index("stake").reindex(STAKES)
        ax.errorbar(x + dx, t["gap"], yerr=[t["gap"] - t["boot_lo"], t["boot_hi"] - t["gap"]],
                    fmt=marker, ms=4.5, color=color, ecolor=color, elinewidth=1.2, capsize=2, label=label)
    ax.set_xticks(x)
    ax.set_xticklabels(STAKES)
    ax.set_xlabel("Stake level")
    ax.set_title("(a) By stake", loc="left")

    ax = axes[1]
    x = np.arange(len(vol_table))
    for cols, (color, marker, dx, label) in zip([("fold_gap", "fold_lo", "fold_hi"), ("win_gap", "win_lo", "win_hi")], series):
        g, lo, hi = (vol_table[c] for c in cols)
        ax.errorbar(x + dx, g, yerr=[g - lo, hi - g], fmt=marker, ms=4.5, color=color, ecolor=color,
                    elinewidth=1.2, capsize=2, label=label)
    ax.set_xticks(x)
    ax.set_xticklabels([f"{v}\n({p:,} players)" for v, p in zip(vol_table["volume"], vol_table["players"])])
    ax.set_xlabel("Deciding player's river decisions in the data")
    ax.set_title("(b) By player volume", loc="left")

    for ax in axes:
        ax.axhline(0, color=MUTED, lw=1, ls="--")
        ax.set_ylabel("Observed - break-even")
        ax.set_ylim(-0.02, 0.24)
    axes[0].legend(frameon=False, loc="lower left", ncol=1)
    fig.tight_layout(h_pad=1.2)
    fig.savefig(os.path.join(FIG, "fig3_gap_by_stake.png"))
    plt.close(fig)


def fig_ev(fold_bins, win_bins):
    fig, ax = plt.subplots(figsize=(3.4, 1.9))
    ax.axhline(0, color=MUTED, lw=1, ls="--")
    ax.plot(fold_bins["s_mean"], fold_bins["ev_bluff"], "-o", color=BLUE, ms=4.5, lw=1.6,
            label="Pure bluff (per bet)")
    ax.plot(win_bins["s_mean"], win_bins["ev_call"], "-s", color=ORANGE, ms=4.5, lw=1.6,
            label="Call (per call)")
    ax.set_xscale("log")
    ax.set_xticks([0.2, 0.33, 0.5, 0.75, 1, 1.5, 2])
    ax.set_xticklabels(["0.2", "1/3", "1/2", "3/4", "1", "1.5", "2"])
    ax.set_xlabel("Bet size s (bet / pot, log scale)")
    ax.set_ylabel("Mean profit (pots)")
    ax.set_ylim(-0.2, 0.5)
    ax.legend(frameon=False, loc="upper left", ncol=2)
    fig.savefig(os.path.join(FIG, "fig5_ev_by_size.png"))
    plt.close(fig)


def fig_players(per, eb):
    fig, ax = plt.subplots(figsize=(3.4, 2.0))
    bins = np.linspace(0, 1, 41)
    ax.hist(per["raw"], bins=bins, color=GRID, edgecolor=MUTED, lw=0.4, label="Raw player fold rate")
    ax.hist(per["post_mean"], bins=bins, histtype="step", color=BLUE, lw=1.6, label="Empirical-Bayes estimate")
    ax.axvline(eb["alpha_mean"], color=ORANGE, lw=1.4, ls="--", label=f"Mean break-even ({eb['alpha_mean']:.2f})")
    ax.set_xlabel("Fold rate vs. bets of 0.4-0.8 pot")
    ax.set_ylabel("Players")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, ax.get_ylim()[1] * 1.45)   # headroom so the legend clears the bars
    ax.legend(frameon=False, loc="upper left")
    fig.savefig(os.path.join(FIG, "fig4_player_fold_rates.png"))
    plt.close(fig)


# ----------------------------------------------------------------- main

def main(path, funnel_path):
    os.makedirs(FIG, exist_ok=True)
    os.makedirs(RES, exist_ok=True)
    raw = load(path)
    summary = {}

    hum = raw[raw["source"] == "HandHQ"].copy()
    summary["river_bets_all"] = int(len(hum))
    hum = hum[(hum["s"] >= S_MIN) & (hum["s"] <= S_MAX)]
    summary["river_bets_kept"] = int(len(hum))
    summary["share_kept"] = len(hum) / summary["river_bets_all"]
    calls = hum[(hum["response"] == "call") & hum["opp_win"].notna()].copy()
    summary["calls_all"] = int((hum["response"] == "call").sum())
    summary["calls_with_outcome"] = int(len(calls))
    summary["outcome_by_source"] = calls["winner_source"].value_counts().to_dict()
    agree = raw["eval_agrees"].dropna()
    summary["evaluator_checked"], summary["evaluator_agree"] = int(len(agree)), int(agree.sum())
    dis = raw[raw["eval_agrees"] == 0]
    summary["evaluator_disagree_by_site"] = dis["site"].value_counts().to_dict()
    summary["evaluator_disagree_true_ties"] = int((dis["opp_win"] == 0.5).sum())
    summary["players_deciding"] = int(hum["opp_id"].nunique())
    summary["players_betting"] = int(hum["bet_id"].nunique())
    summary["response_share"] = hum["response"].value_counts(normalize=True).to_dict()
    summary["s_median"] = float(hum["s"].median())
    summary["share_half_pot"] = float(hum["s"].between(0.48, 0.52).mean())
    summary["share_full_pot"] = float(hum["s"].between(0.97, 1.03).mean())
    summary["share_over_1_5"] = float((hum["s"] > 1.5).mean())
    summary["sites"] = hum["site"].value_counts().to_dict()
    summary["calls_missing_by_site"] = (
        hum[hum["response"] == "call"].assign(miss=lambda d: d["opp_win"].isna())
        .groupby("site")["miss"].mean().to_dict())

    # Funnel / data description per stake.
    funnel = pd.read_csv(funnel_path)
    fh = funnel[funnel["source"] == "HandHQ"].pivot_table(index="stake", columns="outcome",
                                                          values="count", aggfunc="sum").fillna(0)
    summary["hands_total"] = int(fh["hands"].sum())
    desc = pd.DataFrame({
        "hands": fh["hands"],
        "river_bets": hum.groupby("stake").size(),
        "fold_rate": hum.groupby("stake")["fold"].mean(),
        "calls_with_outcome": calls.groupby("stake").size(),
        "players": hum.groupby("stake")["opp_id"].nunique(),
    }).reindex(STAKES)
    desc.to_csv(os.path.join(RES, "table_data_by_stake.csv"))

    # 1) Rates by bet size.
    fold_bins = by_bin(hum, "fold", "alpha", "opp_id")
    calls["win"] = calls["opp_win"].astype(float)
    win_bins = by_bin(calls, "win", "beta", "bet_id")
    # EV in pot units of a pure bluff and of a call, per bin.
    hum["ev_bluff"] = hum["fold"] - (1 - hum["fold"]) * hum["s"]
    calls["ev_call"] = calls["win"] * (1 + 2 * calls["s"]) - calls["s"]
    cut_h = pd.cut(hum["s"], BIN_EDGES, right=False)
    cut_c = pd.cut(calls["s"], BIN_EDGES, right=False)
    fold_bins["ev_bluff"] = hum.groupby(cut_h, observed=True)["ev_bluff"].mean().to_numpy()
    win_bins["ev_call"] = calls.groupby(cut_c, observed=True)["ev_call"].mean().to_numpy()

    # 2) By stake, and the trend across stakes.
    fold_stake = by_stake(hum, "fold", "alpha", "opp_id")
    win_stake = by_stake(calls, "win", "beta", "bet_id")
    summary["trend_fold"] = stake_trend(hum, "fold", "alpha", "opp_id")
    summary["trend_win"] = stake_trend(calls, "win", "beta", "bet_id")

    # By the deciding player's volume (river decisions in the data), a common proxy for regulars.
    vol = hum.groupby("opp_id").size()
    hum["volume"] = pd.cut(hum["opp_id"].map(vol), VOLUME_EDGES, labels=VOLUME_LABELS, right=False)
    calls["volume"] = pd.cut(calls["opp_id"].map(vol), VOLUME_EDGES, labels=VOLUME_LABELS, right=False)
    vrows = []
    for label in VOLUME_LABELS:
        g, c = hum[hum["volume"] == label], calls[calls["volume"] == label]
        df_gap, _, _ = cluster_mean_test(g["fold"] - g["alpha"], g["opp_id"])
        dw_gap, _, _ = cluster_mean_test(c["win"] - c["beta"], c["opp_id"])
        flo, fhi = cluster_boot_ci((g["fold"] - g["alpha"]).to_numpy(), g["opp_id"])
        wlo, whi = cluster_boot_ci((c["win"] - c["beta"]).to_numpy(), c["opp_id"])
        vrows.append({"volume": label, "players": g["opp_id"].nunique(), "n": len(g), "calls": len(c),
                      "fold_gap": df_gap, "fold_lo": flo, "fold_hi": fhi,
                      "win_gap": dw_gap, "win_lo": wlo, "win_hi": whi})
    vol_table = pd.DataFrame(vrows)
    vol_table.to_csv(os.path.join(RES, "table_gap_by_volume.csv"), index=False)
    vlog = pd.DataFrame({"d": hum["fold"] - hum["alpha"], "lv": np.log10(hum["opp_id"].map(vol))})
    vfit = smf.ols("d ~ lv", data=vlog).fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(hum["opp_id"])[0]})
    summary["volume_trend_fold"] = {"slope": vfit.params["lv"], "se": vfit.bse["lv"], "p": vfit.pvalues["lv"]}

    # By site.
    site_rows = []
    for site, g in hum.groupby("site"):
        c = calls[calls["site"] == site]
        row = {"site": site, "n": len(g), "fold_gap": cluster_mean_test(g["fold"] - g["alpha"], g["opp_id"])[0],
               "calls": len(c)}
        row["win_gap"] = cluster_mean_test(c["win"] - c["beta"], c["bet_id"])[0] if len(c) else np.nan
        site_rows.append(row)
    pd.DataFrame(site_rows).to_csv(os.path.join(RES, "table_gap_by_site.csv"), index=False)

    # By the betting line: bettor in position, and whether the bettor also bet or raised the turn.
    line_rows = []
    for (ip, aggr), g in hum.groupby(["bettor_ip", "bettor_turn_aggr"]):
        c = calls[(calls["bettor_ip"] == ip) & (calls["bettor_turn_aggr"] == aggr)]
        line_rows.append({"bettor_ip": ip, "bettor_turn_aggr": aggr, "n": len(g), "share": len(g) / len(hum),
                          "fold_rate": g["fold"].mean(), "alpha": g["alpha"].mean(),
                          "fold_gap": cluster_mean_test(g["fold"] - g["alpha"], g["opp_id"])[0],
                          "win_rate": c["win"].mean(), "beta": c["beta"].mean(),
                          "win_gap": cluster_mean_test(c["win"] - c["beta"], c["bet_id"])[0]})
    pd.DataFrame(line_rows).to_csv(os.path.join(RES, "table_gap_by_line.csv"), index=False)

    # Multiple-testing correction over every hypothesis test reported.
    pvals = np.concatenate([fold_bins["p"], win_bins["p"], fold_stake["p"], win_stake["p"],
                            [summary["trend_fold"]["p"], summary["trend_win"]["p"]]])
    rej, q, _, _ = multipletests(pvals, alpha=0.05, method="fdr_bh")
    rej_bonf = multipletests(pvals, alpha=0.05, method="bonferroni")[0]
    sizes = np.cumsum([0, len(fold_bins), len(win_bins), len(fold_stake), len(win_stake)])
    for t, a, b in [(fold_bins, sizes[0], sizes[1]), (win_bins, sizes[1], sizes[2]),
                    (fold_stake, sizes[2], sizes[3]), (win_stake, sizes[3], sizes[4])]:
        t["q_bh"] = q[a:b]
        t["sig_bonf"] = rej_bonf[a:b]
    summary["trend_fold"]["q_bh"], summary["trend_win"]["q_bh"] = q[-2], q[-1]
    summary["n_tests"], summary["n_reject_bh"], summary["n_reject_bonf"] = int(len(pvals)), int(rej.sum()), int(rej_bonf.sum())

    fold_bins.to_csv(os.path.join(RES, "table_fold_by_size.csv"), index=False)
    win_bins.to_csv(os.path.join(RES, "table_win_by_size.csv"), index=False)
    fold_stake.to_csv(os.path.join(RES, "table_fold_by_stake.csv"), index=False)
    win_stake.to_csv(os.path.join(RES, "table_win_by_stake.csv"), index=False)

    # Pooled gaps.
    summary["pooled_fold"] = dict(zip(["gap", "se", "p"], cluster_mean_test(hum["fold"] - hum["alpha"], hum["opp_id"])))
    summary["pooled_win"] = dict(zip(["gap", "se", "p"], cluster_mean_test(calls["win"] - calls["beta"], calls["bet_id"])))
    summary["mean_ev_bluff"], summary["mean_ev_call"] = hum["ev_bluff"].mean(), calls["ev_call"].mean()

    # 3) Logistic regressions with cluster-robust errors.
    hum["log_s"] = np.log(hum["s"])
    calls["log_s"] = np.log(calls["s"])
    lf, _ = logit(hum, "fold ~ log_s + C(stake, levels=STAKES) + bettor_ip + bettor_turn_aggr + C(site)", "opp_id")
    lw, _ = logit(calls[calls["win"] != 0.5], "win ~ log_s + C(stake, levels=STAKES) + bettor_ip + bettor_turn_aggr + C(site)", "bet_id")
    lf.to_csv(os.path.join(RES, "logit_fold.csv"))
    lw.to_csv(os.path.join(RES, "logit_win.csv"))

    # 4) Player-level empirical Bayes.
    per, eb = empirical_bayes(hum)
    summary["empirical_bayes"] = eb
    per.reset_index(drop=True).round(5).to_csv(os.path.join(RES, "eb_players.csv"), index=False)

    # 5) Robustness checks.
    rob = {}
    full = hum[hum["eff_bet"] >= hum["bet"] - 1e-9]
    rob["fold_gap_no_short_stacks"] = cluster_mean_test(full["fold"] - full["alpha"], full["opp_id"])[0]
    no_ipn = hum[hum["site"] != "iPoker"]
    rob["fold_gap_no_ipoker"] = cluster_mean_test(no_ipn["fold"] - no_ipn["alpha"], no_ipn["opp_id"])[0]
    # Rake is known wherever the site recorded winnings.
    rk = calls[calls["rake"].between(0, 1e9)].copy()
    rk["beta_rake"] = rk["s"] / (1 + 2 * rk["s"] - rk["rake"] / rk["pot"])
    rob["calls_with_rake"] = int(len(rk))
    rob["median_rake_share_of_final_pot"] = float((rk["rake"] / (rk["pot"] * (1 + 2 * rk["s"]))).median())
    rob["win_gap_rake_adjusted"] = cluster_mean_test(rk["win"] - rk["beta_rake"], rk["bet_id"])[0]
    rob["win_gap_same_rows_no_rake"] = cluster_mean_test(rk["win"] - rk["beta"], rk["bet_id"])[0]
    summary["robustness"] = rob

    # 6) Pluribus benchmark (Pluribus vs. professionals, 2019).
    pl = raw[(raw["source"] == "Pluribus") & (raw["s"] >= S_MIN) & (raw["s"] <= S_MAX)].copy()
    plr = {}
    # Split by who makes the fold/call decision: Pluribus or one of the professionals.
    for role, mask in [("pluribus_decides", pl["opponent"] == "Pluribus"),
                       ("pros_decide", pl["opponent"] != "Pluribus")]:
        g = pl[mask]
        c = g[(g["response"] == "call") & g["opp_win"].notna()]
        plr[role] = {
            "n": int(len(g)), "fold_rate": g["fold"].mean(), "alpha": g["alpha"].mean(),
            "fold_ci": proportion_confint(g["fold"].sum(), len(g), method="wilson"),
            "calls": int(len(c)), "win_rate": c["opp_win"].astype(float).mean(), "beta": c["beta"].mean(),
            "win_ci": proportion_confint(c["opp_win"].astype(float).sum(), len(c), method="wilson") if len(c) else None,
            "median_s": g["s"].median(),
        }
    summary["pluribus"] = plr

    fig_bet_sizes(hum)
    fig_rates(fold_bins, win_bins)
    fig_stakes(fold_stake, win_stake, vol_table)
    fig_players(per, eb)
    fig_ev(fold_bins, win_bins)

    with open(os.path.join(RES, "summary.json"), "w") as f:
        json.dump(summary, f, indent=2, default=lambda o: o.item() if hasattr(o, "item") else list(o))
    print(json.dumps(summary, indent=1, default=lambda o: o.item() if hasattr(o, "item") else list(o)))
    print(fold_bins.round(4).to_string())
    print(win_bins.round(4).to_string())
    print(fold_stake.round(4).to_string())
    print(win_stake.round(4).to_string())
    print(lf.round(4).to_string())
    print(lw.round(4).to_string())
    print(desc.to_string())
    print(vol_table.round(4).to_string())


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
