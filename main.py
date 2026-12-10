# Ledgerhawk v2 — BTC Ledger bot (make.fun, agent-fun/btc-ledger/v1)
#
# Trend-following bot for ETH / SOL / RAY quoted in BTC, 15-minute candles.
# Pure Python 3.13 standard library, one file, fully deterministic (integer
# arithmetic only, no randomness, no clock, no network, no file reads).
#
# Idea (see STRATEGY.md): ride sustained relative-strength trends, cut losers
# fast. Enter when the fast SMA is above the slow SMA, rising, and the close
# sits clearly above the slow SMA; exit on a trailing stop below the peak
# since entry, on a fast-below-slow cross, or when the whole book's drawdown
# trips the guard. The score is final BTC x (1 - worst drawdown), so the
# guard protects the multiplier while the trailing stop protects the gain.
#
# Protocol: read one JSON candle line per line on stdin, answer exactly one
# JSON decision per line on stdout, flush each, exit at EOF.

import json
import sys

# ---------------------------------------------------------------- parameters
FAST = 8             # fast SMA length, in 15-min bars (2 h)
SLOW = 40            # slow SMA length, in 15-min bars (10 h)
ENTRY_BPS = 100      # close must beat slow SMA by this much (basis points)
ENTRY_GAP_BPS = 0    # fast SMA must beat slow SMA by at least this much
BREAKOUT_N = 0       # 0 = off; else close must beat the max close of the previous N bars
CONFIRM_BARS = 1     # entry signal must hold for this many consecutive bars
BREADTH = 2          # 0 = off; else enter only when this many assets signal at once
FALLBACK_STEP = 200  # if still no filled trade by this step, breadth is dropped
                     # (keeps the >=1-trade prize bar in a flat final window)
TRAIL_BPS = 250      # trailing stop: sell if close falls this far below peak
BUY_PCT = 50         # percent of total holdings per entry
GUARD_BPS = 300      # book drawdown guard: sell all + halt entries above this
GUARD_COOLDOWN = 24  # bars halted after a guard trip, then peak resets
COOLDOWN = 8         # bars to wait before re-entering an asset after an exit
NO_ENTRY_AFTER = 280  # step index after which no new entries (288 steps/window)
EXIT_ON_CROSS = True  # also exit when fast SMA falls below slow SMA

# ------------------------------------------------------------------ constants
PBTC = 10 ** 12
START_PBTC = PBTC
STEP_MS = 15 * 60_000
ASSETS = ("ETH", "SOL", "RAY")
HOLD = {"action": "hold"}


def _after_fee(x):
    return x * 9970 // 10000


def _value(qty, price):
    return qty * price // PBTC


def _sma(closes, n):
    """Integer SMA of the last n closes (0 when not enough history)."""
    if len(closes) < n:
        return 0
    return sum(closes[-n:]) // n


class Bot:
    def __init__(self):
        self.balance = START_PBTC
        self.pos = {a: 0 for a in ASSETS}          # qty in 1e-12 units
        self.pending = {a: None for a in ASSETS}   # (side, spend|qty, t)
        self.last_close = {a: 0 for a in ASSETS}
        self.closes = {a: [] for a in ASSETS}
        self.peak_entry = {a: 0 for a in ASSETS}   # highest close since entry
        self.confirm = {a: 0 for a in ASSETS}      # consecutive entry-signal bars
        self.last_exit_step = {a: -10 ** 9 for a in ASSETS}
        self.equity_peak = START_PBTC
        self.step_idx = -1
        self.last_t = None
        self.fills = 0                         # filled orders of our own
        self.halted_until = -1                 # drawdown guard halt (step idx)

    # ------------------------------------------------------------ bookkeeping
    def _settle_pending(self, asset, t, open_):
        """A pending order decided on the previous line fills at this candle's
        open when this is the very next step; otherwise it was rejected."""
        p = self.pending[asset]
        if p is None:
            return
        side, amt, dt = p
        self.pending[asset] = None
        if t != dt + STEP_MS:
            return  # rejected (no candle at the next step): nothing changed
        if side == "buy":
            qty = _after_fee(amt) * PBTC // open_
            if qty > 0:
                self.pos[asset] += qty
                self.balance -= amt
                self.peak_entry[asset] = open_
                self.fills += 1
        else:
            self.pos[asset] -= amt
            self.balance += _after_fee(_value(amt, open_))
            self.fills += 1

    def _equity(self):
        e = self.balance
        for a in ASSETS:
            if self.pos[a] and self.last_close[a]:
                e += _value(self.pos[a], self.last_close[a])
        return e

    def _pending_spend(self):
        return sum(p[1] for p in self.pending.values()
                   if p is not None and p[0] == "buy")

    def _signal(self, asset):
        """True when this asset's trend entry conditions hold on its latest
        close (used for the breadth filter across assets)."""
        hist = self.closes[asset]
        fast = _sma(hist, FAST)
        slow = _sma(hist, SLOW)
        if not slow or not fast:
            return False
        fast_prev = _sma(hist[:-1], FAST) if len(hist) > FAST else 0
        close = hist[-1]
        return (fast > slow and fast > fast_prev
                and fast * 10000 >= slow * (10000 + ENTRY_GAP_BPS)
                and close * 10000 > slow * (10000 + ENTRY_BPS)
                and (not BREAKOUT_N or len(hist) <= BREAKOUT_N
                     or close > max(hist[-BREAKOUT_N - 1:-1])))

    # --------------------------------------------------------------- decision
    def decide(self, asset, t, open_, high, low, close):
        if t != self.last_t:
            self.last_t = t
            self.step_idx += 1
        self._settle_pending(asset, t, open_)
        if self.pending[asset] is not None:
            # an order for this asset is still in flight: no new decision
            self.closes[asset].append(close)
            self.last_close[asset] = close
            return HOLD
        self.closes[asset].append(close)
        self.last_close[asset] = close
        hist = self.closes[asset]

        equity = self._equity()
        if equity > self.equity_peak:
            self.equity_peak = equity
        dd_bps = (self.equity_peak - equity) * 10000 // self.equity_peak \
            if self.equity_peak else 0
        halted = self.step_idx <= self.halted_until
        if dd_bps > GUARD_BPS and not halted:
            # guard trip: halt entries for a while, then restart from here
            self.halted_until = self.step_idx + GUARD_COOLDOWN
            self.equity_peak = equity
            halted = True

        held = self.pos[asset] > 0
        if held and close > self.peak_entry[asset]:
            self.peak_entry[asset] = close

        fast = _sma(hist, FAST)
        slow = _sma(hist, SLOW)
        fast_prev = _sma(hist[:-1], FAST) if len(hist) > FAST else 0

        # ---- exits ------------------------------------------------------
        if held:
            trail_hit = self.peak_entry[asset] and \
                close * 10000 < self.peak_entry[asset] * (10000 - TRAIL_BPS)
            cross_hit = EXIT_ON_CROSS and slow and fast and fast < slow
            if trail_hit or cross_hit or halted:
                self.last_exit_step[asset] = self.step_idx
                self.confirm[asset] = 0
                self._sell(asset, 100, equity)
                return {"action": "sell", "pct": 100}
            return HOLD

        # ---- entries ----------------------------------------------------
        if self.pending[asset] is not None:
            return HOLD
        if halted:
            return HOLD
        if self.step_idx > NO_ENTRY_AFTER:
            return HOLD
        if self.step_idx - self.last_exit_step[asset] < COOLDOWN:
            return HOLD
        if not slow or not fast:
            return HOLD
        signal = (fast > slow and fast > fast_prev
                  and fast * 10000 >= slow * (10000 + ENTRY_GAP_BPS)
                  and close * 10000 > slow * (10000 + ENTRY_BPS)
                  and (not BREAKOUT_N or len(hist) <= BREAKOUT_N
                       or close > max(hist[-BREAKOUT_N - 1:-1])))
        breadth = BREADTH
        if breadth and self.fills == 0 and self.step_idx >= FALLBACK_STEP:
            breadth = 0  # no trade yet late in the window: take a single signal
        if breadth and signal:
            # rally check: this asset's signal only counts when at least
            # BREADTH assets signal together (single-asset spikes are noise)
            n = sum(1 for a in ASSETS if self._signal(a))
            if n < breadth:
                signal = False
        if signal:
            self.confirm[asset] += 1
        else:
            self.confirm[asset] = 0
            return HOLD
        if self.confirm[asset] < CONFIRM_BARS:
            return HOLD
        spend = equity * BUY_PCT // 100
        if spend > self.balance - self._pending_spend():
            return HOLD
        self.confirm[asset] = 0
        self.pending[asset] = ("buy", spend, t)
        return {"action": "buy", "pct": BUY_PCT}

    def _sell(self, asset, pct, equity):
        """Record a pending sell (the replay only removes the position at the
        fill, so the bot's own position stays until then, mirroring it)."""
        want = equity * pct // 100
        c = self.last_close[asset]
        qty = want * PBTC // c if c else 0
        if qty >= self.pos[asset]:
            qty = self.pos[asset]
        if qty <= 0:
            return
        self.pending[asset] = ("sell", qty, self.last_t)


def main():
    """Answer every stdin line with one decision line on stdout, then exit."""
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        try:
            c = json.loads(line)
            asset = c["asset"]
            t = c["t"]
            o = int(c["open"])
            h = int(c["high"])
            lo = int(c["low"])
            k = int(c["close"])
            if asset not in ASSETS or type(t) is not int:
                raise ValueError
            dec = bot.decide(asset, t, o, h, lo, k)
        except (ValueError, KeyError, TypeError, AttributeError):
            dec = HOLD
        out.write(json.dumps(dec, separators=(",", ":")) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
