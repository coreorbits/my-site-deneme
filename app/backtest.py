"""Piyasa katmanının geriye dönük uyarı testi: uyarı açıkken kötü sonuç gerçekten daha mı sık?"""
import numpy as np

from . import config as C
from .engine import DIFF, LEVEL_SIGNALS, MARKET_SIGNALS, arr, change, ratio

# Piyasa stresinin tanımı uyarı kuralından bağımsızdır: ileriye dönük gerçekleşen kayıp
TARGETS = {("TR", "fx"): ("USDTRY", "up", .06), ("TR", "markets"): ("XU100", "dd", .10), ("US", "markets"): ("SPX", "dd", .07)}
H = 20


def rolling_score(x, floor):
    n, out = 504, np.full(len(x), np.nan)
    for i in range(60, len(x)):
        ref = x[max(0, i - n):i]
        med = np.median(ref)
        z = (x[i] - med) / max(1.4826 * np.median(np.abs(ref - med)), floor, 1e-9)
        out[i] = 100 * min(1, max(0, (z - .5) / 3.5))
    return out


US_CLOSE = {"TUR", "EEM", "VIX", "VIX3M", "SPX", "NDX", "HYG", "IEF", "KRE", "SPY", "MOVE", "OVX", "US10Y", "DXY", "BRENT", "GOLD", "COPPER", "WHEAT", "NATGAS"}


def daily_scores(hist, focus, dom, index):
    pos, parts = {d: i for i, d in enumerate(index)}, {"M": {}, "P": {}}

    def put(c, factor, days, s, key):
        if focus == "TR" and US_CLOSE & set(key if isinstance(key, tuple) else (key,)):
            days, s = days[1:], s[:-1]  # ABD kapanışı Türkiye kapanışından sonra: bir gün gecikmeli bilinir
        col = parts[c].setdefault(factor, np.zeros(len(index)))
        for d, x in zip(days, s):
            if d in pos and x == x:
                col[pos[d]] = max(col[pos[d]], x)
    for f, d, c, key, n, sign, floor, factor, _ in MARKET_SIGNALS:
        if (f, d) == (focus, dom):
            days, v = ratio(hist, *key) if isinstance(key, tuple) else arr(hist, key)
            if v is not None:
                put(c, factor, days[n:], rolling_score(sign * (v if n == 0 else change(v, n, key in DIFF)), floor), key)
    for f, d, c, key, lo, hi, factor, _, _ in LEVEL_SIGNALS:
        if (f, d) == (focus, dom):
            days, v = arr(hist, key)
            if v is not None:
                put(c, factor, days, np.clip((v - lo) / (hi - lo), 0, 1) * 100, key)
    agg = {}
    for c, facs in parts.items():
        m = np.sort(np.stack(list(facs.values())), 0)[::-1] if facs else np.zeros((1, len(index)))
        agg[c] = (sum(k * m[i] for i, k in enumerate((.7, .2, .1)) if i < len(m)), m[0])
    return np.maximum.reduce([.35 * agg["P"][0] + .2 * agg["M"][0], .75 * agg["P"][1], .8 * agg["M"][1]])


def run(hist, shifts=400):
    """Uyarı açıkken kötü sonucun sıklığı, taban oranla ve aynı sıklıkta rastgele kaydırılmış uyarılarla karşılaştırılır.
    'Krizlerin hepsini yakaladı' gibi bir sayı verilmez: sık yanan bir uyarı krizleri tesadüfen de yakalar."""
    out = {}
    for (f, d), (key, kind, th) in TARGETS.items():
        days, v = arr(hist, key)
        if v is None or len(v) < 1200:
            continue
        s, T = daily_scores(hist, f, d, days), len(v)
        fut = np.lib.stride_tricks.sliding_window_view(v[1:], H)
        bad = (fut.max(1) / v[:len(fut)] - 1 >= th) if kind == "up" else (1 - fut.min(1) / v[:len(fut)] >= th)
        y, q = bad[504:], s[504:len(bad)]
        rng, base = np.random.default_rng(1), float(y.mean())
        lags, levels = rng.integers(40, len(y) - 40, shifts), {}
        for name, enter, _ in C.LEVELS:
            on = q >= enter
            if on.sum() < 10:
                continue
            hit = float(y[on].mean())
            null = np.array([y[np.roll(on, k)].mean() for k in lags])
            levels[name] = {"days": round(float(on.mean()), 3), "hit": round(hit, 3), "lift": round(hit / base, 2), "p": round(float(((null >= hit).sum() + 1) / (shifts + 1)), 3),
                            "episodes": int((np.diff(np.r_[0, on.astype(int)]) == 1).sum())}
        main = levels.get("izle")  # karar tek ve önceden belirlenmiş eşikle verilir; en iyi görünen eşik seçilmez
        verdict = "yok" if not main or main["lift"] < 1.25 else "güçlü" if main["lift"] >= 1.5 and main["p"] <= .05 else "zayıf"
        out[f"{f}-{d}"] = {"key": key, "th": th, "h": H, "kind": kind, "base": round(base, 3), "from": days[504], "to": days[-1], "levels": levels, "verdict": verdict}
    return out
