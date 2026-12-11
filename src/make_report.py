"""Build the final report (report/report.pdf) from figures/ and results/.

Every number in the text is read from results/, so rerunning analysis.py and
then this script keeps the report in step with the data.

Usage:
    python src/make_report.py
"""

import json
import math
import os

import pandas as pd
from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, CondPageBreak, Frame, FrameBreak, Image,
                                KeepTogether, NextPageTemplate, PageTemplate, Paragraph,
                                Spacer, Table, TableStyle)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIG = os.path.join(ROOT, "figures")
RES = os.path.join(ROOT, "results")
OUT = os.path.join(ROOT, "report", "report.pdf")
REPO = "https://github.com/JZXV587/ece225-poker-river-decisions"

# ----------------------------------------------------------------- fonts & styles

# Times New Roman on Windows; elsewhere fall back to DejaVu Serif, which ships with matplotlib.
FONT_DIR = r"C:\Windows\Fonts"
FONT_FILES = ["times.ttf", "timesbd.ttf", "timesi.ttf", "timesbi.ttf"]
if not os.path.exists(os.path.join(FONT_DIR, FONT_FILES[0])):
    import matplotlib
    FONT_DIR = os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data", "fonts", "ttf")
    FONT_FILES = ["DejaVuSerif.ttf", "DejaVuSerif-Bold.ttf", "DejaVuSerif-Italic.ttf", "DejaVuSerif-BoldItalic.ttf"]
for name, file in zip(["TNR", "TNR-B", "TNR-I", "TNR-BI"], FONT_FILES):
    pdfmetrics.registerFont(TTFont(name, os.path.join(FONT_DIR, file)))
pdfmetrics.registerFontFamily("TNR", normal="TNR", bold="TNR-B", italic="TNR-I", boldItalic="TNR-BI")

BODY = ParagraphStyle("body", fontName="TNR", fontSize=9.6, leading=11.3, alignment=TA_JUSTIFY,
                      firstLineIndent=10, spaceAfter=0)
BODY0 = ParagraphStyle("body0", parent=BODY, firstLineIndent=0)
H1 = ParagraphStyle("h1", fontName="TNR", fontSize=10, leading=12, alignment=TA_CENTER,
                    spaceBefore=7, spaceAfter=3, keepWithNext=1)
H2 = ParagraphStyle("h2", fontName="TNR-I", fontSize=10, leading=12, alignment=TA_LEFT,
                    spaceBefore=4, spaceAfter=1.5, keepWithNext=1)
TITLE = ParagraphStyle("title", fontName="TNR", fontSize=19, leading=22, alignment=TA_CENTER, spaceAfter=7)
AUTHOR = ParagraphStyle("author", fontName="TNR", fontSize=10, leading=12.5, alignment=TA_CENTER)
ABSTRACT = ParagraphStyle("abs", fontName="TNR-B", fontSize=8.8, leading=10.4, alignment=TA_JUSTIFY,
                          firstLineIndent=10)
CAPTION = ParagraphStyle("cap", fontName="TNR", fontSize=8, leading=9.4, alignment=TA_JUSTIFY,
                         spaceBefore=2, spaceAfter=6)
TCAPTION = ParagraphStyle("tcap", fontName="TNR", fontSize=8, leading=9.4, alignment=TA_CENTER,
                          spaceBefore=4, spaceAfter=3)
CELL = ParagraphStyle("cell", fontName="TNR", fontSize=7.6, leading=8.8, alignment=TA_CENTER)
EQ = ParagraphStyle("eq", fontName="TNR", fontSize=9.6, leading=12, alignment=TA_CENTER)
REF = ParagraphStyle("ref", fontName="TNR", fontSize=8, leading=9.4, alignment=TA_LEFT,
                     leftIndent=14, firstLineIndent=-14, spaceAfter=1.5)

PAGE_W, PAGE_H = letter
MARGIN_X, MARGIN_TOP, MARGIN_BOTTOM, GUTTER = 0.7 * inch, 0.7 * inch, 0.75 * inch, 0.25 * inch
COL_W = (PAGE_W - 2 * MARGIN_X - GUTTER) / 2
TITLE_H = 1.2 * inch


def P(text, style=BODY):
    return Paragraph(text, style)


def heading(num, text):
    return P(f"{num}. {text.upper()}", H1)


def sub(letter_, text):
    return P(f"{letter_}. {text}", H2)


def figure(path, caption, width=COL_W):
    w, h = PILImage.open(path).size
    img = Image(path, width=width, height=width * h / w)
    return KeepTogether([img, P(caption, CAPTION)])


def equation(expr, number):
    t = Table([[P(expr, EQ), P(f"({number})", EQ)]], colWidths=[COL_W - 0.35 * inch, 0.35 * inch])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 1),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))
    return t


def table(rows, col_widths, header_rows=1):
    data = [[P(str(c), CELL) for c in r] for r in rows]
    t = Table(data, colWidths=col_widths, repeatRows=header_rows)
    t.setStyle(TableStyle([
        ("LINEABOVE", (0, 0), (-1, 0), 0.8, colors.black),
        ("LINEBELOW", (0, header_rows - 1), (-1, header_rows - 1), 0.5, colors.black),
        ("LINEBELOW", (0, -1), (-1, -1), 0.8, colors.black),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 1.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.2),
        ("LEFTPADDING", (0, 0), (-1, -1), 1.5), ("RIGHTPADDING", (0, 0), (-1, -1), 1.5),
    ]))
    return t


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("TNR", 8.5)
    canvas.drawCentredString(PAGE_W / 2, 0.42 * inch, str(doc.page))
    canvas.restoreState()


# ----------------------------------------------------------------- number formatting

def pct(x, d=1):
    return f"{100 * x:.{d}f}%"


def pp(x, d=1):
    """A probability difference in percentage points."""
    return f"{100 * x:+.{d}f} pp"


def n(x):
    return f"{int(round(x)):,}"


def pval(p):
    if p < 1e-300:
        return "p &lt; 10<super>-300</super>"
    if p < 1e-4:
        exp = int(f"{p:.0e}".split("e")[1])
        return f"p &lt; 10<super>{exp + 1}</super>"
    return f"p = {p:.3f}" if p >= 0.001 else f"p = {p:.1e}"


# ----------------------------------------------------------------- content

def build():
    S = json.load(open(os.path.join(RES, "summary.json")))
    fb = pd.read_csv(os.path.join(RES, "table_fold_by_size.csv"))
    wb = pd.read_csv(os.path.join(RES, "table_win_by_size.csv"))
    fs = pd.read_csv(os.path.join(RES, "table_fold_by_stake.csv"))
    ws = pd.read_csv(os.path.join(RES, "table_win_by_stake.csv"))
    vt = pd.read_csv(os.path.join(RES, "table_gap_by_volume.csv"))
    ds = pd.read_csv(os.path.join(RES, "table_data_by_stake.csv"))
    lf = pd.read_csv(os.path.join(RES, "logit_fold.csv"), index_col=0)
    lw = pd.read_csv(os.path.join(RES, "logit_win.csv"), index_col=0)
    eb, rob, pl = S["empirical_bayes"], S["robustness"], S["pluribus"]
    resp = S["response_share"]

    over = wb.iloc[-1]
    small = fb.iloc[0]
    fold_gap_lo, fold_gap_hi = fb["gap"].min(), fb["gap"].max()
    win_lo_row, win_hi_row = wb["rate"].min(), wb["rate"].max()
    pros, plu = pl["pros_decide"], pl["pluribus_decides"]
    tf, tw, tv = S["trend_fold"], S["trend_win"], S["volume_trend_fold"]
    agree = S["evaluator_agree"] / S["evaluator_checked"]
    caller_win_all = (wb["rate"] * wb["n"]).sum() / wb["n"].sum()
    st = pd.read_csv(os.path.join(RES, "table_gap_by_site.csv"))

    def n_needed(p0, p1, z_a=1.645, z_b=0.8416):
        """Sample size for a one-sided binomial test of p0 against p1 > p0."""
        return ((z_a * math.sqrt(p0 * (1 - p0)) + z_b * math.sqrt(p1 * (1 - p1))) / (p1 - p0)) ** 2

    n_typ = n_needed(eb["alpha_mean"], eb["prior_mean"])
    n_5pp = n_needed(eb["alpha_mean"], eb["alpha_mean"] + 0.05)
    ebp = pd.read_csv(os.path.join(RES, "eb_players.csv"))
    n_players_5pp = int((ebp["n"] >= n_5pp).sum())
    n_dis = S["evaluator_checked"] - S["evaluator_agree"]

    story = []

    # ---- title block (full width)
    story += [
        P("Do Poker Players Defend Enough? River Decisions vs.<br/>Game-Theoretic Break-Even Rates", TITLE),
        P("Zixiang Jin (PID 200479284) &#183; Department of Electrical and Computer Engineering, "
          "University of California San Diego", AUTHOR),
        P(f"ECE 225 Final Project &#183; Code and data: <font color='#1a56b0'>{REPO}</font>", AUTHOR),
        FrameBreak(),
        NextPageTemplate("later"),
    ]

    # ---- abstract
    story += [P(
        "<i>Abstract</i>&#8212;When a poker player bets <i>s</i> times the pot on the final betting round, "
        "pot odds give two exact benchmarks: a pure bluff breaks even if the opponent folds a fraction "
        "<i>s</i>/(1+<i>s</i>) of the time, and a call breaks even if the caller wins a fraction "
        "<i>s</i>/(1+2<i>s</i>) of the time. Both hold in a game-theoretic equilibrium. I replay "
        f"{n(S['hands_total'])} anonymized online no-limit hold'em hands (six sites, 2009, stakes 25NL to 1000NL), "
        f"extract {n(S['river_bets_kept'])} heads-up river bets and test the opponents' responses against these "
        "benchmarks with cluster-robust tests, a cluster bootstrap, false-discovery-rate control, logistic "
        "regression and an empirical-Bayes model of individual players. Players fold "
        f"{pp(S['pooled_fold']['gap'])} more often than the bluff break-even rate, at every bet size and stake, "
        f"so a pure bluff earns {S['mean_ev_bluff']:.2f} pots on average; yet when they do call they win "
        f"{pp(S['pooled_win']['gap'])} more often than needed. Contrary to the hypothesis that stronger "
        "players are closer to equilibrium, the gaps do not shrink at higher stakes and grow with player "
        f"volume. Under empirical-Bayes shrinkage, {pct(eb['share_overfold_95'])} of regular players are "
        "credibly over-folders. Professionals playing the Pluribus AI show the same gap, while Pluribus "
        "itself folds much closer to the benchmark.", ABSTRACT)]
    story += [Spacer(1, 3), P("<b><i>Index Terms</i>&#8212;hypothesis testing, cluster bootstrap, multiple testing, "
                              "logistic regression, empirical Bayes, game theory, poker.</b>", ABSTRACT)]

    # ---- I. introduction
    story += [heading("I", "Introduction")]
    story += [P(
        "Poker is a natural laboratory for decisions under uncertainty: outcomes are random, information is "
        "hidden, and every choice has a monetary value. The river, the last of four betting rounds, is "
        "especially clean. No cards remain to be dealt, so a player facing a bet only has to decide whether "
        "the chance of holding the better hand, or of the opponent folding, justifies the price. Elementary "
        "probability then gives exact break-even rates that depend only on the bet size, and game theory says "
        "that in equilibrium both players are made indifferent at exactly those rates [4]. This makes it "
        "possible to ask a sharp statistical question of a very large real data set: <i>do human players fold "
        "and call as often as the benchmarks require, and are better or more experienced players closer to them?</i>")]
    story += [P(
        "The question matters beyond games. Systematic over- or under-reaction to a costly signal (a large "
        "bet) is a familiar pattern in human risk taking, and poker provides millions of repeated, "
        "precisely recorded instances. It also matters to players: any persistent gap is exploitable. "
        "This report (i) builds a reproducible pipeline that replays every hand action by action, "
        "(ii) tests the observed fold and calling-win rates against the benchmarks at each bet size and "
        "stake with inference that accounts for repeated decisions by the same player, (iii) models "
        "player-to-player variation with an empirical-Bayes beta-binomial model, and (iv) compares human "
        "decisions with those of the superhuman Pluribus AI [3].")]
    story += [P(
        "<b>Related work.</b> Game-theoretic poker has advanced from the solution of heads-up limit hold'em "
        "[10] to agents that beat professionals at no-limit hold'em, heads-up [11] and six-handed [3], so "
        "equilibrium play is no longer hypothetical. Empirical work on human players has mostly asked whether "
        "poker is a game of skill, by comparing the results of players with different track records [12]. "
        "Far less is known about which specific decisions humans get wrong at scale; the open PHH data set "
        "[1], [2] makes such a decision-level analysis possible.")]

    # ---- II. data
    story += [heading("II", "Data and Preprocessing")]
    story += [P(
        "<b>Source.</b> The data are the HandHQ and Pluribus portions of <i>A Dataset of Poker Hand Histories</i> "
        "[1], stored in the open PHH format [2]. HandHQ contains "
        f"{n(S['hands_total'])} hands played from July 1 to 23, 2009 on six online sites (PokerStars, PartyPoker, "
        "iPoker, Full Tilt, Ongame, Absolute) at seven stake levels, from 25NL ($0.10/$0.25 blinds) to 1000NL "
        "($5/$10). Each hand lists the starting stacks, blinds, every action with its amount, the board, any "
        "cards shown at showdown, the amount each player won and a hashed player name that is consistent "
        "within a site. The 1.9 GB archive was verified against its published checksum.", BODY0)]
    story += [P(
        "<b>Replaying hands.</b> A custom parser replays each hand, tracking every player's stack, total "
        "contribution and current-street contribution. A hand enters the study if exactly two players reach "
        "the river with chips behind and one of them bets. For the first river bet it records the pot before "
        "the bet <i>P</i>, the <i>effective</i> bet (capped by the opponent's remaining stack, since that is all "
        "the opponent can lose) and hence <i>s</i> = bet/<i>P</i>; the opponent's response (fold, call or raise); "
        "position; and whether the bettor was also the last aggressor on the turn. The analysis keeps "
        f"0.1 &#8804; <i>s</i> &#8804; 3, which retains {pct(S['share_kept'])} of the "
        f"{n(S['river_bets_all'])} heads-up river bets. Opponents folded {pct(resp['fold'])}, called "
        f"{pct(resp['call'])} and raised {pct(resp['raise'])} of them.")]
    story += [P(
        "<b>Who won a called bet.</b> When both hands are shown, a seven-card hand evaluator written for this "
        "project decides the winner; when one player mucks, the player who showed wins; otherwise the recorded "
        "winnings are used. As a validation, on the "
        f"{n(S['evaluator_checked'])} called bets where both the cards and the winnings are available the "
        f"evaluator agrees with the site in {pct(agree)} of cases; all {n(n_dis)} disagreements are on PartyPoker, "
        f"and {n(S['evaluator_disagree_true_ties'])} of them are genuine split pots that the site recorded with a "
        "single winner. iPoker hides showdown cards and records no winnings for these pots, so its calls count "
        f"as \"not folds\" but are left out of the win-rate analysis, leaving {n(S['calls_with_outcome'])} calls "
        "with a known outcome. Table I summarizes the data.")]

    rows = [["Stake", "Big blind", "Hands", "River bets", "Fold rate", "Calls w/ outcome", "Deciding players"]]
    for _, r in ds.iterrows():
        bb = fs.set_index("stake").loc[r["stake"], "bb"]
        rows.append([r["stake"], f"${bb:g}", f"{r['hands'] / 1e6:.2f}M", n(r["river_bets"]), pct(r["fold_rate"]),
                     n(r["calls_with_outcome"]), n(r["players"])])
    rows.append(["All", "", f"{S['hands_total'] / 1e6:.2f}M", n(S["river_bets_kept"]),
                 pct(resp["fold"]), n(S["calls_with_outcome"]), n(S["players_deciding"])])
    w = COL_W / 7
    story += [KeepTogether([P("TABLE I<br/>HandHQ data by stake level (bets with 0.1 &#8804; <i>s</i> &#8804; 3)", TCAPTION),
                            table(rows, [w * 0.95, w * 0.9, w * 0.95, w * 1.0, w * 0.95, w * 1.1, w * 1.15])]),
              Spacer(1, 4)]

    story += [figure(os.path.join(FIG, "fig1_bet_sizes.png"),
                     "Fig. 1. Distribution of river bet sizes by stake group. Bets cluster at exactly half pot "
                     f"({pct(S['share_half_pot'])} of all bets within 0.48&#8211;0.52) and full pot "
                     f"({pct(S['share_full_pot'])}), most strongly at middle and high stakes; the median is "
                     f"{S['s_median']:.2f} pot.")]

    # ---- III. theory & methods
    story += [heading("III", "Theory and Methods")]
    story += [sub("A", "Break-even rates")]
    story += [P(
        "Let the pot be <i>P</i> and the bet <i>sP</i>. A pure bluff (a hand that cannot win at showdown) "
        "gains <i>P</i> when the opponent folds and loses <i>sP</i> otherwise, so with fold probability "
        "<i>f</i> its expected value is <i>fP</i> &#8722; (1&#8722;<i>f</i>)<i>sP</i>. A call risks <i>sP</i> to win "
        "<i>P</i>+<i>sP</i>, so with win probability <i>w</i> its value is <i>w</i>(1+2<i>s</i>)<i>P</i> &#8722; "
        "<i>sP</i>. Setting both to zero gives", BODY0)]
    story += [equation("&#945;(<i>s</i>) = <i>s</i> / (1 + <i>s</i>),&#160;&#160;&#160;&#160; "
                       "&#946;(<i>s</i>) = <i>s</i> / (1 + 2<i>s</i>).", 1)]
    story += [P(
        "In the classic polarized river game [4], the equilibrium defender folds exactly &#945;(<i>s</i>) "
        "(otherwise every hand could bluff profitably; 1 &#8722; &#945; is the \"minimum defense frequency\"), "
        "and the equilibrium bettor bluffs just often enough that a bluff-catching call wins exactly "
        "&#946;(<i>s</i>). In real hold'em the fold condition remains a bound: folding more than &#945; "
        "makes bluffing with any hand profitable. The calling condition holds exactly only for the "
        "<i>marginal</i> call; calls with strong hands win more. The average win rate of calls above "
        "&#946; therefore measures how profitable calls are, and is read together with the fold rate below.", BODY0)]

    story += [sub("B", "Statistical tests")]
    story += [P(
        "For each decision define the excess <i>d</i> = <i>y</i> &#8722; &#945;(<i>s</i>), where <i>y</i> = 1 "
        "if the opponent folds (and analogously <i>w</i> &#8722; &#946;(<i>s</i>) for calls, with split pots "
        "counted as 1/2). Because <i>s</i> varies within any group, the test is on the mean of <i>d</i> rather "
        "than on a single binomial proportion. Decisions by the same player are not independent, so the mean "
        "is tested with a <b>cluster-robust</b> (sandwich) standard error [6], clustering on the deciding "
        "player for folds and on the bettor for calls (whose bluffing frequency drives the caller's win "
        "rate). Raw rates carry Wilson score intervals [8]. Gaps by stake and by player volume also get a "
        "<b>Poisson cluster bootstrap</b> [9] (1,000 resamples of players). The trend across stakes is the "
        "slope of an OLS regression of <i>d</i> on log<sub>10</sub>(big blind), again with "
        f"clustered errors. All {S['n_tests']} hypothesis tests in the report are corrected together with the "
        "<b>Benjamini&#8211;Hochberg</b> procedure [5] (Bonferroni is also reported).", BODY0)]
    story += [P(
        "<b>Logistic regressions</b> model fold and win probabilities on log <i>s</i>, stake and site "
        "indicators, position, and whether the bettor also bet or raised the turn, with clustered errors. "
        "Finally, an <b>empirical-Bayes</b> beta-binomial model [7] describes individual players: a player "
        "facing <i>n</i> half- to pot-sized bets (0.4 &#8804; <i>s</i> &lt; 0.8) folds <i>k</i> ~ "
        "Bin(<i>n</i>, <i>p</i>) times, where the player's fold probability <i>p</i> ~ Beta(<i>a</i>, <i>b</i>) "
        "across players. The prior is fitted by maximum marginal likelihood, each player's posterior "
        "Beta(<i>a</i>+<i>k</i>, <i>b</i>+<i>n</i>&#8722;<i>k</i>) shrinks noisy rates toward the population, "
        "and the posterior probability that <i>p</i> exceeds the player's average &#945; measures the "
        "evidence that the player over-folds.", BODY0)]

    # ---- IV. results
    story += [heading("IV", "Results")]
    story += [sub("A", "Players fold far too often")]
    story += [P(
        f"Fig. 2(a) and Table II show the fold rate in seven bet-size bins. It exceeds &#945;(<i>s</i>) in "
        f"every bin, by {pp(fold_gap_lo)} to {pp(fold_gap_hi)}; pooled over all bets the excess is "
        f"{pp(S['pooled_fold']['gap'])} (cluster SE {100 * S['pooled_fold']['se']:.2f} pp). Even tiny bets of "
        f"about a fifth of the pot win immediately {pct(small['rate'])} of the time, against a break-even of "
        f"{pct(small['theory'])}. The practical meaning is large: a bettor holding a hand with no showdown "
        f"value gains on average {S['mean_ev_bluff']:.2f} pots by betting instead of checking, and more with "
        "larger bets (Table II).", BODY0)]

    story += [figure(os.path.join(FIG, "fig2_rates_vs_theory.png"),
                     "Fig. 2. Observed rates by bet-size bin (dots, plotted at the bin's mean <i>s</i>) against the "
                     "equilibrium break-even curves (dashed). (a) The fold rate is above &#945;(<i>s</i>) everywhere. "
                     "(b) The win rate of calls is almost flat at about 0.38&#8211;0.40 and falls below "
                     "&#946;(<i>s</i>) only for overbets. 95% Wilson intervals are narrower than the markers.")]

    def r3(x):
        return f"{x:.3f}".replace("0.", ".", 1)

    def s3(x):
        return f"{x:+.3f}".replace("0.", ".", 1).replace("-", "&#8722;")

    rows = [["", "Opponent folds", "", "", "", "Caller wins", "", "", ""],
            ["<i>s</i>", "Rate", "&#945;", "Excess", "EV", "Rate", "&#946;", "Excess", "EV"]]
    for (_, a), (_, b) in zip(fb.iterrows(), wb.iterrows()):
        lo, hi = (float(x) for x in a["bin"].split("-"))
        rows.append([f"{lo:g}&#8211;{hi:g}", r3(a["rate"]), r3(a["theory"]), s3(a["gap"]), s3(a["ev_bluff"]),
                     r3(b["rate"]), r3(b["theory"]), s3(b["gap"]), s3(b["ev_call"])])
    w = COL_W / 9
    t2 = table(rows, [w * 1.2] + [w * 0.975] * 8, header_rows=2)
    t2.setStyle(TableStyle([("SPAN", (1, 0), (4, 0)), ("SPAN", (5, 0), (8, 0)),
                            ("LINEBELOW", (1, 0), (4, 0), 0.4, colors.black),
                            ("LINEBELOW", (5, 0), (8, 0), 0.4, colors.black)]))
    story += [KeepTogether([
        P("TABLE II<br/>Rates by bet size <i>s</i>. Excess = observed &#8722; break-even; EV in pots per pure "
          "bluff or per call. Every excess is significant after BH and Bonferroni correction.", TCAPTION),
        t2]), Spacer(1, 4)]

    story += [sub("B", "Calls are profitable except against overbets")]
    story += [P(
        f"Fig. 2(b) shows a striking pattern: callers win {win_lo_row:.2f}&#8211;{win_hi_row:.2f} of the time "
        "regardless of the bet size, while the required rate rises from 0.14 to 0.39. Calls are therefore "
        f"profitable on average ({S['mean_ev_call']:+.2f} pots per call), most of all against small bets; "
        f"only against overbets (<i>s</i> &gt; 1.5) do callers win less than needed ({pp(over['gap'])}, "
        f"{pval(over['p'])}). Combined with Section IV-A this points to one consistent behavior: players call "
        "only with hands that are clearly good enough and fold too many of the marginal hands that the "
        "benchmark says should continue. The flat win rate also suggests that callers tighten their "
        "calling range as bets grow, but not by enough to keep up with the price of overbets.", BODY0)]

    story += [sub("C", "Stakes and experience do not close the gap")]
    story += [P(
        "The project's original hypothesis was that higher-stakes players would be closer to equilibrium. "
        "Fig. 3(a) rejects it: the fold excess is between "
        f"{pp(fs['gap'].min())} and {pp(fs['gap'].max())} at every stake, and the regression slope per tenfold "
        f"increase in stakes is {100 * tf['slope']:+.2f} pp ({pval(tf['p'])}). The calling-win excess is "
        f"equally flat ({100 * tw['slope']:+.2f} pp per tenfold, {pval(tw['p'])}, BH q = {tw['q_bh']:.3f}). "
        "Raw fold rates do rise with stakes (Table I), but only because higher-stakes bets are larger. "
        f"Sites differ little as well: the fold excess ranges from {pp(st['fold_gap'].min())} "
        f"({st.loc[st['fold_gap'].idxmin(), 'site']}) to {pp(st['fold_gap'].max())} "
        f"({st.loc[st['fold_gap'].idxmax(), 'site']}).", BODY0)]
    story += [P(
        "Fig. 3(b) groups decisions by how many river decisions the deciding player has in the data, a "
        "common proxy for regular players. The excess <i>grows</i> with volume, from "
        f"{pp(vt.iloc[0]['fold_gap'])} for players seen fewer than ten times to {pp(vt.iloc[-1]['fold_gap'])} "
        f"for the {n(vt.iloc[-1]['players'])} players with 200 or more decisions "
        f"({100 * tv['slope']:+.1f} pp per tenfold volume, {pval(tv['p'])}), and their calls win more often too. "
        "Regulars are more selective, not more balanced: their tight defence makes each call more profitable "
        "but leaves them more exposed to bluffs.")]

    story += [figure(os.path.join(FIG, "fig3_gap_by_stake.png"),
                     "Fig. 3. Excess of the fold rate over &#945;(<i>s</i>) and of the calling-win rate over &#946;(<i>s</i>) "
                     "(a) by stake and (b) by the deciding player's number of river decisions in the data. Bars are "
                     "95% Poisson cluster-bootstrap intervals over players (mostly narrower than the markers).")]

    story += [sub("D", "What else predicts a fold")]
    lr = [("log <i>s</i> (bet size)", "log_s"), ("Bettor in position", "bettor_ip"),
          ("Bettor also bet the turn", "bettor_turn_aggr"), ("1000NL vs. 25NL", "C(stake, levels=STAKES)[T.1000NL]")]
    rows = [["Predictor", "Fold: odds ratio (95% CI)", "Caller wins: odds ratio (95% CI)"]]
    for label, key in lr:
        rows.append([label, f"{lf.loc[key, 'or']:.2f} ({lf.loc[key, 'or_lo']:.2f}&#8211;{lf.loc[key, 'or_hi']:.2f})",
                     f"{lw.loc[key, 'or']:.2f} ({lw.loc[key, 'or_lo']:.2f}&#8211;{lw.loc[key, 'or_hi']:.2f})"])
    story += [P(
        "Table III reports odds ratios from the two logistic regressions (site and the remaining stake "
        "indicators are also included). A bettor in position (acting last, so the opponent checked first) "
        f"gets {100 * (lf.loc['bettor_ip', 'or'] - 1):.0f}% higher odds of a fold, and calls against an "
        f"in-position bettor win less often (odds ratio {lw.loc['bettor_ip', 'or']:.2f}): checking first "
        "signals weakness and the bettor exploits it. When the bettor also bet the turn, the opponent has "
        f"already called once with a stronger range and folds less (odds ratio {lf.loc['bettor_turn_aggr', 'or']:.2f}). "
        "Holding bet size and situation fixed, high-stakes players fold slightly less and win their calls "
        "slightly more often, but by far less than the overall gap.", BODY0)]
    w = COL_W
    story += [KeepTogether([P("TABLE III<br/>Logistic regressions with player-clustered errors", TCAPTION),
                            table(rows, [w * 0.36, w * 0.32, w * 0.32])]), Spacer(1, 4)]

    ln = pd.read_csv(os.path.join(RES, "table_gap_by_line.csv"))
    rows = [["Bettor", "Turn", "Share", "Fold rate", "Fold excess", "Win rate", "Win excess"]]
    for _, r in ln.sort_values(["bettor_ip", "bettor_turn_aggr"], ascending=False).iterrows():
        rows.append(["IP" if r["bettor_ip"] else "OOP",
                     "Bet/raise" if r["bettor_turn_aggr"] else "Check/call",
                     pct(r["share"], 0), f"{r['fold_rate']:.3f}", pp(r["fold_gap"]), f"{r['win_rate']:.3f}",
                     pp(r["win_gap"])])
    ip_lead = ln[(ln["bettor_ip"] == 1) & (ln["bettor_turn_aggr"] == 0)].iloc[0]
    oop_barrel = ln[(ln["bettor_ip"] == 0) & (ln["bettor_turn_aggr"] == 1)].iloc[0]
    ip = ln[ln["bettor_ip"] == 1]
    oop = ln[ln["bettor_ip"] == 0]
    story += [P(
        "Table IV splits the bets by betting line. The fold excess is positive in all four lines, largest "
        f"({pp(ip_lead['fold_gap'])}) when an in-position bettor bets after the turn was checked through and "
        f"smallest ({pp(oop_barrel['fold_gap'])}) when an out-of-position player bets the river after also "
        "betting the turn. Players fold more against in-position bettors, and those bettors' called hands "
        f"do hold up better: the calling excess is {pp(ip['win_gap'].min())} to {pp(ip['win_gap'].max())} "
        f"against them versus {pp(oop['win_gap'].min())} to {pp(oop['win_gap'].max())} out of position. "
        "Players therefore adjust in the right direction, but in no line by enough to bring folding "
        "down to &#945;.")]
    w = COL_W / 7
    story += [KeepTogether([P("TABLE IV<br/>Gaps by betting line: bettor in position (IP) or out of position "
                              "(OOP), and the bettor's last turn action", TCAPTION),
                            table(rows, [w * 0.7, w * 1.15, w * 0.8, w * 0.95, w * 1.15, w * 0.95, w * 1.15])]),
              Spacer(1, 4)]

    story += [sub("E", "Individual players: almost everyone over-folds")]
    story += [P(
        f"Population averages could hide a mix of over- and under-folders. Among the {n(eb['players'])} players "
        f"with at least 20 decisions against 0.4&#8211;0.8 pot bets ({n(eb['decisions'])} decisions, median "
        f"{eb['median_n']:.0f} per player), the fitted prior has mean {eb['prior_mean']:.3f} and standard "
        f"deviation {eb['prior_sd']:.3f}, far above the average break-even of {eb['alpha_mean']:.3f}. Shrinkage "
        f"cuts the spread of player estimates from {eb['raw_sd']:.3f} (raw) to {eb['post_sd']:.3f} (Fig. 4), "
        "showing that about half of the raw variation is binomial noise. After shrinkage, "
        f"{pct(eb['share_overfold_95'])} of players have posterior probability above 0.95 of folding more "
        f"than their break-even rate, and only {pct(eb['share_underfold_95'], 2)} have strong evidence of "
        "folding less. Over-folding is a near-universal habit, not the behavior of a few players.", BODY0)]
    story += [P(
        "Shrinkage matters because individual samples are small. A one-sided binomial test at level 0.05 "
        f"with 80% power to show that a player folding at the population rate {eb['prior_mean']:.2f} exceeds "
        f"the break-even {eb['alpha_mean']:.2f} needs about {n(n_typ)} decisions; to detect a 5 pp excess it "
        f"needs about {n(n_5pp)}, more than all but the {n(n_players_5pp)} busiest players have. Judging an "
        "opponent from a few dozen hands is therefore unreliable on its own, while borrowing strength from "
        "the population, as the beta-binomial prior does, gives usable estimates for everyone.")]
    story += [figure(os.path.join(FIG, "fig4_player_fold_rates.png"),
                     "Fig. 4. Player-level fold rates against 0.4&#8211;0.8 pot bets: raw rates (gray) and "
                     "empirical-Bayes posterior means (blue) for players with &#8805; 20 decisions, with the "
                     "average break-even rate &#945; (dashed).")]

    story += [sub("F", "A superhuman benchmark: Pluribus")]
    story += [P(
        "The same pipeline applied to the 10,000 hands of the Pluribus AI against elite professionals "
        "(stakes $50/$100) [3] gives a small but telling comparison. Facing heads-up river bets, the "
        f"professionals folded {pct(pros['fold_rate'])} (95% CI {pct(pros['fold_ci'][0])}&#8211;"
        f"{pct(pros['fold_ci'][1])}, <i>n</i> = {pros['n']}) against a break-even of {pct(pros['alpha'])}: the "
        f"same {pp(pros['fold_rate'] - pros['alpha'], 0)} gap as the 2009 online population. Pluribus folded "
        f"{pct(plu['fold_rate'])} ({pct(plu['fold_ci'][0])}&#8211;{pct(plu['fold_ci'][1])}, <i>n</i> = "
        f"{plu['n']}) against {pct(plu['alpha'])}, a gap of only {pp(plu['fold_rate'] - plu['alpha'], 0)}. "
        "With these sample sizes the comparison is suggestive rather than conclusive, but it is consistent "
        "with the gap being a human trait rather than an artifact of the benchmark.", BODY0)]

    story += [sub("G", "Robustness")]
    story += [P(
        f"The fold excess is unchanged when bets that put the opponent all-in for less are dropped "
        f"({pp(rob['fold_gap_no_short_stacks'])}) and when iPoker is excluded ({pp(rob['fold_gap_no_ipoker'])}). "
        f"Online sites took a rake (median {pct(rob['median_rake_share_of_final_pot'])} of the final pot "
        f"in the {n(rob['calls_with_rake'])} called pots where it is recorded). Raising the call break-even to "
        "account for it, &#946;<sub>rake</sub> = <i>s</i>/(1+2<i>s</i>&#8722;<i>R</i>/<i>P</i>), reduces the calling "
        f"excess on those pots from {pp(rob['win_gap_same_rows_no_rake'])} to {pp(rob['win_gap_rake_adjusted'])}, "
        f"so calls stay clearly profitable. Of all {S['n_tests']} tests, {S['n_reject_bh']} reject at a 5% "
        f"false-discovery rate and {S['n_reject_bonf']} under Bonferroni. The only test BH does not reject is "
        "the stake trend of the fold excess; Bonferroni also does not reject the weak stake trend of the "
        "calling excess.", BODY0)]

    # ---- V. discussion
    story += [heading("V", "Discussion and Limitations")]
    story += [P(
        "Could heavy folding be a sensible response to opponents who rarely bluff? The calling data make "
        f"this hard to sustain: bettors lose {pct(caller_win_all)} of the bets that are called, even though "
        "callers have already discarded their weakest hands, so betting ranges clearly contain many hands "
        "that cannot win at showdown. A behavioral explanation, a reluctance to \"pay off\" a large and "
        "costly signal, fits better, and the data show it in every bet size, stake, site and experience "
        "group.", BODY0)]
    story += [P(
        "The results also say how this population should be played. Against a defender who folds more than "
        "&#945;(<i>s</i>), bluffing with every hand that has no showdown value is profitable, and Fig. 5 "
        f"shows the gain rising with size, from {fb.iloc[0]['ev_bluff']:+.2f} pots for small bets to "
        f"{fb.iloc[-1]['ev_bluff']:+.2f} for overbets. Conversely, since calls win well above &#946;(<i>s</i>) "
        "except against overbets, defending wider than the population does is profitable at every common "
        "size. Both prescriptions are exploitative: they beat this population but would be punished by an "
        "equilibrium opponent such as Pluribus.")]
    story += [figure(os.path.join(FIG, "fig5_ev_by_size.png"),
                     "Fig. 5. Average profit, in units of the pot before the bet, of a pure bluff (assuming it wins "
                     "only when the opponent folds) and of a call, by bet size. Equilibrium play would put both "
                     "curves at zero.")]
    story += [P(
        "There are several limitations. (i) The data are observational and come from 2009, before solver-based "
        "training became common; modern players may defend more. (ii) Bettors' cards are never seen when "
        "the opponent folds, so the bluffing frequency itself cannot be measured; the win rate of calls is "
        "conditioned on the caller's choice to call, which is why it is interpreted as the profitability of calls "
        "rather than as an equilibrium test. (iii) The benchmarks are local: they ignore that folding a "
        "hand now may prevent larger losses later in a session, and the equilibrium of the full game is "
        "unknown. (iv) Player ids are hashed per site, so one person on two sites counts as two clusters, "
        "which can only make the clustered standard errors slightly optimistic; with gaps of 100+ standard "
        "errors this does not affect any conclusion. (v) Only the first river bet in heads-up pots is studied.")]

    story += [heading("VI", "Conclusion")]
    story += [P(
        f"Across {S['hands_total'] / 1e6:.1f} million hands, human players defend too little on the river: they fold "
        f"about {100 * S['pooled_fold']['gap']:.0f} percentage points more often than the game-theoretic "
        "break-even rate at every bet size, stake and experience level, while the calls they do make are "
        "profitable except against overbets. The gap does not narrow at higher stakes and is largest among "
        "the most active players, and a superhuman AI facing the same situations folds much closer to the "
        "benchmark. Combining a simple probability argument with cluster-robust inference, multiple-testing "
        "control and empirical-Bayes shrinkage turns a large, messy data set into a clear and well-supported "
        "answer.", BODY0)]

    # ---- references (not counted in the page limit)
    story += [CondPageBreak(1.5 * inch), P("REFERENCES", H1)]
    refs = [
        "J. Kim, \"A Dataset of Poker Hand Histories,\" Zenodo, version of Oct. 26, 2024, "
        "doi:10.5281/zenodo.13997158. CC BY 4.0.",
        "J. Kim, \"Recording and Describing Poker Hands,\" arXiv:2312.11753, 2023.",
        "N. Brown and T. Sandholm, \"Superhuman AI for multiplayer poker,\" <i>Science</i>, vol. 365, "
        "no. 6456, pp. 885&#8211;890, 2019.",
        "B. Chen and J. Ankenman, <i>The Mathematics of Poker</i>. Pittsburgh, PA: ConJelCo, 2006.",
        "Y. Benjamini and Y. Hochberg, \"Controlling the false discovery rate: A practical and powerful "
        "approach to multiple testing,\" <i>J. Roy. Statist. Soc. B</i>, vol. 57, no. 1, pp. 289&#8211;300, 1995.",
        "A. C. Cameron and D. L. Miller, \"A practitioner's guide to cluster-robust inference,\" "
        "<i>J. Human Resources</i>, vol. 50, no. 2, pp. 317&#8211;372, 2015.",
        "B. Efron and C. Morris, \"Stein's estimation rule and its competitors&#8212;An empirical Bayes "
        "approach,\" <i>J. Amer. Statist. Assoc.</i>, vol. 68, no. 341, pp. 117&#8211;130, 1973.",
        "E. B. Wilson, \"Probable inference, the law of succession, and statistical inference,\" "
        "<i>J. Amer. Statist. Assoc.</i>, vol. 22, no. 158, pp. 209&#8211;212, 1927.",
        "J. A. Hanley and B. MacGibbon, \"Creating non-parametric bootstrap samples using Poisson "
        "frequencies,\" <i>Comput. Methods Programs Biomed.</i>, vol. 83, no. 1, pp. 57&#8211;62, 2006.",
        "M. Bowling, N. Burch, M. Johanson, and O. Tammelin, \"Heads-up limit hold'em poker is solved,\" "
        "<i>Science</i>, vol. 347, no. 6218, pp. 145&#8211;149, 2015.",
        "M. Morav&#269;&#237;k <i>et al.</i>, \"DeepStack: Expert-level artificial intelligence in heads-up "
        "no-limit poker,\" <i>Science</i>, vol. 356, no. 6337, pp. 508&#8211;513, 2017.",
        "S. D. Levitt and T. J. Miles, \"The role of skill versus luck in poker: Evidence from the World "
        "Series of Poker,\" <i>J. Sports Economics</i>, vol. 15, no. 1, pp. 31&#8211;44, 2014.",
    ]
    story += [P(f"[{i}] {r}", REF) for i, r in enumerate(refs, 1)]
    story += [Spacer(1, 4), P(
        f"<b>Code.</b> All code, the extracted river-bet table and the results behind every number in this "
        f"report are at <font color='#1a56b0'>{REPO}</font>. Running <i>extract_river.py</i>, "
        "<i>analysis.py</i> and <i>make_report.py</i> reproduces the report from the raw archive.", REF)]
    return story


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    doc = BaseDocTemplate(OUT, pagesize=letter, leftMargin=MARGIN_X, rightMargin=MARGIN_X,
                          topMargin=MARGIN_TOP, bottomMargin=MARGIN_BOTTOM,
                          title="Do Poker Players Defend Enough? River Decisions vs. Game-Theoretic Break-Even Rates",
                          author="Zixiang Jin", subject="ECE 225 final project")
    body_h = PAGE_H - MARGIN_TOP - MARGIN_BOTTOM
    first = [
        Frame(MARGIN_X, PAGE_H - MARGIN_TOP - TITLE_H, PAGE_W - 2 * MARGIN_X, TITLE_H, id="title",
              leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0),
        Frame(MARGIN_X, MARGIN_BOTTOM, COL_W, body_h - TITLE_H, id="c1",
              leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0),
        Frame(MARGIN_X + COL_W + GUTTER, MARGIN_BOTTOM, COL_W, body_h - TITLE_H, id="c2",
              leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0),
    ]
    later = [
        Frame(MARGIN_X, MARGIN_BOTTOM, COL_W, body_h, id="l1",
              leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0),
        Frame(MARGIN_X + COL_W + GUTTER, MARGIN_BOTTOM, COL_W, body_h, id="l2",
              leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0),
    ]
    doc.addPageTemplates([PageTemplate("first", frames=first, onPage=footer),
                          PageTemplate("later", frames=later, onPage=footer)])
    doc.build(build())
    print("wrote", OUT, "pages:", doc.page)


if __name__ == "__main__":
    main()
