[![make.fun competition](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/c/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![make.fun rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/mrsaepudin40/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/rank.svg)](https://make.fun/c/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![make.fun reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/mrsaepudin40/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/reward.svg)](https://make.fun/c/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3](https://img.shields.io/badge/Python-3-blue.svg)](https://www.python.org/)
[![API key not required](https://img.shields.io/badge/API%20key-not%20required-green.svg)](#)

# BTC Ledger — Confirmed-Trend Basket

Entry for make.fun [`u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4`](https://make.fun/c/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4): a bot that starts with 1 BTC of paper money and trades ETH, SOL and RAY against BTC on 15-minute candles, scored on final BTC x (1 - worst drawdown).

What it does: waits for a confirmed multi-candle trend (fast 12-candle EMA above slow 24-candle EMA, 12-candle return above +1.5%), buys 40% of holdings in the strongest qualifying asset, exits 100% on EMA reversal or a 4% trailing stop, and sells everything plus pauses entries for 12 steps if equity falls more than 2% below its peak. No new buys in the final 12 steps. See [STRATEGY.md](STRATEGY.md) for the full reasoning.

`main.py` is Python 3 standard library only — no dependencies, no network, integer math only, deterministic (two runs give byte-identical decisions).

Practice window (1–4 Dec 2026, kit's own engine): score **1.0386 BTC**, final 1.0565 BTC, worst drawdown 1.70%, 8 trades, fees 0.0121 BTC.

To try it on the practice candles yourself, feed it the kit's candle lines (one JSON object per line, `{"asset","t","open","high","low","close","volume"}` with BTC-quoted prices) on stdin; it answers each line with one JSON decision (`hold`, or `buy`/`sell` with a `pct` of 20–100) on stdout.
