"""Shrink the extracted river-bet table so it can live in the repository.

Drops columns the analysis does not use and replaces the hashed HandHQ player
names with integer ids (unique within each site). Pluribus player names are kept.

Usage:
    python src/make_compact.py D:/path/river_bets.csv.gz data/river_bets.csv.gz
"""

import sys

import pandas as pd

KEEP = ["source", "site", "stake", "bb", "pot", "bet", "eff_bet", "s", "bettor", "opponent",
        "bettor_ip", "bettor_turn_aggr", "response", "opp_win", "winner_source", "eval_agrees", "rake"]


def main(src, dst):
    df = pd.read_csv(src, dtype={"bettor": str, "opponent": str}, usecols=KEEP)[KEEP]
    hh = df["source"] == "HandHQ"
    for site, idx in df[hh].groupby("site").groups.items():
        names = pd.concat([df.loc[idx, "bettor"], df.loc[idx, "opponent"]])
        codes = {n: i for i, n in enumerate(pd.unique(names))}
        df.loc[idx, "bettor"] = df.loc[idx, "bettor"].map(codes).astype(str)
        df.loc[idx, "opponent"] = df.loc[idx, "opponent"].map(codes).astype(str)
    df.to_csv(dst, index=False, compression={"method": "gzip", "compresslevel": 9})
    print(f"wrote {len(df):,} rows to {dst}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
