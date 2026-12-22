#!/usr/bin/env python3
"""Mean-reversion dip-buying inside a trend filter (bars-replay/v1).

Hourly crypto moves overextend and snap back, but catching knives in a
broad decline is how long-only bots die. So: a defensive core basket of
majors (SOL/JITOSOL/WETH) is always partly held so an up-tape is not
missed vs buy-and-hold; extra weight is only added when a symbol is
stretched below its 24h EMA (z-score in units of hourly vol) AND the
market trend filter is not broken (median 24h momentum / breadth).
Stretched-above-EMA names are trimmed. Gross exposure scales with the
trend regime (35% in a broad decline to ~96% in a broad advance), with
per-symbol caps below the 25% harness cap, wide bands and cooldowns to
keep the ~15bps+impact round-trip cost from eating the reversion edge.
Deterministic, stdlib only, no network.
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars  # noqa: E402

CAP = {"SOL": 0.235, "JITOSOL": 0.22, "WETH": 0.235, "RAY": 0.15,
       "FARTCOIN": 0.11, "POPCAT": 0.11, "WIF": 0.11}
CORE = {"SOL": 0.20, "WETH": 0.18, "JITOSOL": 0.16, "RAY": 0.07,
        "FARTCOIN": 0.04, "POPCAT": 0.04, "WIF": 0.04}
SLIP_BPS = 600
MIN_TRADE = 70.0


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
        self.last_trade = {}
        self.entry_px = {}
        self.fills = 0
        self.orders_sent = 0

    def on_hello(self, state):
        self.symbols = [s["symbol"] for s in state.hello["symbols"]]
        self.closes = {s: [] for s in self.symbols}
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

    def ema(self, sym, span=24):
        c = self.closes[sym]
        if not c:
            return 0.0
        k = 2.0 / (span + 1)
        e = c[0]
        for p in c[1:]:
            e += k * (p - e)
        return e

    def zscore(self, sym):
        """Stretch vs 24h EMA, in hourly-vol units (negative = oversold)."""
        c = self.closes[sym]
        if len(c) < 8:
            return 0.0
        return math.log(c[-1] / self.ema(sym)) / (self.vol(sym) * math.sqrt(6))

    def pos_usd(self, state, sym):
        h = state.positions.get(sym)
        return state.value(sym, h.qty) / 1e6 if h else 0.0

    def targets(self, state):
        n = min(len(self.closes[s]) for s in self.symbols)
        if n < 13:
            return dict(CORE)
        mom24 = {s: self.ret(s, 24) for s in self.symbols}
        breadth = sum(1 for v in mom24.values() if v > 0) / len(mom24)
        med = median(list(mom24.values()))
        # dev backtest showed dip-buying into a broad decline was the main
        # leak: require a genuinely intact trend for dip bonuses and let
        # gross fall further when breadth/median momentum are weak
        trend_ok = med > -0.015 and breadth >= 0.43
        gross = clamp(0.52 + 0.80 * (breadth - 0.5) + 2.6 * med, 0.22, 0.96)
        out = {}
        for s in self.symbols:
            z = self.zscore(s)
            base = CORE.get(s, 0.04)
            # dip bonus only with the trend filter intact; trim stretch up
            if trend_ok and z < -0.8:
                base += min(0.10, 0.045 * (-z - 0.8))
            elif z > 1.2:
                base *= max(0.25, 1.0 - 0.35 * (z - 1.2))
            if mom24[s] < -0.10:  # idiosyncratic collapse: step aside
                base *= 0.3
            out[s] = min(CAP.get(s, 0.12), base)
        tot = sum(out.values())
        if tot > 0:
            scale = gross / tot
            out = {s: min(CAP.get(s, 0.12), w * scale) for s, w in out.items()}
        return out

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
        # hard stop: a dip that keeps falling 8% from entry is not reversion
        exits = {}
        for sym in list(state.positions):
            c = self.closes[sym]
            if c and sym in self.entry_px and c[-1] < self.entry_px[sym] * 0.92:
                exits[sym] = 0.0
        scheduled = seq == 0 or seq % 4 == 0
        if seq >= 42 and self.fills + self.orders_sent < 12:
            scheduled = True
        if not scheduled and not exits:
            return []
        tgt = self.targets(state) if scheduled else {}
        for sym in exits:
            tgt[sym] = 0.0
            self.entry_px.pop(sym, None)
        orders, cash = [], state.cash / 1e6
        for sym in self.symbols:
            cur = self.pos_usd(state, sym)
            want = tgt.get(sym, 0.0) * equity
            if sym not in exits and cur - want < max(MIN_TRADE, 0.035 * equity, 0.4 * want):
                continue
            if sym not in exits and seq - self.last_trade[sym] < 6 and cur - want < 0.09 * equity:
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
            if need < max(MIN_TRADE, 0.035 * equity, 0.4 * want):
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
            if self.closes[sym]:
                self.entry_px[sym] = self.closes[sym][-1]
        self.orders_sent += len(orders[:16])
        return orders[:16]


_bot = Bot()
makefun_bars.run(_bot.on_batch, on_hello=_bot.on_hello)
