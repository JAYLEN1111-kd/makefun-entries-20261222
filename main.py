#!/usr/bin/env python3
"""Donchian breakout with regime sizing (bars-replay/v1).

Concentrate in names making fresh 24h highs with positive 12h momentum;
size the whole book by how many symbols are breaking out (a broad
breakout regime deserves near-full investment, a tape with no breakouts
deserves mostly cash plus a majors core so an up-move is not missed
entirely vs buy-and-hold). Exits are a channel/trailing stop: a held
name that falls back through its 12h low region or 6% under its held
peak is sold. Per-symbol caps stay below the 25% harness cap (memes
lower: shallow pools, impact), rebalances every 3 bars with wide bands
and cooldowns so the ~15bps+impact round trip is paid only for real
regime changes. Deterministic, stdlib only, no network.
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars  # noqa: E402

CAP = {"SOL": 0.235, "JITOSOL": 0.22, "WETH": 0.235, "RAY": 0.17,
       "FARTCOIN": 0.14, "POPCAT": 0.14, "WIF": 0.14}
CORE = {"SOL": 0.20, "WETH": 0.18, "JITOSOL": 0.15, "RAY": 0.06,
        "FARTCOIN": 0.04, "POPCAT": 0.04, "WIF": 0.04}
SLIP_BPS = 600
MIN_TRADE = 80.0


def clamp(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


class Bot:
    def __init__(self):
        self.symbols = []
        self.closes = {}
        self.highs = {}
        self.lows = {}
        self.peak = {}
        self.last_trade = {}
        self.fills = 0
        self.orders_sent = 0

    def on_hello(self, state):
        self.symbols = [s["symbol"] for s in state.hello["symbols"]]
        self.closes = {s: [] for s in self.symbols}
        self.highs = {s: [] for s in self.symbols}
        self.lows = {s: [] for s in self.symbols}
        self.last_trade = {s: -100 for s in self.symbols}

    def ret(self, sym, h):
        c = self.closes[sym]
        return math.log(c[-1] / c[-1 - h]) if len(c) > h else 0.0

    def vol(self, sym, h=24):
        c = self.closes[sym][-(h + 1):]
        if len(c) < 4:
            return 0.008
        rs = [math.log(c[i] / c[i - 1]) for i in range(1, len(c))]
        m = sum(rs) / len(rs)
        return max(0.0015, math.sqrt(sum((r - m) ** 2 for r in rs) / len(rs)))

    def channel_pos(self, sym, h=24):
        """0 at the h-bar low, 1 at the h-bar high (prior bars only)."""
        hi = self.highs[sym][-(h + 1):-1]
        lo = self.lows[sym][-(h + 1):-1]
        c = self.closes[sym]
        if len(hi) < 6 or not c:
            return 0.5
        top, bot = max(hi), min(lo)
        if top <= bot:
            return 0.5
        return clamp((c[-1] - bot) / (top - bot), 0.0, 1.15)

    def pos_usd(self, state, sym):
        h = state.positions.get(sym)
        return state.value(sym, h.qty) / 1e6 if h else 0.0

    def targets(self, state):
        n = min(len(self.closes[s]) for s in self.symbols)
        if n < 13:
            return dict(CORE)
        pos = {s: self.channel_pos(s) for s in self.symbols}
        breaking = [s for s in self.symbols
                    if pos[s] >= 0.92 and self.ret(s, 12) > 0]
        regime = len(breaking) / len(self.symbols)
        gross = clamp(0.38 + 0.85 * regime, 0.30, 0.97)
        score = {}
        for s in self.symbols:
            held = 0.08 if s in state.positions else 0.0
            score[s] = (1.6 * (pos[s] - 0.5)
                        + self.ret(s, 12) / (self.vol(s) * math.sqrt(12)) * 0.35
                        + held)
        ranked = sorted(self.symbols, key=lambda s: -score[s])
        top = [s for s in ranked[:4] if score[s] > 0.05] or ranked[:2]
        raw = {s: max(0.05, score[s]) / self.vol(s) for s in top}
        tot = sum(raw.values())
        return {s: min(CAP.get(s, 0.15), gross * raw[s] / tot) for s in top}

    def on_batch(self, state, batch):
        for bar in batch["bars"]:
            sym = bar["symbol"]
            if sym in self.closes:
                scale = 10 ** state.symbols[sym]["price_scale"]
                self.closes[sym].append(int(bar["c"]) / scale)
                self.highs[sym].append(int(bar["h"]) / scale)
                self.lows[sym].append(int(bar["l"]) / scale)
        self.fills += sum(1 for f in batch.get("fills", [])
                          if f.get("status") == "filled")
        if state.warming_up:
            return []
        seq = state.seq - state.warmup_bars
        equity = state.equity / 1e6
        if equity <= 0:
            return []
        exits = {}
        for sym in list(state.positions):
            c = self.closes[sym]
            if not c:
                continue
            self.peak[sym] = max(self.peak.get(sym, c[-1]), c[-1])
            trail = max(0.045, 4.5 * self.vol(sym))
            if c[-1] < self.peak[sym] * (1 - trail) and self.channel_pos(sym, 12) < 0.35:
                exits[sym] = 0.0
        # dev backtest: 6-bar scheduling missed breakout rotations and
        # lost more than the fees it saved, so keep 3-bar scheduling
        scheduled = seq == 0 or seq % 3 == 0
        if seq >= 42 and self.fills + self.orders_sent < 12:
            scheduled = True
        if not scheduled and not exits:
            return []
        tgt = self.targets(state) if scheduled else {}
        for sym in exits:
            tgt[sym] = 0.0
            self.peak.pop(sym, None)
        orders, cash = [], state.cash / 1e6
        for sym in self.symbols:
            cur = self.pos_usd(state, sym)
            want = tgt.get(sym, 0.0) * equity
            if sym not in exits and cur - want < max(MIN_TRADE, 0.04 * equity, 0.45 * want):
                continue
            if sym not in exits and seq - self.last_trade[sym] < 6 and cur - want < 0.10 * equity:
                continue
            h = state.positions.get(sym)
            if not h or cur <= 0:
                continue
            frac = clamp((cur - want) / cur, 0.0, 1.0)
            qty = int(h.qty * frac)
            if qty <= 0 or frac * cur < 20:
                continue
            orders.append({"side": "sell", "symbol": sym, "qty": qty,
                           "max_slippage_bps": SLIP_BPS})
            self.last_trade[sym] = seq
        for sym in self.symbols:
            cur = self.pos_usd(state, sym)
            want = tgt.get(sym, 0.0) * equity
            need = want - cur
            if need < max(MIN_TRADE, 0.04 * equity, 0.45 * want):
                continue
            if seq - self.last_trade[sym] < 6 and seq > 0:
                continue
            spend = min(need, cash * 0.995, state.weight_room(sym) / 1e6)
            if spend < MIN_TRADE:
                continue
            orders.append({"side": "buy", "symbol": sym,
                           "notional_quote_units": int(spend * 1e6),
                           "max_slippage_bps": SLIP_BPS})
            cash -= spend
            self.last_trade[sym] = seq
        self.orders_sent += len(orders[:16])
        return orders[:16]


_bot = Bot()
makefun_bars.run(_bot.on_batch, on_hello=_bot.on_hello)
