#!/usr/bin/env python3
"""Cross-sectional momentum + volatility scaling (bars-replay/v1).

72 scored hourly bars, 7 correlated long-only assets, ~15bps round-trip
friction plus pool impact. Design: (1) open ~90% invested in a liquidity
basket so a strong tape is not missed vs 100%-invested buy-and-hold;
(2) every 6 bars rank symbols by 6/12/24h log momentum per unit of hourly
volatility, hold the top 4 with inverse-vol weights and per-symbol caps
below the 25% harness cap (memes capped lower: shallower pools);
(3) gross exposure follows market breadth/median momentum (cash is how a
long-only bot beats buy-and-hold in a falling window), trimmed fast,
restored slowly; (4) wide rebalance bands, cooldowns and a vol-scaled
trailing stop keep turnover affordable. Deterministic, stdlib only.
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars  # noqa: E402

CAP = {"SOL": 0.235, "JITOSOL": 0.235, "WETH": 0.235, "RAY": 0.17,
       "FARTCOIN": 0.13, "POPCAT": 0.13, "WIF": 0.13}
OPENING = {"SOL": 0.22, "WETH": 0.20, "JITOSOL": 0.18, "RAY": 0.10,
           "FARTCOIN": 0.07, "POPCAT": 0.07, "WIF": 0.07}
SLIP_BPS = 600
MIN_TRADE = 80.0


def clamp(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


def median(xs):
    s = sorted(xs)
    n = len(s)
    return s[n // 2] if n % 2 else 0.5 * (s[n // 2 - 1] + s[n // 2]) if n else 0.0


class Bot:
    def __init__(self):
        self.symbols = []
        self.closes = {}
        self.peak = {}
        self.last_trade = {}
        self.gross_smooth = None
        self.peak_equity = 0.0
        self.fills = 0
        self.orders_sent = 0

    def on_hello(self, state):
        self.symbols = [s["symbol"] for s in state.hello["symbols"]]
        self.closes = {s: [] for s in self.symbols}
        self.last_trade = {s: -100 for s in self.symbols}

    # -- features ------------------------------------------------------
    def ret(self, sym, h):
        c = self.closes[sym]
        if len(c) <= h:
            return 0.0
        return math.log(c[-1] / c[-1 - h])

    def vol(self, sym, h=24):
        c = self.closes[sym][-(h + 1):]
        if len(c) < 4:
            return 0.008
        rs = [math.log(c[i] / c[i - 1]) for i in range(1, len(c))]
        m = sum(rs) / len(rs)
        return max(0.0015, math.sqrt(sum((r - m) ** 2 for r in rs) / len(rs)))

    def pos_usd(self, state, sym):
        h = state.positions.get(sym)
        return state.value(sym, h.qty) / 1e6 if h else 0.0

    def targets(self, state):
        n = min(len(self.closes[s]) for s in self.symbols)
        if n < 13:
            return dict(OPENING)
        mom12 = {s: self.ret(s, 12) for s in self.symbols}
        breadth = sum(1 for v in mom12.values() if v > 0) / len(mom12)
        med = median(list(mom12.values()))
        gross = clamp(0.55 + 0.75 * (breadth - 0.5) + 3.0 * med, 0.18, 0.97)
        # drawdown brake: equity >4% under its peak halves new risk-taking
        self.peak_equity = max(self.peak_equity, state.equity / 1e6)
        if self.peak_equity > 0:
            dd = 1.0 - (state.equity / 1e6) / self.peak_equity
            if dd > 0.04:
                gross *= clamp(1.0 - 6.0 * (dd - 0.04), 0.45, 1.0)
        if self.gross_smooth is None:
            self.gross_smooth = gross
        else:  # cut fast, restore slowly
            rate = 0.55 if gross < self.gross_smooth else 0.25
            self.gross_smooth += rate * (gross - self.gross_smooth)
        gross = self.gross_smooth
        score = {}
        for s in self.symbols:
            held_bonus = 0.15 if s in state.positions else 0.0
            score[s] = (0.5 * self.ret(s, 6) + self.ret(s, 12)
                        + 0.7 * self.ret(s, 24)) / (self.vol(s) * math.sqrt(12)) + held_bonus
        ranked = sorted(self.symbols, key=lambda s: -score[s])
        top = [s for s in ranked[:4] if score[s] > -0.6] or ranked[:2]
        raw = {s: 1.0 / self.vol(s) for s in top}
        tot = sum(raw.values())
        out = {}
        for s in top:
            out[s] = min(CAP.get(s, 0.15), gross * raw[s] / tot)
        return out

    # -- trading -------------------------------------------------------
    def on_batch(self, state, batch):
        for bar in batch["bars"]:
            sym = bar["symbol"]
            if sym in self.closes:
                scale = 10 ** state.symbols[sym]["price_scale"]
                self.closes[sym].append(int(bar["c"]) / scale)
        self.fills += sum(1 for f in batch.get("fills", [])
                          if f.get("status") == "filled")
        if state.warming_up:
            return []
        seq = state.seq - state.warmup_bars
        equity = state.equity / 1e6
        if equity <= 0:
            return []
        # trailing-stop exits any bar
        exits = {}
        for sym in list(state.positions):
            c = self.closes[sym]
            if not c:
                continue
            self.peak[sym] = max(self.peak.get(sym, c[-1]), c[-1])
            stop = max(0.05, 5.5 * self.vol(sym))
            if c[-1] < self.peak[sym] * (1 - stop) and self.ret(sym, 12) < 0:
                exits[sym] = 0.0
        scheduled = seq == 0 or seq % 6 == 0
        # trade-count guardrail insurance late in the window
        if seq >= 42 and self.fills + self.orders_sent < 12:
            scheduled = True
        if not scheduled and not exits:
            return []
        tgt = self.targets(state) if scheduled else {}
        for sym in exits:
            tgt[sym] = 0.0
            self.peak.pop(sym, None)
        orders, cash = [], state.cash / 1e6
        # sells first (their proceeds cannot fund buys in this reply)
        for sym in self.symbols:
            cur = self.pos_usd(state, sym)
            want = tgt.get(sym, 0.0) * equity
            if cur - want < max(MIN_TRADE, 0.04 * equity, 0.45 * want) and sym not in exits:
                continue
            if sym not in exits and seq - self.last_trade[sym] < 8 and cur - want < 0.10 * equity:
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
            if seq - self.last_trade[sym] < 8 and seq > 0:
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
