# BTC Ledger V1: confirmed-trend basket with a drawdown guard.
#
# Python 3.13, standard library only. Pure function of the candle history:
# integer math throughout, no randomness, no time, no network, no I/O beyond
# stdin/stdout. One JSON decision per candle line, flushed at once.
#
# Idea: trade rarely, only on a confirmed multi-candle trend, and guard the
# equity curve hard, because score = final BTC x (1 - worst drawdown).
#   * Entry: fast EMA (12 candles) above slow EMA (24 candles) AND the
#     12-candle return above +1.5%, on the single strongest asset only.
#     Buy 40% of total holdings; at most two concurrent positions.
#   * Exit: fast EMA crosses back under slow EMA, or price falls ~4%
#     below the peak since entry (trailing stop). Sell 100%.
#   * Drawdown guard: if modelled equity falls more than 2% below its peak,
#     sell everything and pause new entries for 12 steps; the high-water
#     mark re-bases at the stop-out level so one realized loss cannot bar
#     entries for the rest of the run.
#   * Endgame: no new buys in the final 12 steps.
#   * No scale-in: adding to a position doubled the damage of the
#     choppy-regime entries in offline tests, so each asset is bought once
#     per trend; size comes from holding up to two assets at once.
#
# The bot mirrors the replay rules for its own bookkeeping: an order decided
# on an asset's line fills at the open of that asset's next candle (the next
# step), with a 0.3% fee. A fill is applied when the asset's next line
# arrives at exactly t + 15 minutes; a later line means the order was
# rejected (no candle at the next step) and nothing changed.

import json
import sys

STEP_MS = 15 * 60 * 1000
START_BTC = 1_000_000_000_000  # pBTC
SCALE = 1_000_000  # fixed-point scale for the EMAs

FAST_N = 12
SLOW_N = 24
RET_N = 12
RET_MIN_NUM = 1015  # 12-candle return above +1.5%: close * 1000 > close12 * 1015
RET_MIN_DEN = 1000
BUY_PCT = 40
SELL_PCT = 100
MAX_POSITIONS = 2
STOP_NUM = 950  # trailing stop: sell when close * 1000 < peak * 950
STOP_DEN = 1000
GUARD_NUM = 980  # equity guard: sell all when equity * 1000 < peak * 980
GUARD_DEN = 1000
GUARD_PAUSE_STEPS = 12
NO_BUY_AFTER_STEP = 276  # 288 steps total; no new buys in the final 12
MIN_CLOSES = 25  # let the slow EMA settle before any entry
SCALE_IN = False  # second 40% leg on an extended, profitable trend

HOLD = {"action": "hold"}
ASSETS = ("ETH", "SOL", "RAY")


def ema_update(ema, close, n):
    # alpha = 2 / (n + 1), fixed-point integer math, floor once.
    return (2 * close * SCALE + (n - 1) * ema) // (n + 1)


class View:
    """Per-asset state."""

    __slots__ = ("closes", "ema_fast", "ema_slow", "held", "pending",
                 "peak", "qty", "entry_step", "entry_price")

    def __init__(self):
        self.closes = []
        self.ema_fast = None
        self.ema_slow = None
        self.held = False
        self.pending = None  # (side, t, spend_or_qty)
        self.peak = 0
        self.qty = 0
        self.entry_step = -1
        self.entry_price = 0


views = {a: View() for a in ASSETS}
btc = START_BTC
latest_close = {}
step = -1
last_t = None
peak_equity = START_BTC
pause_until_step = -1
guard_selling = False


def total_holdings():
    e = btc
    for a in ASSETS:
        q = views[a].qty
        if q and a in latest_close:
            e += q * latest_close[a] // 1_000_000_000_000
    return e


def pending_buy_spend():
    s = 0
    for a in ASSETS:
        p = views[a].pending
        if p is not None and p[0] == "buy":
            s += p[2]
    return s


def ret12(view):
    """12-candle return as a (num, den) pair for exact comparison."""
    c = view.closes
    if len(c) <= RET_N:
        return None
    return (c[-1] - c[-1 - RET_N], c[-1 - RET_N])


def confirmed_for(a):
    """True when asset a's own trend is confirmed right now."""
    v = views[a]
    if a not in latest_close:
        return False
    if len(v.closes) <= RET_N or len(v.closes) < MIN_CLOSES:
        return False
    k = latest_close[a]
    return (v.ema_fast > v.ema_slow
            and k * RET_MIN_DEN > v.closes[-1 - RET_N] * RET_MIN_NUM)


def stronger(a, b):
    """True when asset a's 12-candle return beats asset b's (exact integers)."""
    ra = ret12(views[a])
    rb = ret12(views[b])
    if ra is None:
        return False
    if rb is None:
        return True
    return ra[0] * rb[1] > rb[0] * ra[1]


def decide(line):
    global btc, step, last_t, peak_equity, pause_until_step, guard_selling
    try:
        c = json.loads(line)
    except (ValueError, RecursionError):
        return HOLD
    if not isinstance(c, dict):
        return HOLD
    asset = c.get("asset")
    t = c.get("t")
    open_ = c.get("open")
    close = c.get("close")
    if asset not in views or type(t) is not int:
        return HOLD
    if not (isinstance(open_, str) and open_.isascii() and open_.isdigit()
            and isinstance(close, str) and close.isascii() and close.isdigit()):
        return HOLD
    if len(open_) > 20 or len(close) > 20:
        return HOLD
    o = int(open_)
    k = int(close)
    view = views[asset]

    if last_t is None or t != last_t:
        step += 1
        last_t = t

    # Apply the pending order's fill: it filled at this candle's open when
    # this is the very next step; a later line means it was rejected.
    pending = view.pending
    if pending is not None:
        if t == pending[1] + STEP_MS:
            if pending[0] == "buy":
                spend = pending[2]
                qty = (spend * 9970 // 10000) * 1_000_000_000_000 // o
                if qty > 0:
                    btc -= spend
                    view.qty += qty
                    if not view.held:
                        view.held = True
                        view.peak = k
                    elif k > view.peak:
                        view.peak = k
                    view.entry_step = step
                    view.entry_price = o
            else:
                qty = pending[2]
                if qty > 0 and view.qty > 0:
                    qty = min(qty, view.qty)
                    proceeds = (qty * o // 1_000_000_000_000) * 9970 // 10000
                    btc += proceeds
                    view.qty -= qty
                    if view.qty == 0:
                        view.held = False
        view.pending = None

    # Update history and indicators with this candle's close.
    view.closes.append(k)
    if len(view.closes) > SLOW_N + 1:
        view.closes.pop(0)
    if view.ema_fast is None:
        view.ema_fast = k * SCALE
        view.ema_slow = k * SCALE
    else:
        view.ema_fast = ema_update(view.ema_fast, k, FAST_N)
        view.ema_slow = ema_update(view.ema_slow, k, SLOW_N)
    latest_close[asset] = k

    # Equity guard: modelled equity vs its peak (latest closes). Trips once
    # per drawdown episode: while already tripped the pause is not extended,
    # so entries resume after the pause even if equity stays below its peak.
    equity = total_holdings()
    if equity > peak_equity:
        peak_equity = equity
    if equity * GUARD_DEN < peak_equity * GUARD_NUM and not guard_selling:
        guard_selling = True
        pause_until_step = step + GUARD_PAUSE_STEPS
        # Re-base the high-water mark at the stop-out level: the loss is now
        # realized, so a later episode is measured from here, not from the
        # old peak (otherwise one 2% loss would bar entries for the run).
        peak_equity = equity
    if guard_selling and step >= pause_until_step:
        guard_selling = False

    # Exits first: guard sell-all, then reversal / trailing stop.
    if view.held and view.pending is None:
        if guard_selling:
            qty = view.qty
            view.pending = ("sell", t, qty)
            return {"action": "sell", "pct": SELL_PCT}
        if k > view.peak:
            view.peak = k
        if (view.ema_fast < view.ema_slow
                or k * STOP_DEN < view.peak * STOP_NUM):
            qty = view.qty
            view.pending = ("sell", t, qty)
            return {"action": "sell", "pct": SELL_PCT}

    # Entries: confirmed trend on the single strongest asset only.
    confirmed = (len(view.closes) > RET_N
                 and len(view.closes) >= MIN_CLOSES
                 and view.ema_fast > view.ema_slow
                 and k * RET_MIN_DEN > view.closes[-1 - RET_N] * RET_MIN_NUM)
    if (confirmed and view.pending is None and not guard_selling
            and step < NO_BUY_AFTER_STEP and step >= pause_until_step):
        is_strongest = True
        for a in ASSETS:
            # Only a confirmed trend on another asset can outrank this one.
            if a != asset and confirmed_for(a) and stronger(a, asset):
                is_strongest = False
                break
        if is_strongest:
            e = total_holdings()
            spend = e * BUY_PCT // 100
            if spend > 0 and spend <= btc - pending_buy_spend():
                if not view.held:
                    held_count = 0
                    for a in ASSETS:
                        if views[a].held or (views[a].pending is not None
                                             and views[a].pending[0] == "buy"):
                            held_count += 1
                    if held_count < MAX_POSITIONS:
                        view.pending = ("buy", t, spend)
                        return {"action": "buy", "pct": BUY_PCT}
                elif (step - view.entry_step >= 12
                        and k > view.entry_price
                        and SCALE_IN):
                    # Scale in: the trend extended and the position is in
                    # profit. Affordability caps this at one extra leg.
                    view.pending = ("buy", t, spend)
                    return {"action": "buy", "pct": BUY_PCT}
    return HOLD


def main():
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(json.dumps(decide(line), separators=(",", ":")) + "\n")
        out.flush()


main()
