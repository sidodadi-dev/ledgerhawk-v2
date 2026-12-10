# Ledgerhawk v2

[![make.fun](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/sidodadi-dev/ledgerhawk-v2/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/sidodadi-dev/ledgerhawk-v2/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

Trend-following BTC Ledger bot for the make.fun bounty
[BTC Ledger: Trade 14 Assets, Keep the Most BTC](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4).
It starts with 1 BTC of paper money and trades ETH, SOL and RAY against
BTC on 15-minute candles. The score is final BTC × (1 − worst drawdown).

## How it decides

- **Enter** when the fast SMA (8 bars) is above the slow SMA (40 bars),
  rising, and the close is ≥1% above the slow SMA — **and at least 2 of
  the 3 assets signal at once** (breadth filter: a broad rally lifts
  everything, a lone spike is chop noise). Each entry buys 50% of total
  holdings.
- **Exit** on a 2.5% trailing stop below the peak since entry, or when
  the fast SMA crosses back below the slow SMA.
- **Book drawdown guard:** past −3% equity drawdown it sells
  everything and halts entries for 24 bars, then resets.
- **Eligibility fallback:** if no trade has filled by step 200 of 288,
  breadth is dropped so a single-asset signal still secures the
  bounty’s ≥1-filled-trade bar.

Full rules: [STRATEGY.md](STRATEGY.md).

## Practice score (1–4 Dec 2026, kit `grade-local`)

| segment | score | final BTC | worst drawdown | trades |
|---|---|---|---|---|
| tuning 1–2 Dec | 1.0000 | 1.0000 | 0.00% | 0 |
| validation 3–4 Dec | 1.0372 | 1.0613 | 2.28% | 4 |
| full practice | **1.0598** | 1.0824 | 2.09% | 4 |

v1 ("Ledgerhawk") scored 1.0517 on the full practice window; v2 beats
it on the full window and on the held-out validation day, while losing
nothing on the flat tuning days.

## Run it

```sh
python3 -P -s main.py < candles.jsonl
```

One JSON candle line in per line on stdin, one JSON decision out per
line on stdout (`{"action":"hold"}` / `{"action":"buy","pct":N}` /
`{"action":"sell","pct":N}`), then it exits at EOF. Python 3.13
standard library only, one file, fully deterministic.

## License

MIT — see [LICENSE](LICENSE).
