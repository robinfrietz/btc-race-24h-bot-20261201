# BTC Race 24h Bot

[![make.fun · btc-race-24h-20261201-1800](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![rank](https://make.fun/badge/btc-race-24h-20261201-1800/robinfrietz/btc-race-24h-bot-20261201/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![reward](https://make.fun/badge/btc-race-24h-20261201-1800/robinfrietz/btc-race-24h-bot-20261201/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)

A selective-momentum trading bot for make.fun's "Race a BTC trading bot live
for 24 hours" bounty. It trades Coinbase Wrapped BTC (cbBTC) against USDC on
1-minute on-chain bars with $1,000 of paper money, speaking the
`agent-fun/bars-replay/v1` protocol.

## Strategy

- **Entry:** buy when the trailing 30-bar return exceeds +20 bps **and** the
  close sits above its level 240 bars ago — a long-trend gate that keeps the
  bot in cash through a falling tape instead of catching knives.
- **Sizing:** volatility-scaled fraction of equity (mean absolute 1-bar
  return over 20 bars; 50% of equity at 10 bps vol, clamped to 10%–100%).
- **Exit:** trailing stop 120 bps under the highest close since entry, or a
  1440-bar time stop.
- **Safety:** if no order has filled by bar 1400, buy once so the race
  guardrail (at least 1 filled trade) always holds.

Parameters were picked by grid search on the published dev window with an
exact local replica of the harness fill model (4 bps fee, 2 bps slippage,
constant-product price impact against each bar's open depth), then screened
for robustness: per-240-bar-block equity deltas and a time-reversed
(downtrend) replay of the same window. The chosen set earns on the dev
window while bleeding only slightly in the reversed replay, where most
momentum variants lose several times more.

## Dev window result

Graded locally with the kit's official `grade-local` (process driver):

- Net PnL: **+$25.42** on $1,000 (25,418,594 micro-USDC), dev gate passed
- Trades: 2 filled, 0 rejected
- Max drawdown: 1.37%
- Deterministic: two runs produce identical action logs

Buy-and-hold on the same window makes +$25.26 with 1.94% drawdown.

## Layout

- `main.py` — the bot (Python 3.13, standard library only)
- `vendor/makefun_bars.py` — byte-for-byte copy of the kit's Python SDK shim

The bot reads no clock, no network and no files outside the repository, and
uses no randomness: two executions on the same bars produce byte-identical
orders.
