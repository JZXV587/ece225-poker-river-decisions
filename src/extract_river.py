"""Extract heads-up river betting decisions from the PHH hand-history archive.

For every hand that reaches the river with exactly two players who both still
have chips, we record the first bet on the river (if any) and how the opponent
responded (fold / call / raise). For called bets we also record who won the pot.

Usage:
    python src/extract_river.py PATH/TO/poker-hand-histories.zip data/river_bets.csv.gz

The archive is the 2024-10-26 version of "A Dataset of Poker Hand Histories"
(Zenodo record 13997158), which contains the HandHQ and Pluribus logs.
"""

import collections
import csv
import gzip
import re
import sys
import time
import zipfile
from multiprocessing import Pool

from evaluator import best_rank

FIELDS = [
    "source", "site", "stake", "bb", "file", "hand", "n_players",
    "pot", "bet", "eff_bet", "s", "bettor", "opponent", "bettor_ip",
    "bettor_turn_aggr", "response", "opp_win", "bettor_win", "winner_source",
    "eval_agrees", "rake", "board", "bettor_cards", "opp_cards",
]

SITE_NAMES = {"ABS": "Absolute", "FTP": "FullTilt", "IPN": "iPoker",
              "ONG": "Ongame", "PS": "PokerStars", "PTY": "PartyPoker"}

QUOTED = re.compile(r"'((?:[^'\\]|\\.)*)'")


def num_list(s):
    return [float(x) for x in s.strip("[]").split(",") if x.strip()]


def str_list(s):
    return QUOTED.findall(s)


def known(cards):
    return len(cards) == 4 and "?" not in cards


def showdown_result(board, bettor_cards, opp_cards):
    """(opp_win, bettor_win) from the shown cards, or None if unknown.

    A player who mucks (shows no cards) concedes to one who shows.
    """
    if known(bettor_cards) and known(opp_cards) and len(board) == 5:
        b = best_rank([bettor_cards[:2], bettor_cards[2:]] + board)
        o = best_rank([opp_cards[:2], opp_cards[2:]] + board)
        return (0.5, 0.5) if b == o else ((1, 0) if o > b else (0, 1))
    if known(bettor_cards) and not known(opp_cards):
        return (0, 1)
    if known(opp_cards) and not known(bettor_cards):
        return (1, 0)
    return None


def analyse_hand(h, source, site, stake, fname):
    """Return a record for the first heads-up river bet, or a reason string."""
    actions = str_list(h.get("actions", "[]"))
    if sum(a.startswith("d db") for a in actions) < 3:
        return "no_river"

    stacks = num_list(h["starting_stacks"])
    n = len(stacks)
    antes = (num_list(h.get("antes", "[]")) + [0.0] * n)[:n]
    blinds = (num_list(h.get("blinds_or_straddles", "[]")) + [0.0] * n)[:n]

    remaining = stacks[:]
    total = [0.0] * n        # chips put in over the whole hand
    street = [0.0] * n       # chips put in on the current street
    folded = [False] * n
    for i in range(n):
        a = min(antes[i], remaining[i]); remaining[i] -= a; total[i] += a
    for i in range(n):
        b = min(blinds[i], remaining[i]); remaining[i] -= b; total[i] += b; street[i] = b

    board, holes = [], {}
    n_boards = 0
    last_aggr = {}            # number of boards dealt -> last player to bet/raise
    river_bet = None          # (bettor, opponent, pot before bet, effective bet, bet)
    response = None

    for a in actions:
        parts = a.split()
        if parts[0] == "d":
            if parts[1] == "db":
                n_boards += 1
                cards = parts[2]
                board += [cards[k:k + 2] for k in range(0, len(cards), 2)]
                street = [0.0] * n
                if n_boards == 3:
                    live = [i for i in range(n) if not folded[i]]
                    if len(live) != 2 or min(remaining[i] for i in live) <= 0:
                        return "river_not_headsup"
            elif parts[1] == "dh" and len(parts) > 3 and known(parts[3]):
                holes[int(parts[2][1:]) - 1] = parts[3]   # hole cards known from the deal (Pluribus)
            continue
        p = int(parts[0][1:]) - 1
        act = parts[1]
        if act == "sm":
            if len(parts) > 2:
                holes[p] = parts[2]
            continue
        if act not in ("f", "cc", "cbr"):
            continue

        if n_boards == 3 and river_bet is not None and response is None and p == river_bet[1]:
            response = {"f": "fold", "cc": "call", "cbr": "raise"}[act]

        if act == "f":
            folded[p] = True
        elif act == "cc":
            add = min(max(street) - street[p], remaining[p])
            remaining[p] -= add; street[p] += add; total[p] += add
        else:  # cbr: bet or raise *to* an amount on this street
            add = min(float(parts[2]) - street[p], remaining[p])
            if n_boards == 3 and river_bet is None:
                live = [i for i in range(n) if not folded[i]]
                opp = live[0] if live[1] == p else live[1]
                # The opponent can only lose what is left in their stack.
                river_bet = (p, opp, sum(total), min(add, remaining[opp]), add)
            remaining[p] -= add; street[p] += add; total[p] += add
            last_aggr[n_boards] = p

    if river_bet is None:
        return "river_checked"
    if response is None:
        return "no_response"

    bettor, opp, pot, eff_bet, bet = river_bet
    if pot <= 0 or eff_bet <= 0:
        return "bad_amounts"

    opp_win = bettor_win = rake = winner_source = eval_agrees = ""
    if response == "call":
        shown = showdown_result(board, holes.get(bettor, ""), holes.get(opp, ""))
        both_shown = known(holes.get(bettor, "")) and known(holes.get(opp, ""))
        result = None
        if "winnings" in h:
            winnings = (num_list(h["winnings"]) + [0.0] * n)[:n]
            # The part of the bet the opponent could not cover is returned to the
            # bettor and is included in the bettor's recorded winnings.
            w_opp, w_bet = winnings[opp], winnings[bettor] - (bet - eff_bet)
            if w_opp > 0 and w_bet > 1e-9:
                result = (0.5, 0.5)                # split pot
            elif w_opp > 0:
                result = (1, 0)
            elif w_bet > 1e-9:
                result = (0, 1)
            if result is not None:
                winner_source = "winnings"
                rake = round(sum(total) - sum(winnings), 4)
                if both_shown:
                    eval_agrees = int(shown == result)
        # When both hands are shown the evaluator settles the pot; some sites record
        # split pots as a single winner in their winnings field.
        if both_shown or (result is None and shown is not None):
            result, winner_source = shown, "showdown"
        if result is None:
            # Keep the call (it still counts as "not a fold"), but its outcome is unknown.
            winner_source = "unknown"
        else:
            opp_win, bettor_win = result

    players = str_list(h.get("players", "[]"))
    name = (lambda i: players[i]) if len(players) == n else (lambda i: f"seat{i + 1}")
    return {
        "source": source, "site": site, "stake": stake, "bb": max(blinds),
        "file": fname, "hand": h.get("hand", ""), "n_players": n,
        "pot": round(pot, 4), "bet": round(bet, 4), "eff_bet": round(eff_bet, 4),
        "s": round(eff_bet / pot, 6),
        "bettor": name(bettor), "opponent": name(opp),
        # Postflop, the lower-numbered live player acts first.
        "bettor_ip": int(bettor > opp),
        "bettor_turn_aggr": int(last_aggr.get(2) == bettor),
        "response": response, "opp_win": opp_win, "bettor_win": bettor_win,
        "winner_source": winner_source, "eval_agrees": eval_agrees, "rake": rake,
        "board": "".join(board), "bettor_cards": holes.get(bettor, ""), "opp_cards": holes.get(opp, ""),
    }


def iter_hands(text):
    """Yield one dict of raw `key = value` strings per hand in a .phh/.phhs file."""
    hand = {}
    for line in text.splitlines():
        if line.startswith("[") and line.rstrip().endswith("]") and " = " not in line:
            if hand:
                yield hand
            hand = {}
            continue
        key, sep, value = line.partition(" = ")
        if sep:
            hand[key.strip()] = value.strip()
    if hand:
        yield hand


def describe(member):
    """Source, site and stake label for one archive member."""
    parts = member.split("/")
    if parts[1] == "handhq":
        site_code, _, rest = parts[2].partition("-")
        stake = re.search(r"_(\d+)NLH", parts[2]).group(1) + "NL"
        return "HandHQ", SITE_NAMES.get(site_code, site_code), stake
    if parts[1] == "pluribus":
        return "Pluribus", "Pluribus", "10000NL"
    return None


def process_member(args):
    zip_path, member = args
    source, site, stake = describe(member)
    counts = collections.Counter()
    rows = []
    with zipfile.ZipFile(zip_path) as z:
        text = z.read(member).decode("utf-8", "replace")
    for h in iter_hands(text):
        counts["hands"] += 1
        if h.get("variant", "").strip("'") != "NT":
            counts["not_nlhe"] += 1
            continue
        try:
            res = analyse_hand(h, source, site, stake, member.rsplit("/", 1)[-1])
        except (KeyError, ValueError, IndexError):
            counts["parse_error"] += 1
            continue
        if isinstance(res, str):
            counts[res] += 1
        else:
            counts["river_bet_" + res["response"]] += 1
            rows.append(res)
    return source, site, stake, counts, rows


def main(zip_path, out_path):
    with zipfile.ZipFile(zip_path) as z:
        members = [m for m in z.namelist()
                   if (m.endswith(".phhs") or m.endswith(".phh"))
                   and m.split("/")[1] in ("handhq", "pluribus")]
    print(f"{len(members)} files", flush=True)

    funnel = collections.Counter()
    start = time.time()
    with gzip.open(out_path, "wt", newline="", encoding="utf-8") as f, Pool() as pool:
        writer = csv.DictWriter(f, FIELDS)
        writer.writeheader()
        jobs = [(zip_path, m) for m in members]
        for k, (source, site, stake, counts, rows) in enumerate(
                pool.imap_unordered(process_member, jobs, chunksize=4), 1):
            for key, v in counts.items():
                funnel[(source, site, stake, key)] += v
            writer.writerows(rows)
            if k % 1000 == 0:
                print(f"{k}/{len(members)} files, {time.time() - start:.0f}s", flush=True)

    funnel_path = out_path.replace(".csv.gz", "_funnel.csv")
    with open(funnel_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["source", "site", "stake", "outcome", "count"])
        for (source, site, stake, key), v in sorted(funnel.items()):
            w.writerow([source, site, stake, key, v])
    print(f"done in {time.time() - start:.0f}s; wrote {out_path} and {funnel_path}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
