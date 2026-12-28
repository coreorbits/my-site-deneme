"""Olasılık tahminleri. Üç aday yöntem (taban oran, FHS benzetimi, benzer dönemler) yürüyen pencereyle yarıştırılır;
taban orandan iyi olmayan yöntem yayımlanmaz, onun yerine taban oran gösterilir."""
import hashlib
from datetime import date, timedelta

import numpy as np

from .engine import arr, fmt, recession_prob

# kimlik, odak, seri, tür, eşik, ufuk (işlem günü), başlık
SPECS = [
    ("usdtry_up2_5", "TR", "USDTRY", "up", .02, 5, "Dolar/TL 1 hafta içinde %2 veya daha fazla yükselir"),
    ("usdtry_up5_20", "TR", "USDTRY", "up", .05, 20, "Dolar/TL 1 ay içinde %5 veya daha fazla yükselir"),
    ("xu100_dd10_20", "TR", "XU100", "dd", .10, 20, "BIST 100 1 ay içinde zirveden %10 veya daha fazla geriler"),
    ("brent_up15_20", "TR", "BRENT", "up", .15, 20, "Brent petrol 1 ay içinde %15 veya daha fazla yükselir"),
    ("spx_dd5_20", "US", "SPX", "dd", .05, 20, "S&P 500 1 ay içinde zirveden %5 veya daha fazla geriler"),
    ("spx_dd10_60", "US", "SPX", "dd", .10, 60, "S&P 500 3 ay içinde zirveden %10 veya daha fazla geriler"),
    ("vix_30_10", "US", "VIX", "hit", 30, 10, "VIX korku endeksi 2 hafta içinde 30'u görür"),
    ("us10y_up50_20", "US", "US10Y", "diff", .50, 20, "ABD 10 yıllık faizi 1 ay içinde 0,50 puan veya daha fazla artar"),
]
RANGES = [("USDTRY", "TR"), ("XU100", "TR"), ("SPX", "US"), ("US10Y", "US"), ("BRENT", "TR"), ("GOLD", "US")]
PATHS, WINDOW, LAM = 2000, 750, .94


def rets(v, key):
    return np.diff(v) if key == "US10Y" else np.diff(np.log(v))


def ewma_vol(r):
    s2, out = np.var(r[:60]), np.empty(len(r) + 1)
    out[0] = s2
    for i, x in enumerate(r):  # out[i] yalnız i'den önceki getirileri bilir
        s2 = LAM * s2 + (1 - LAM) * x * x
        out[i + 1] = s2
    return np.sqrt(np.maximum(out, (.25 * np.std(r[:60]) + 1e-6) ** 2))


def simulate(v, r, vol, t, h, rng, key):
    """t günündeki bilgiyle h günlük yollar: standartlaştırılmış getirilerin 5 günlük bloklarla yeniden örneklenmesi."""
    lo = max(0, t - WINDOW)
    z = r[lo:t] / vol[lo:t]
    nb = int(np.ceil(h / 5))
    start = rng.integers(0, len(z) - 5, (PATHS, nb))
    zz = z[(start[:, :, None] + np.arange(5)).reshape(PATHS, -1)[:, :h]]
    lr = np.mean(r[lo:t] ** 2)
    s = np.sqrt(lr + (vol[t] ** 2 - lr) * .97 ** np.arange(h))
    cum = np.cumsum(zz * s, axis=1)
    return v[t] + cum if key == "US10Y" else v[t] * np.exp(cum)


def outcome(p0, path, kind, th):
    """path: (..., h) kapanışlar; başlangıç kapanışı zirve hesabına dahildir."""
    if kind == "up":
        return path[..., -1] / p0 - 1 >= th
    if kind == "diff":
        return path[..., -1] - p0 >= th
    if kind == "hit":
        return path.max(-1) >= th
    full = np.concatenate([np.broadcast_to(np.asarray(p0, float)[..., None], path.shape[:-1] + (1,)), path], -1)
    return (1 - full / np.maximum.accumulate(full, -1)).max(-1) >= th - 1e-9


def features(v, r, vol, key):
    ch = np.full(len(v), np.nan)
    ch[20:] = v[20:] - v[:-20] if key == "US10Y" else v[20:] / v[:-20] - 1
    f = [np.log(vol[:len(v)]), ch]
    if key == "VIX":
        f.append(np.log(v) * 2)
    return np.stack(f, 1)


def analog(X, y, t, h, p0, k=120):
    """Bugüne en çok benzeyen k geçmiş günün sonuç sıklığı, taban orana doğru büzülmüş."""
    past = np.arange(60, t - h + 1)
    A = X[past]
    d = (((A - X[t]) / (A.std(0) + 1e-12)) ** 2).sum(1)
    k = min(k, len(past) // 4)
    near = past[np.argpartition(d, k)[:k]]
    return (y[near].sum() + 30 * p0) / (k + 30)


def prep(v, key):
    r = rets(v, key)
    vol = ewma_vol(r)
    return r, vol, features(v, r, vol, key)


def labels(v, kind, th, h):
    w = np.lib.stride_tricks.sliding_window_view(v[1:], h)  # w[t] = t+1..t+h
    return outcome(v[:len(w)], w, kind, th).astype(float)


def backtest(hist, step=5, start=750):
    """Yürüyen pencere testi: her tarihte yalnız o güne kadarki veri kullanılır."""
    out = {}
    for key in {s[2] for s in SPECS}:
        days, v = arr(hist, key)
        if v is None or len(v) < start + 250:
            continue
        r, vol, X = prep(v, key)
        specs = [s for s in SPECS if s[2] == key]
        H = max(s[5] for s in specs)
        ys = {s[0]: labels(v, s[3], s[4], s[5]) for s in specs}
        rows = {s[0]: [] for s in specs}
        for t in range(start, len(v) - 1, step):
            rng = np.random.default_rng(t)
            paths = simulate(v, r, vol, t, H, rng, key)
            for sid, _, _, kind, th, h, _ in specs:
                y = ys[sid]
                if t >= len(y):
                    continue
                p0 = (y[:t - h + 1].sum() + .5) / (t - h + 2)
                pf = outcome(np.full(PATHS, v[t]), paths[:, :h], kind, th).mean()
                rows[sid].append((t, y[t], p0, pf, analog(X, y, t, h, p0)))
        for sid, rr in rows.items():
            h = next(x[5] for x in specs if x[0] == sid)
            out[sid] = nested(np.array(rr), h) | {"from": days[start], "to": days[-1]}
    return out


METHODS = ("taban", "fhs", "benzer", "karma")


def nested(a, h, need=60):
    """İç içe yürüyen seçim: her tarihte yöntem, yalnız o gün sonucu bilinen eski tahminlere göre seçilir.
    Ölçülen beceri bu seçim sürecinin tamamına aittir; sonradan en iyi görünen yöntemin değil."""
    t, y, p0 = a[:, 0], a[:, 1], a[:, 2]
    P = np.stack([p0, a[:, 3], a[:, 4], (a[:, 3] + a[:, 4]) / 2], 1)
    err = (P - y[:, None]) ** 2

    def choose(now):
        known = t + h <= now
        if known.sum() < need:
            return 0
        m = err[known].mean(0)
        k = int(m.argmin())
        return k if m[k] < .98 * m[0] else 0  # taban oranı en az %2 geçmeyen yöntem kullanılmaz
    used = np.array([choose(x) for x in t])
    ev = np.flatnonzero(np.cumsum(np.ones(len(t))) > need + h // 5)  # seçimin mümkün olduğu dönem
    p = P[np.arange(len(t)), used]
    base = err[ev, 0].mean()
    skill = 1 - ((p[ev] - y[ev]) ** 2).mean() / max(base, 1e-9)
    bins = []
    for lo, hi in ((0, .05), (.05, .15), (.15, .3), (.3, .5), (.5, 1.01)):
        m = (p[ev] >= lo) & (p[ev] < hi)
        if m.sum() >= 15:
            bins.append([round(float(p[ev][m].mean()), 3), round(float(y[ev][m].mean()), 3), int(m.sum())])
    pick = METHODS[choose(t[-1] + h)]
    return {"method": pick if skill > 0 else "taban", "skill": round(float(skill), 3), "n": int(len(ev)), "hits": int(y[ev].sum()), "base": round(float(y[ev].mean()), 3), "calib": bins}


def coverage(hist, step=10, start=750):
    """%80'lik olası aralıkların geçmişte gerçekleşmeyi kapsama oranı."""
    out = {}
    for key, _ in RANGES:
        days, v = arr(hist, key)
        if v is None or len(v) < start + 250:
            continue
        r, vol, _ = prep(v, key)
        hit = []
        for t in range(start, len(v) - 20, step):
            p = simulate(v, r, vol, t, 20, np.random.default_rng(t), key)[:, -1]
            lo, hi = np.quantile(p, [.1, .9])
            hit.append(lo <= v[t + 20] <= hi)
        out[key] = [round(float(np.mean(hit)), 3), len(hit)]
    return out


def current(hist, bt, cache, now):
    seed = int(hashlib.sha1(now.date().isoformat().encode()).hexdigest()[:8], 16)
    fc = []
    for sid, focus, key, kind, th, h, title in SPECS:
        days, v = arr(hist, key)
        if v is None or sid not in bt:
            continue
        r, vol, X = prep(v, key)
        t = len(v) - 1
        y = labels(v, kind, th, h)
        p0 = (y.sum() + .5) / (len(y) + 1)
        pf = outcome(np.full(PATHS, v[t]), simulate(v, r, vol, t, h, np.random.default_rng(seed), key), kind, th).mean()
        pa = analog(X, y, t, h, p0)
        m = bt[sid]["method"]
        p = {"fhs": pf, "benzer": pa, "karma": (pf + pa) / 2, "taban": p0}[m]
        fc.append({"id": sid, "f": focus, "title": title, "p": round(float(min(.98, max(.01, p))), 3), "base": round(float(p0), 3), "h": h, "method": m,
                   "skill": bt[sid]["skill"], "n": bt[sid]["n"], "key": key, "kind": kind, "th": th, "p0": round(float(v[t]), 4), "from": days[-1]})
    s = cache.get("fred", {}).get("T10Y3M", {}).get("p", [])
    if s:
        p = recession_prob(np.mean([x[1] for x in s[-21:]]))
        fc.append({"id": "us_recession_12m", "f": "US", "title": "ABD 12 ay sonra resmî durgunlukta olur (NY Fed getiri eğrisi modeli)", "p": round(p, 3), "base": .13, "h": 252, "method": "probit", "skill": None, "n": None, "key": None, "from": s[-1][0]})
    return fc


def ranges(hist, cov, now):
    seed = int(hashlib.sha1(now.date().isoformat().encode()).hexdigest()[:8], 16)
    out = []
    for key, focus in RANGES:
        days, v = arr(hist, key)
        if v is None:
            continue
        r, vol, _ = prep(v, key)
        paths = simulate(v, r, vol, len(v) - 1, 20, np.random.default_rng(seed), key)
        q = np.quantile(paths, [.1, .25, .5, .75, .9], axis=0)
        out.append({"key": key, "f": focus, "last": round(float(v[-1]), 4), "past": [[d, round(float(x), 4)] for d, x in zip(days[-60:], v[-60:])],
                    "q": [[round(float(x), 4) for x in row] for row in q], "up": round(float((paths[:, -1] > v[-1]).mean()), 2), "cov": cov.get(key), "from": days[-1]})
    return out


# ------------------------------------------------------------------ tahmin defteri
def ledger(book, fc, hist, now):
    """Günde bir kez değişmez kayıt; vadesi gelen tahmin sonradan gelen kapanışlarla çözülür."""
    day = now.date().isoformat()
    have = {(b["id"], b["from"]) for b in book}
    for f in fc:
        if f["key"] and (f["id"], f["from"]) not in have and now.hour >= 21:  # ABD kapanışından sonra
            book.append({k: f[k] for k in ("id", "p", "base", "h", "method", "key", "kind", "th", "p0", "from")} | {"made": day, "y": None})
    for b in book:
        if b["y"] is not None:
            continue
        days, v = arr(hist, b["key"])
        if v is None:
            continue
        later = np.array([x for d, x in zip(days, v) if b["from"] < d < day])
        if len(later) >= b["h"]:
            b["y"] = int(outcome(np.float64(b["p0"]), later[:b["h"]], b["kind"], b["th"]))
            b["resolved"] = day
    done = [b for b in book if b["y"] is not None]
    live = {"open": len(book) - len(done), "done": len(done)}
    if done:
        live["brier"] = round(float(np.mean([(b["p"] - b["y"]) ** 2 for b in done])), 4)
        live["brier_base"] = round(float(np.mean([(b["base"] - b["y"]) ** 2 for b in done])), 4)
    return live
