"""Selective momentum bot for make.fun btc-race-24h-20261201-1800.

Trades cbBTC/USDC on 1-minute bars (agent-fun/bars-replay/v1), long only,
at most one position. Strategy:

- Entry: the 30-bar return exceeds +20 bps AND the close sits above its
  level 240 bars ago (long-trend gate), so the bot only buys into an
  established uptrend and stays in cash through a falling tape.
- Size: volatility-scaled fraction of equity (mean absolute 1-bar return
  over 20 bars; 50% at 10 bps vol, clamped to 10%..100%).
- Exit: trailing stop 120 bps under the highest close since entry, or a
  1440-bar time stop.
- Safety: if no order has filled by bar 1400, buy once at min notional
  scale (full available size) so the race guardrail (>= 1 trade) holds.

Deterministic: no clock, no network, no files, no randomness. All
arithmetic is integer; history comes only from the batches received.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

BPS = 10000

RET_BARS = 30
RET_THRESH_BPS = 20
TREND_BARS = 240
VOL_BARS = 20
BASE_FRAC_BPS = 5000
MIN_FRAC_BPS = 1000
MAX_FRAC_BPS = 10000
TRAIL_BPS = 120
TIME_STOP_BARS = 1440
SAFETY_BAR = 1400
MAX_SLIPPAGE_BPS = 10000

closes = []
entry_seq = -1
peak_close = 0
pending_buy = None  # (seq, close) of a buy sent but not yet seen filled
filled_trades = 0


def on_batch(state, batch):
    global entry_seq, peak_close, pending_buy, filled_trades

    for fill in batch.get("fills", []):
        if fill.get("status") == "filled" and not str(fill.get("client_id", "")).startswith("_"):
            filled_trades += 1

    symbol = state.hello["symbols"][0]["symbol"]
    close = state.close(symbol)
    if close is None:
        return []
    closes.append(close)

    if state.warming_up:
        return []

    held = state.positions.get(symbol)
    qty = held.qty if held is not None else 0

    if qty > 0:
        if entry_seq < 0:
            if pending_buy is not None:
                entry_seq = pending_buy[0]
                peak_close = pending_buy[1] if pending_buy[1] > close else close
            else:
                entry_seq = state.seq
                peak_close = close
            pending_buy = None
        elif close > peak_close:
            peak_close = close
        held_bars = state.seq - entry_seq
        trail_hit = peak_close > 0 and close * BPS < peak_close * (BPS - TRAIL_BPS)
        if trail_hit or held_bars >= TIME_STOP_BARS:
            entry_seq = -1
            peak_close = 0
            return [{"side": "sell", "symbol": symbol, "qty": qty,
                     "max_slippage_bps": MAX_SLIPPAGE_BPS}]
        return []

    # Flat. A buy sent last batch that never filled was rejected; forget it.
    if pending_buy is not None and state.seq > pending_buy[0]:
        pending_buy = None

    if len(closes) <= RET_BARS or len(closes) <= TREND_BARS:
        return []

    trend_past = closes[-1 - TREND_BARS]
    trend_ok = (close - trend_past) * BPS // trend_past > 0
    if not trend_ok and not (filled_trades == 0 and state.seq >= SAFETY_BAR):
        return []

    min_notional = int(state.hello["fees"]["min_notional_quote_units"])
    past = closes[-1 - RET_BARS]
    ret_bps = (close - past) * BPS // past

    if ret_bps > RET_THRESH_BPS:
        window = closes[-(VOL_BARS + 1):]
        if len(window) < 3:
            return []
        total = 0
        for i in range(1, len(window)):
            total += abs(window[i] - window[i - 1]) * BPS // window[i - 1]
        vol_bps = total // (len(window) - 1)
        if vol_bps <= 0:
            frac = MAX_FRAC_BPS
        else:
            frac = BASE_FRAC_BPS * 10 // vol_bps
        if frac < MIN_FRAC_BPS:
            frac = MIN_FRAC_BPS
        elif frac > MAX_FRAC_BPS:
            frac = MAX_FRAC_BPS
        amount = state.equity * frac // BPS
        if amount > state.cash:
            amount = state.cash
        room = state.weight_room(symbol)
        if amount > room:
            amount = room
        if amount < min_notional:
            return []
        pending_buy = (state.seq, close)
        return [{"side": "buy", "symbol": symbol, "notional_quote_units": amount,
                 "max_slippage_bps": MAX_SLIPPAGE_BPS}]

    if filled_trades == 0 and state.seq >= SAFETY_BAR:
        amount = state.cash if state.cash < state.equity else state.equity
        room = state.weight_room(symbol)
        if amount > room:
            amount = room
        if amount >= min_notional:
            pending_buy = (state.seq, close)
            return [{"side": "buy", "symbol": symbol, "notional_quote_units": amount,
                     "max_slippage_bps": MAX_SLIPPAGE_BPS}]
    return []


makefun_bars.run(on_batch)
