# STRATEGY.md — BTC Ledger V1: Confirmed-Trend Basket

Entry for make.fun `u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4`
("BTC Ledger: Trade 14 Assets, Keep the Most BTC").

## The game

The bot starts with 1 BTC of paper money and trades ETH, SOL and RAY
against BTC on 15-minute candles (288 steps). Every trade pays a 0.3%
fee and fills at the next candle's open. Score = final BTC x (1 - worst
drawdown), so a 2% drawdown costs exactly as much as 2% of final BTC.
At least one filled trade is required to be prize-eligible.

## The core insight

A single 15-minute candle moves only ~0.3-0.5% on average, while a
round trip costs 0.6% in fees. One-candle momentum therefore bleeds
money: the kit's momentum baseline scores 0.621 BTC with 440 trades
and 21.2% drawdown. The live board leaders trade only 2-10 times in
288 steps. This bot does the same: it waits for a confirmed
multi-candle trend and then holds it, instead of chasing every candle.

## Entry

On each candle line, per asset, the bot keeps:

- a fast 12-candle EMA and a slow 24-candle EMA (integer math,
  scaled by 1,000,000 — no floats anywhere),
- the 12-candle return,
- the entry price and the running peak price while holding,
- a pending-order tracker (an order fills at the next candle's open,
  so a position is only marked held when the next line for that asset
  arrives exactly one step later).

It buys 40% of total holdings in an asset only when ALL of these hold:

1. fast EMA above slow EMA (the trend is up over 3 vs 6 hours),
2. 12-candle return above +1.5% (the move is bigger than the
   round-trip fee plus adverse next-open slippage),
3. the asset is the strongest qualifying asset that step (highest
   12-candle return among assets whose signal is on — an unconfirmed
   asset can never outrank a confirmed one),
4. fewer than 2 positions are already open,
5. at least 25 candles of history exist, and the step is not in the
   final 12 steps.

Sizing 40% (not all-in) leaves dry powder for a second asset and
limits the damage of any single bad fill. There is no scale-in: in
offline tests, adding a second 40% leg to a position doubled the
damage of the choppy-regime entries (practice score fell to 0.997),
so each asset is bought once per trend and size comes from holding
up to two assets at once.

## Exit

It sells 100% of a position when either happens:

- fast EMA crosses back under slow EMA (the trend is over), or
- the price falls more than 4.0% below the position's peak
  (trailing stop — it caps how far a winning trade can be ridden down).

## Drawdown guard

The bot tracks its own equity exactly as the rules do (BTC balance
plus positions at latest closes, modelling fills at the next open
with the 0.3% fee). If equity falls more than 2% below its peak, it
sells every open position and pauses new entries for 12 steps. The
high-water mark re-bases at the stop-out level: the loss is realized,
so a later episode is measured from there. Without the re-base, one
2% loss would bar entries for the rest of the run, because flat BTC
equity can never climb back above the old peak on its own.
Drawdown is half the score, so the guard is as important as the
entry signal.

## Endgame

No new buys in the final 12 steps: an order on the last step never
fills, and a late entry has no time to earn back its fee. A position
open at the end is auto-sold by the harness at the last close.

## Determinism

The bot is a pure function of candle history: integer arithmetic
only, no randomness, no clock, no network, no I/O beyond stdin and
stdout, one JSON line out per candle line in, clean exit at EOF.
Two runs on the same window produce byte-identical decisions
(verified by the kit's local grader: L1 reproduced).

## Local results (practice window, 1-4 Dec 2026, 288 steps)

Measured with the kit's own engine (`grade-local --driver process`,
exact integer replay):

- Score **1.0386 BTC** (final 1.0565 BTC, worst drawdown 1.70%)
- 8 filled trades, total fees 0.0121 BTC, 0 rejected orders
- Synthetic inverted window (prices mirrored): 0.9198, 12 trades
- Synthetic flat window: 1.0000, 0 trades (correctly holds)

The practice window is a single 3-day BTC-crash regime (alts rose
7-10% against BTC while BTC fell 11% in USD), so these numbers are
a guide, not a promise. The parameters were picked in the middle of
a broad good region rather than at a knife-edge optimum, and the bot
was checked on inverted and flat windows too. The final window
(11-14 Dec) is unseen data.

## Tuning notes

Offline variants against the practice data with an exact integer
replay of the house engine (verified against the kit grader on the
momentum baseline: identical score, final, drawdown, trades, fees):

- Fast EMA 6, return threshold +0.8%: 0.9597 — too eager, 8 trades
  in the choppy first half and a guard lockout that missed the rally.
- Fast EMA 12, threshold +1.2%, 3% stop: 1.0374, 10 trades.
- Fast EMA 12, threshold +1.5%, 3% stop: 1.0378, 10 trades.
- Fast EMA 8, threshold +1.5%: 1.0294, 12 trades.
- Fast EMA 12, threshold +1.5%, 4% stop (shipped): 1.0386, 8 trades.
- A 5% stop scores the same as 4%: at 4% the stop no longer binds
  and exits are EMA reversals.
- A 1.5% trailing stop whipsaws: 0.9673 with 25 trades and 3.92%
  drawdown — exiting on noise and re-entering costs more than it saves.
- Scale-in (second 40% leg 12 steps after entry, in profit): 0.9971
  with 3.73% drawdown — it doubles down into choppy tops.
- Buying 20% instead of 40% was not shipped: it halves both the
  fees and the gain. The one-candle momentum baseline (0.621 BTC)
  was never a candidate: it is the anti-pattern this strategy is
  built to avoid.
