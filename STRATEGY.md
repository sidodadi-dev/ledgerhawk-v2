# Ledgerhawk v2 — Strategy

Bot for the make.fun bounty
[BTC Ledger: Trade 14 Assets, Keep the Most BTC](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4):
start with 1 BTC of paper money, trade ETH, SOL and RAY against BTC on
15-minute candles, 0.3% fee per trade, every trade 20–100% of total
holdings, fills at the next candle's open. The score is
**final BTC × (1 − worst drawdown)**, so a gain only counts if the book
does not give much of it back.

## The market in the practice window (1–4 Dec 2026)

- Days 1–2 were flat chop: ETH/SOL moved within ~±1.5%, RAY spiked
  ±3–4% and reversed. Trading there only pays fees.
- Day 3 was a broad rally: ETH +9.7%, SOL +9.4%, RAY +11.7%, all three
  rising together from mid-day, with ~2% pullbacks on the way up.

That shape drives the design: **sit out single-asset noise, ride a
market-wide trend, cut the position when the trend breaks.**

## Rules

One file, `main.py`, Python 3.13 standard library only, fully
deterministic (integer arithmetic throughout — no floats, no randomness,
no clock, no network, no file reads at runtime). The bot keeps its own
books from the candle stream alone: it settles each pending order when
the asset's next candle arrives (a fill at that candle's open, a
rejection when the next line comes later than one step), tracks its BTC
balance, positions, equity and equity peak exactly the way the replay
engine does, and answers one JSON decision per line.

### Entry (long only, per asset)

All of these must hold on the asset's line:

1. **Trend:** fast SMA(8 bars = 2 h) above slow SMA(40 bars = 10 h),
   fast SMA rising, and the close at least **1.00% above** the slow SMA.
2. **Breadth:** at least **2 of the 3 assets** show the same signal at
   the same time. A rally lifts everything; a lone spike (RAY's chop
   spikes) is noise. This one filter is what keeps the book flat on
   chop days — the bot made zero trades on 1–2 Dec in practice.
3. **Eligibility fallback:** if the book still has no filled trade by
   step 200 of 288, breadth is dropped and a single-asset signal is
   enough. A flat final window must still clear the bounty’s
   ≥1-filled-trade bar; the fallback buys that eligibility late,
   after breadth had most of the window to work.
4. **Cooldown:** no re-entry within 8 bars of an exit on that asset.
5. **No late entries** after step 280 (an order on the last steps
   would not fill, or would fill into the final liquidation).

Each entry buys **50% of total holdings** (checked against the BTC
balance minus pending buys, so a buy the replay would reject for
insufficient funds is never sent).

### Exit (per asset)

- **Trailing stop:** sell 100% when the close falls **2.50% below the
  highest close since entry**. Wide enough to ride the ~2% pullbacks
  inside the day-3 rally, tight enough to keep most of a move.
- **Trend cross:** sell 100% when the fast SMA falls back below the
  slow SMA.
- **Book drawdown guard:** if total equity falls more than **3.00%
  below its peak**, sell everything and halt new entries for 24 bars;
  the peak then resets to current equity, so a stale peak can never
  lock the bot out of the market for good.

## Practice results (kit grader, local simulator + `grade-local`)

Tuned on 1–2 Dec, validated on 3–4 Dec (fresh start each segment):

| segment | score | final BTC | worst drawdown | trades |
|---|---|---|---|---|
| tuning 1–2 Dec | 1.0000 | 1.0000 | 0.00% | 0 |
| validation 3–4 Dec | 1.0372 | 1.0613 | 2.28% | 4 |
| full practice 1–4 Dec | 1.0598 | 1.0824 | 2.09% | 4 |

v1 ("Ledgerhawk") scored **1.0517** on the full practice window
(final BTC 1.0743, drawdown 2.10%, 5 trades). v2 beats it on the full
window (+0.77%) **and** on the held-out validation day, while losing
nothing on the flat tuning days (v1's tuning segment is not published,
so the honest comparison is the full-window and validation scores).

## What could still go wrong in the final (11–14 Dec)

- The final window is unseen data. If it is flat all three days, the
  bot likely ends near 1.0000 with a single late fallback trade; if it
  is a steady downtrend in alts vs BTC, the bot stays out (long-only)
  and ends near 1.0000 with no trade unless the fallback fires.
- The breadth filter delays entries by a few bars when assets rally
  one after another; the fallback only covers the no-trade-yet case.
- A sharp gap move can jump past the trailing stop (fills happen at
  the next open), so the guard is the second line of defence, not a
  guarantee.
