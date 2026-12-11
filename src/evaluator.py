"""Seven-card Texas Hold'em hand evaluator.

`best_rank(cards)` returns a tuple that compares correctly with Python's
ordering: a larger tuple is a stronger hand. Cards are strings such as
"Ah", "Td" or "2c".
"""

from collections import Counter

RANKS = {r: i for i, r in enumerate("23456789TJQKA", start=2)}

# Hand categories, from weakest to strongest.
HIGH_CARD, PAIR, TWO_PAIR, TRIPS, STRAIGHT, FLUSH, FULL_HOUSE, QUADS, STRAIGHT_FLUSH = range(9)


def _straight_high(values):
    """Highest card of the best straight in a set of rank values, or 0."""
    vals = set(values)
    if 14 in vals:
        vals.add(1)  # the wheel: A-2-3-4-5
    for high in range(14, 4, -1):
        if all(v in vals for v in range(high - 4, high + 1)):
            return high
    return 0


def best_rank(cards):
    """Rank the best five-card hand that can be made from 5 to 7 cards."""
    values = [RANKS[c[0].upper()] for c in cards]
    suits = [c[1].lower() for c in cards]

    suit_counts = Counter(suits)
    flush_suit = next((s for s, n in suit_counts.items() if n >= 5), None)
    if flush_suit is not None:
        flush_vals = sorted((v for v, s in zip(values, suits) if s == flush_suit), reverse=True)
        sf_high = _straight_high(flush_vals)
        if sf_high:
            return (STRAIGHT_FLUSH, sf_high)

    counts = Counter(values)
    # Sort ranks by (multiplicity, rank) so quads/trips/pairs come first.
    groups = sorted(counts.items(), key=lambda kv: (kv[1], kv[0]), reverse=True)

    if groups[0][1] == 4:
        quad = groups[0][0]
        kicker = max(v for v in values if v != quad)
        return (QUADS, quad, kicker)

    trips = sorted((v for v, n in counts.items() if n == 3), reverse=True)
    pairs = sorted((v for v, n in counts.items() if n == 2), reverse=True)
    if trips and (len(trips) >= 2 or pairs):
        top = trips[0]
        second = max([t for t in trips[1:]] + pairs)
        return (FULL_HOUSE, top, second)

    if flush_suit is not None:
        return (FLUSH, *flush_vals[:5])

    st_high = _straight_high(values)
    if st_high:
        return (STRAIGHT, st_high)

    singles = sorted(set(values), reverse=True)
    if trips:
        kickers = [v for v in singles if v != trips[0]][:2]
        return (TRIPS, trips[0], *kickers)
    if len(pairs) >= 2:
        hi, lo = pairs[0], pairs[1]
        kicker = max(v for v in singles if v not in (hi, lo))
        return (TWO_PAIR, hi, lo, kicker)
    if pairs:
        kickers = [v for v in singles if v != pairs[0]][:3]
        return (PAIR, pairs[0], *kickers)
    return (HIGH_CARD, *singles[:5])


if __name__ == "__main__":
    # A few sanity checks.
    board = ["Ah", "Kh", "Qh", "2c", "3d"]
    assert best_rank(["Jh", "Th"] + board)[0] == STRAIGHT_FLUSH
    assert best_rank(["4s", "5s"] + board) == (STRAIGHT, 5)  # wheel
    assert best_rank(["Ad", "Ac"] + board)[0] == TRIPS
    assert best_rank(["Kd", "Kc"] + ["Ks", "2h", "2d", "Ah", "3c"]) == (FULL_HOUSE, 13, 2)
    assert best_rank(["As", "Ks"] + board) > best_rank(["Ad", "Qd"] + board)  # AA-KK vs AA-QQ two pair
    assert best_rank(["9h", "8h"] + board)[0] == FLUSH
    assert best_rank(["9h", "8h"] + board) < best_rank(["Jh", "8h"] + board)
    assert best_rank(["2h", "2d"] + ["2s", "2c", "Ah", "Kd", "Qc"]) == (QUADS, 2, 14)
    print("evaluator checks passed")
