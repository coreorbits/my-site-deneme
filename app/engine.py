"""Risk motoru: sinyal -> bileşen (V/P/M/E) -> alan -> ülke puanı. Her puan, katkı yapan sinyallere kadar açıklanabilir."""
import math
from datetime import date, datetime, timedelta, timezone

import numpy as np

from . import config as C
from . import events as EV


# ------------------------------------------------------------------ sayısal yardımcılar
def arr(hist, key):
    h = hist.get(key)
    if not h or len(h["p"]) < 120:
        return None, None
    return [p[0] for p in h["p"]], np.array([p[1] for p in h["p"]], float)


def ratio(hist, a, b):
    """İki serinin ortak günlerdeki oranı (göreli performans)."""
    da, va = arr(hist, a)
    db, vb = arr(hist, b)
    if da is None or db is None:
        return None, None
    mb = dict(zip(db, vb))
    days = [d for d in da if d in mb]
    ma = dict(zip(da, va))
    return days, np.array([ma[d] / mb[d] for d in days])


def robust(x, floor):
    """Astra formülü: z = (son - medyan) / max(1.4826*MAD, taban); S = 100*kırp((z-0.5)/3.5)."""
    ref = x[-505:-1]
    if len(ref) < 60:
        return None, None
    med = np.median(ref)
    mad = 1.4826 * np.median(np.abs(ref - med))
    z = (x[-1] - med) / max(mad, floor, 1e-9)
    return float(z), float(100 * min(1, max(0, (z - .5) / 3.5)))


def change(v, n, diff=False):
    return (v[n:] - v[:-n]) if diff else (v[n:] / v[:-n] - 1) * 100


def pct_rank(v, x=None, n=2520):
    ref = v[-n:]
    return float((ref < (v[-1] if x is None else x)).mean() * 100)


def fmt(x, nd=2):
    s = f"{x:,.{nd}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def sgn(x, nd=1, unit="%"):
    return f"{'+' if x >= 0 else '−'}{'%' if unit == '%' else ''}{fmt(abs(x), nd)}{'' if unit == '%' else unit}"


# ------------------------------------------------------------------ piyasa sinyalleri
# (odak, alan, bileşen, seri veya (a,b) oranı, ufuk, yön, taban, etken, açıklama)
MARKET_SIGNALS = [
    ("TR", "fx", "M", "USDTRY", 1, 1, .35, "kur", "Dolar/TL günlük değişim"), ("TR", "fx", "M", "USDTRY", 5, 1, .8, "kur", "Dolar/TL 5 günlük değişim"),
    ("TR", "fx", "M", "EURTRY", 5, 1, 1.2, "kur", "Euro/TL 5 günlük değişim"), ("TR", "fx", "P", "USDTRY", 20, 1, 1.2, "kur", "Dolar/TL 20 günlük ivme"),
    ("TR", "fx", "P", ("TUR", "EEM"), 10, -1, 2.5, "yabancı", "Türkiye varlıklarının benzer ülkelere göre kaybı (10 gün)"), ("TR", "fx", "P", "DXY", 20, 1, 1.0, "dolar", "Küresel dolar güçlenmesi (20 gün)"),
    ("TR", "fx", "P", "BRENT", 20, 1, 4.0, "petrol", "Petrolün cari açığa baskısı (20 gün)"),
    ("TR", "markets", "M", "XU100", 1, -1, 1.0, "borsa", "BIST 100 günlük düşüş"), ("TR", "markets", "M", "XU100", 5, -1, 2.0, "borsa", "BIST 100 5 günlük düşüş"),
    ("TR", "markets", "P", ("XBANK", "XU100"), 10, -1, 2.0, "banka", "Bankaların endekse göre zayıflaması (10 gün)"), ("TR", "markets", "P", ("TUR", "EEM"), 10, -1, 2.5, "yabancı", "Yabancının Türkiye'den ayrışması (10 gün)"),
    ("TR", "markets", "P", "VIX", 5, 1, 8.0, "küresel", "Küresel korku endeksinde yükseliş (5 gün)"), ("TR", "markets", "P", "EEM", 20, -1, 2.5, "gelişen", "Gelişen piyasalardan çıkış (20 gün)"),
    ("TR", "energy", "M", "BRENT", 5, 1, 2.5, "petrol", "Brent 5 günlük artış"), ("TR", "energy", "M", "TTF", 5, 1, 4.0, "gaz", "Avrupa gazı 5 günlük artış"),
    ("TR", "energy", "P", "BRENT", 20, 1, 5.0, "petrol", "Brent 20 günlük artış"), ("TR", "energy", "P", "TTF", 20, 1, 8.0, "gaz", "Avrupa gazı 20 günlük artış"), ("TR", "energy", "P", "WHEAT", 20, 1, 5.0, "gıda", "Buğday 20 günlük artış"),
    ("TR", "geo", "M", "GOLD", 5, 1, 1.5, "güvenli liman", "Altına güvenli liman talebi (5 gün)"), ("US", "geo", "M", "GOLD", 5, 1, 1.5, "güvenli liman", "Altına güvenli liman talebi (5 gün)"),
    ("TR", "trade", "P", "COPPER", 20, -1, 4.0, "bakır", "Bakırda düşüş: küresel talep zayıflıyor (20 gün)"), ("US", "trade", "P", "COPPER", 20, -1, 4.0, "bakır", "Bakırda düşüş: küresel talep zayıflıyor (20 gün)"),
    ("US", "trade", "M", "USDCNY", 5, 1, .5, "yuan", "Yuan zayıflaması (5 gün)"), ("US", "trade", "P", "USDCNY", 20, 1, .9, "yuan", "Yuan zayıflaması (20 gün)"),
    ("US", "fx", "M", "US10Y", 5, 1, .12, "faiz", "ABD 10 yıllık faizinde 5 günlük artış"), ("US", "fx", "P", "US10Y", 20, 1, .22, "faiz", "ABD 10 yıllık faizinde 20 günlük artış"),
    ("US", "fx", "P", "DXY", 20, 1, 1.2, "dolar", "Dolar endeksi 20 günlük artış"), ("US", "fx", "M", "MOVE", 5, 1, 6.0, "faiz", "Tahvil oynaklığında artış (5 gün)"),
    ("US", "markets", "M", "SPX", 1, -1, .7, "borsa", "S&P 500 günlük düşüş"), ("US", "markets", "M", "SPX", 5, -1, 1.5, "borsa", "S&P 500 5 günlük düşüş"), ("US", "markets", "M", "NDX", 5, -1, 2.0, "borsa", "Nasdaq 5 günlük düşüş"),
    ("US", "markets", "P", ("VIX", "VIX3M"), 0, 1, .05, "vade", "Kısa vadeli korku uzun vadeyi aşıyor (VIX/VIX3M)"), ("US", "markets", "P", ("HYG", "IEF"), 20, -1, 1.2, "kredi", "Kredi piyasasında riskten kaçış (20 gün)"),
    ("US", "markets", "P", ("KRE", "SPY"), 10, -1, 2.5, "banka", "Bölgesel bankaların zayıflaması (10 gün)"),
    ("US", "energy", "M", "BRENT", 5, 1, 2.5, "petrol", "Brent 5 günlük artış"), ("US", "energy", "M", "NATGAS", 5, 1, 6.0, "gaz", "ABD gazı 5 günlük artış"),
    ("US", "energy", "P", "BRENT", 20, 1, 5.0, "petrol", "Brent 20 günlük artış"), ("US", "energy", "P", "OVX", 10, 1, 8.0, "petrol", "Petrol oynaklığında artış (10 gün)"),
]
DIFF = {"US10Y"}
LEVEL_SIGNALS = [  # (odak, alan, bileşen, seri, alt, üst, etken, ad, birim)
    ("US", "markets", "M", "VIX", 18, 40, "borsa", "VIX seviyesi", ""), ("US", "fx", "M", "MOVE", 100, 180, "faiz", "MOVE tahvil oynaklığı seviyesi", ""), ("TR", "markets", "P", "VIX", 20, 40, "küresel", "VIX seviyesi", ""),
]


def sig(focus, dom, comp, score, factor, label, value, family, src, asof=None, url=None, **extra):
    return {"f": focus, "d": dom, "c": comp, "s": round(float(score), 1), "factor": factor, "label": label, "value": value, "family": family, "src": src, "asof": asof, "u": url, **extra}


def divergence(hist):
    """HYG/IEF'te 20 günlük bozulma ile VIX/VIX3M'de 10 günlük yükselişin geometrik ortalaması; yalnız S&P 252 günlük zirvesinin %3 yakınındayken."""
    d1, a = ratio(hist, "HYG", "IEF")
    d2, b = ratio(hist, "VIX", "VIX3M")
    days, s = arr(hist, "SPX")
    if a is None or b is None or s is None or min(len(a), len(b), len(s)) < 300:
        return None
    _, x = robust(-change(a, 20), 1.2)
    _, y = robust(change(b, 10, True), .03)
    near = s[-1] >= .97 * s[-252:].max()
    return days, [math.sqrt(x * y) if near else 0.0]


def stale(days, now):
    """Beş günden eski kapanış 'bugünkü piyasa' sayılmaz (uzun bayram tatilleri dahil makul sınır)."""
    return (now.date() - date.fromisoformat(days[-1])).days > 6


def market_signals(hist, now):
    out = []
    for f, d, c, key, n, sign, floor, factor, label in MARKET_SIGNALS:
        days, v = ratio(hist, *key) if isinstance(key, tuple) else arr(hist, key)
        if v is None or len(v) < 130 or stale(days, now):
            continue
        x = v if n == 0 else change(v, n, key in DIFF)
        _, s = robust(sign * x, floor)
        if s is None:
            continue
        val = fmt(v[-1], 2) if n == 0 else (sgn(x[-1], 2, " puan") if key in DIFF else sgn(x[-1]))
        out.append(sig(f, d, c, s, factor, label, val, "piyasa", "Yahoo Finance", days[-1]))
    g = divergence(hist)
    if g and not stale(g[0], now):
        out.append(sig("US", "markets", "P", g[1][-1], "ayrışma", "Deneysel: S&P zirveye yakınken kredi ve oynaklık birlikte bozuluyor", "var" if g[1][-1] >= 20 else "yok", "piyasa", "Yahoo Finance", g[0][-1]))
    for f, d, c, key, lo, hi, factor, label, unit in LEVEL_SIGNALS:
        days, v = arr(hist, key)
        if v is not None and not stale(days, now):
            out.append(sig(f, d, c, 100 * min(1, max(0, (v[-1] - lo) / (hi - lo))), factor, label, fmt(v[-1], 1) + unit, "piyasa", "Yahoo Finance", days[-1]))
    return out


# ------------------------------------------------------------------ makro ve yapısal sinyaller
def ramp(x, lo, hi):
    return 100 * min(1, max(0, (x - lo) / (hi - lo)))


def recession_prob(spread):
    """New York Fed probit modeli (Estrella-Mishkin katsayıları): 12 ay sonrasında durgunluk olasılığı."""
    return .5 * (1 + math.erf((-.5333 - .6330 * spread) / math.sqrt(2)))


def fresh(series, now, max_days):
    return bool(series) and (now.date() - date.fromisoformat(series[-1][0][:10])).days <= max_days


def macro_signals(cache, now):
    out, fred, t = [], cache.get("fred", {}), cache.get("tcmb", {})
    F = {k: v["p"] for k, v in fred.items()}
    if t.get("cpi"):
        m, yoy, mom = t["cpi"][-1]
        out.append(sig("TR", "fx", "V", ramp(yoy, 5, 60), "enflasyon", "Yıllık enflasyon", "%" + fmt(yoy), "resmî", "TCMB/TÜİK", m))
        ann = (np.prod([1 + r[2] / 100 for r in t["cpi"][-3:]]) ** 4 - 1) * 100
        out.append(sig("TR", "fx", "P", ramp(ann - yoy, 0, 25), "enflasyon", "Son 3 ayın yıllıklandırılmış enflasyonu", "%" + fmt(ann, 1), "resmî", "TCMB/TÜİK", m))
        if t.get("policy"):
            real = t["policy"][-1][1] - yoy
            for d in ("fx", "markets"):
                out.append(sig("TR", d, "V", ramp(-real, -6, 12), "reel faiz", "Reel politika faizi", sgn(real, 1, " puan"), "resmî", "TCMB", t["policy"][-1][0]))
    if t.get("reserves"):
        r = t["reserves"][-1]
        cover = (r["drains"] + r["swaps"]) / r["total"] if r["drains"] is not None and r["swaps"] is not None else None
        if cover is not None:
            out.append(sig("TR", "fx", "V", ramp(cover, .25, 1.0), "rezerv", "Bir yıl içinde rezervden çıkacak döviz / brüt rezerv", "%" + fmt(cover * 100, 0), "resmî", "TCMB", r["date"]))
        old = [x for x in t["reserves"] if 20 <= (date.fromisoformat(r["date"]) - date.fromisoformat(x["date"])).days <= 45]
        if not old:  # haftalık seri oluşana kadar en yakın ay sonu tablosu (en az 10 gün önce)
            old = [x for x in t["reserves"] if 10 <= (date.fromisoformat(r["date"]) - date.fromisoformat(x["date"])).days < 20]
        ch = None
        if old:
            base = min(old, key=lambda x: abs((date.fromisoformat(r["date"]) - date.fromisoformat(x["date"])).days - 28))
            gap = (date.fromisoformat(r["date"]) - date.fromisoformat(base["date"])).days
            ch, label, src, asof = (r["exgold"] / base["exgold"] - 1) * 100, f"Rezervde {gap} günlük değişim (altın hariç)", "TCMB", r["date"]
        elif fresh(F.get("TRESEGTRM052N"), now, 45):  # haftalık geçmiş birikene kadar kendi içinde tutarlı aylık seri
            m = F["TRESEGTRM052N"]
            ch, label, src, asof = (m[-1][1] / m[-2][1] - 1) * 100, "Döviz rezervinde aylık değişim (altın hariç)", "IMF/FRED", m[-1][0]
        if ch is not None:
            _, v = arr(cache.get("hist", {}), "USDTRY")
            quiet = v is not None and v[-1] / v[-21] - 1 < .02
            s = ramp(-ch, 2, 15)
            out.append(sig("TR", "fx", "P", s, "rezerv", label + (": kur sakinken rezerv eriyor" if s >= 35 and quiet else ""), sgn(ch), "resmî", src, asof))
    if fresh(F.get("TURLOLITOAASTSAM"), now, 120):
        v = [x[1] for x in F["TURLOLITOAASTSAM"]]
        s = ramp(100 - v[-1], -1, 2) * (1 if v[-1] < v[-4] else .5)
        out.append(sig("TR", "markets", "V", s, "büyüme", "OECD öncü göstergesi (100 altı ve düşüş: yavaşlama)", fmt(v[-1], 1), "resmî", "OECD/FRED", F["TURLOLITOAASTSAM"][-1][0]))
    if fresh(F.get("CPIAUCSL"), now, 100):
        v = [x[1] for x in F["CPIAUCSL"]]
        yoy = (v[-1] / v[-13] - 1) * 100
        out.append(sig("US", "fx", "V", ramp(yoy, 2, 7), "enflasyon", "ABD yıllık enflasyon", "%" + fmt(yoy, 1), "resmî", "BLS/FRED", F["CPIAUCSL"][-1][0]))
    if fresh(F.get("T10YIE"), now, 14):
        v = np.array([x[1] for x in F["T10YIE"]])
        _, s = robust(change(v, 20, True), .1)
        out.append(sig("US", "fx", "P", s or 0, "beklenti", "10 yıllık enflasyon beklentisinde 20 günlük artış", sgn(v[-1] - v[-21], 2, " puan"), "piyasa", "FRED", F["T10YIE"][-1][0]))
    if fresh(F.get("T10Y3M"), now, 14):
        v = np.mean([x[1] for x in F["T10Y3M"][-21:]])
        p = recession_prob(v)
        out.append(sig("US", "markets", "V", ramp(p, .1, .5), "durgunluk", "Getiri eğrisine göre 12 aylık durgunluk olasılığı", "%" + fmt(p * 100, 0), "resmî", "NY Fed modeli, FRED", F["T10Y3M"][-1][0]))
    if fresh(F.get("SAHMREALTIME"), now, 100):
        v = F["SAHMREALTIME"][-1][1]
        out.append(sig("US", "markets", "V", ramp(v, .1, .6), "istihdam", "Sahm kuralı (0,50 üstü: durgunluk)", fmt(v), "resmî", "FRED", F["SAHMREALTIME"][-1][0]))
    if fresh(F.get("ICSA"), now, 21):
        v = np.array([x[1] for x in F["ICSA"]])
        m4 = np.convolve(v, np.ones(4) / 4, "valid")
        up = (m4[-1] / m4[-52:].min() - 1) * 100
        out.append(sig("US", "markets", "P", ramp(up, 5, 30), "istihdam", "İşsizlik başvuruları, yıllık dibe göre (4 hafta ort.)", sgn(up), "resmî", "FRED", F["ICSA"][-1][0]))
    for sid, lo, hi, label in (("NFCI", -.4, .5, "Chicago Fed finansal koşullar"), ("STLFSI4", -.2, 2.0, "St. Louis Fed finansal stres")):
        if fresh(F.get(sid), now, 21):
            v = F[sid][-1][1]
            out.append(sig("US", "markets", "V", ramp(v, lo, hi), "finansal koşul", label, fmt(v), "resmî", "FRED", F[sid][-1][0]))
    if fresh(F.get("USEPUINDXD"), now, 14):
        v = np.array([x[1] for x in F["USEPUINDXD"]])
        m = np.convolve(v, np.ones(30) / 30, "valid")
        out.append(sig("US", "pol", "V", ramp(pct_rank(m), 40, 100), "belirsizlik", "Politika belirsizliği endeksi, 10 yıllık sıralama", "%" + fmt(pct_rank(m), 0) + " dilim", "resmî", "FRED", F["USEPUINDXD"][-1][0]))
        _, s = robust(change(np.convolve(v, np.ones(7) / 7, "valid"), 14, True), 25)
        out.append(sig("US", "pol", "P", s or 0, "belirsizlik", "Politika belirsizliğinde 2 haftalık artış", sgn(v[-7:].mean() - v[-21:-14].mean(), 0, ""), "resmî", "FRED", F["USEPUINDXD"][-1][0]))
    if fresh(F.get("EPUTRADE"), now, 120):
        v = np.array([x[1] for x in F["EPUTRADE"]])
        for f in C.FOCUS:
            out.append(sig(f, "trade", "V", ramp(pct_rank(v), 40, 100) * (1 if f == "US" else .7), "ticaret belirsizliği", "Ticaret politikası belirsizliği, tarihsel sıralama", "%" + fmt(pct_rank(v), 0) + " dilim", "resmî", "FRED", F["EPUTRADE"][-1][0]))
    fr = cache.get("fedreg", {})
    if fr.get("base"):
        r = fr["week"] / fr["base"]
        for f in C.FOCUS:
            out.append(sig(f, "trade", "P", ramp(r, 1.2, 3) * (1 if f == "US" else .5), "düzenleme", "ABD resmî gazetesinde yaptırım/tarife belgesi (7 gün, olağana oranı)", f"{fr['week']} belge ({fmt(r, 1)}×)", "resmî", "Federal Register", now.date().isoformat()))
    for f, key, d in (("TR", "BRENT", "energy"), ("TR", "TTF", "energy"), ("US", "BRENT", "energy"), ("US", "US10Y", "fx")):
        days, v = arr(cache.get("hist", {}), key)
        if v is not None:
            r = pct_rank(v)
            out.append(sig(f, d, "V", ramp(r, 40, 100) * (.7 if (f, d) == ("US", "energy") else 1), {"BRENT": "petrol", "TTF": "gaz", "US10Y": "faiz"}[key], f"{C.TICKERS[key][1]} seviyesi, 10 yıllık sıralama", f"{fmt(v[-1])} (%{fmt(r, 0)} dilim)", "piyasa", "Yahoo Finance", days[-1]))
    lv = cache.get("travel", {}).get("levels", {})
    if lv:
        for f, w in C.NEIGHBOR_WEIGHT.items():
            got = {k: next((v for n, v in lv.items() if n == k or n.startswith(k + " ") or k in n), None) for k in w}
            got = {k: v for k, v in got.items() if v}
            if got:
                s = sum(w[k] * (v - 1) / 3 * 100 for k, v in got.items()) / sum(w[k] for k in got)
                top = [k for k, v in got.items() if v == 4]
                out.append(sig(f, "geo", "V", s, "çevre", "Çevre ülkelerin seyahat uyarı düzeyi (ağırlıklı)", f"{len(top)}/{len(got)} ülke en yüksek düzeyde", "resmî", "ABD Dışişleri", now.date().isoformat()))
    kv = cache.get("kev", {}).get("v", [])
    if kv:
        d7, d30 = (now.date() - timedelta(days=7)).isoformat(), (now.date() - timedelta(days=30)).isoformat()
        yr = [v for v in kv if v[0] >= (now.date() - timedelta(days=365)).isoformat()]
        week, per = sum(v[0] >= d7 for v in kv), max(1, len(yr) / 52)
        rans = sum(1 for v in kv if v[0] >= d30 and v[4])
        for f in C.FOCUS:
            out.append(sig(f, "cyber", "P", ramp(week / per, 1.2, 4), "açıklar", "Aktif istismar edilen yeni açıklar (7 gün)", f"{week} açık ({fmt(week / per, 1)}×)", "resmî", "CISA", now.date().isoformat(), "https://www.cisa.gov/known-exploited-vulnerabilities-catalog"))
            out.append(sig(f, "cyber", "V", ramp(rans, 1, 10), "fidye", "Fidye yazılımında kullanılan yeni açıklar (30 gün)", str(rans), "resmî", "CISA", now.date().isoformat(), "https://www.cisa.gov/known-exploited-vulnerabilities-catalog"))
    return out


# ------------------------------------------------------------------ afet sinyalleri
US_BOX = [(24, 50, -125, -66, 1.0), (51, 72, -170, -129, .5), (18, 23, -161, -154, .7), (17.5, 18.8, -67.5, -65, .7)]


def hazard_signals(live, now):
    out, ts = [], now.timestamp()
    if live.get("quakes") is not None:
        best = {f: None for f in C.FOCUS}
        feeds = {q["feed"] for q in live["quakes"] if "feed" in q}
        for q in live["quakes"]:
            if "feed" in q:
                continue
            where = {"TR": 1.0 if 35.7 <= q["lat"] <= 42.3 and 25.6 <= q["lon"] <= 44.9 else 0,
                     "US": max([w for a, b, c, d, w in US_BOX if a <= q["lat"] <= b and c <= q["lon"] <= d] or [0])}
            raw = float(np.interp(q["mag"], [4, 4.5, 5, 5.5, 6, 6.5, 7], [0, 10, 28, 45, 66, 85, 100]))
            for f, w in where.items():
                s = raw * w * (.5 if q["depth"] > 100 else 1) * 2 ** (-(ts - q["ts"]) / 3600 / 60)
                if best[f] is None or s > best[f][0]:
                    best[f] = (s, q)
        for f, b in best.items():
            if b and b[0] > 0:
                q = b[1]
                out.append(sig(f, "disaster", "E", b[0], "deprem", f"M{fmt(q['mag'], 1)} deprem: {q['place'][:70]}", datetime.fromtimestamp(q["ts"], timezone(timedelta(hours=3))).strftime("%d.%m %H:%M"), "resmî", q["src"], url=q["u"], official=True))
            elif "USGS" in feeds or f == "TR":  # EMSC sorgusu yalnız Türkiye çevresini kapsar; ABD için "deprem yok" dedirtmez
                out.append(sig(f, "disaster", "E", 0, "deprem", "Kayda değer deprem yok (son 7 gün)", "—", "resmî", "USGS, EMSC", official=True))
    names = {"TR": ("Türkiye", "Turkey", "Turkiye"), "US": ("United States",)}
    for g in live.get("gdacs") or []:
        for f, nm in names.items():
            if any(n in g["country"] for n in nm) and g["level"] in ("Orange", "Red") and g["type"] != "EQ":
                s = (90 if g["level"] == "Red" else 60) * 2 ** (-max(0, ts - g["ts"]) / 3600 / 96)
                out.append(sig(f, "disaster", "E", s, "gdacs:" + g["type"], g["t"], "Kırmızı" if g["level"] == "Red" else "Turuncu", "resmî", "GDACS", url=g["u"] if g["u"].startswith("http") else None, official=True))
    if live.get("nws") is not None:
        ext = [a for a in live["nws"] if a["severity"] == "Extreme"]
        kinds = sorted({a["event"] for a in ext})
        out.append(sig("US", "disaster", "P", min(65, 13 * math.log2(1 + len(ext))), "hava", "Aşırı düzey hava uyarıları" + (": " + ", ".join(kinds[:3]) if kinds else ""), f"{len(ext)} uyarı", "resmî", "NWS", now.date().isoformat(), "https://www.weather.gov/", official=True))
    sp = live.get("space")
    if sp:
        for f in C.FOCUS:
            out.append(sig(f, "cyber", "M", ramp(max(sp["now"], sp["next"]), 1, 5), "uzay havası", "Jeomanyetik fırtına (şebeke ve uydu riski)", f"G{max(sp['now'], sp['next'])}", "resmî", "NOAA", now.date().isoformat(), "https://www.swpc.noaa.gov/"))
    return out


def event_signals(evs, now):
    out = []
    for e in evs:
        for d in e["domains"]:
            for f in C.FOCUS:
                s = EV.score(e, f, d, now)
                if s >= 4:
                    out.append(sig(f, d, e["comp"], s, "olay:" + e["country"], f"{e['name']} · {C.COUNTRIES[e['country']][0]}", f"24 saatte {e['n24']} bağımsız kaynak", "haber", e["links"][0]["s"], datetime.fromtimestamp(e["ts"], timezone.utc).isoformat(timespec="minutes"), e["links"][0]["u"], ev=e["id"], title=e["title"], official=e["official"]))
    return out


# ------------------------------------------------------------------ birleştirme
def combine(sigs):
    """Aynı etkenin sinyallerinden en yükseği; bağımsız etkenler 0.7/0.2/0.1 ile toplanır."""
    top = {}
    for s in sigs:
        if s["factor"] not in top or s["s"] > top[s["factor"]]["s"]:
            top[s["factor"]] = s
    order = sorted(top.values(), key=lambda s: -s["s"])[:3]
    return sum(k * s["s"] for k, s in zip((.7, .2, .1), order)), order


def domain_score(focus, dom, sigs, news_ok=True):
    W = C.WEIGHTS_SHOCK if dom in C.SHOCK_DOMAINS else C.WEIGHTS
    mine = [s for s in sigs if s["f"] == focus and s["d"] == dom]
    comp, contrib = {}, []
    for c in "VPME":
        part = [s for s in mine if s["c"] == c]
        if part or (c == "E" and news_ok):  # haber taraması yapıldıysa olay yokluğu bilgidir; diğer bileşenlerde boşluk veri eksiğidir
            comp[c], order = combine(part)
            contrib += [(W[c] * k * s["s"], s) for k, s in zip((.7, .2, .1), order)]
    total_w = sum(W[c] for c in comp)
    weighted = sum(W[c] * v for c, v in comp.items()) / total_w
    peak = {c: max((s["s"] for s in mine if s["c"] == c), default=0) for c in "PME"}
    options = {"ağırlıklı": weighted, "E": .9 * peak["E"], "P": .75 * peak["P"], "M": .8 * peak["M"]}
    rule = max(options, key=options.get)
    score = options[rule]
    contrib = [[round(v / total_w, 1), s] for v, s in contrib if v > .2]
    if rule != "ağırlıklı":  # tek güçlü sinyal puanı taşıyorsa "neden" listesinde ilk sırada görünsün
        lead = max((s for s in mine if s["c"] == rule), key=lambda s: s["s"])
        contrib = [[round(score, 1), lead]] + [x for x in contrib if x[1] is not lead]
        contrib[0].append("taşıyıcı")
        order = contrib[:1] + sorted(contrib[1:], key=lambda x: -x[0])
    else:
        order = sorted(contrib, key=lambda x: -x[0])
    strong = [s for s in mine if s["s"] >= 35]
    fam = {s["family"] for s in strong}
    official = any(s.get("official") for s in strong)
    return {"score": round(min(100, score), 1), "comp": {c: round(v, 1) for c, v in comp.items()}, "rule": rule, "why": order[:6],
            "families": sorted(fam), "confirmed": len(fam) >= 2 or official, "cause": order[0][1]["factor"] if order else None, "coverage": round(total_w, 2)}


def country_score(doms):
    ranked = sorted(doms.items(), key=lambda kv: -kv[1]["score"])
    picked, causes = [], set()
    for k, v in ranked:
        if v["cause"] not in causes:  # aynı kök neden iki alanda iki kez sayılmaz
            picked.append((k, v["score"]))
            causes.add(v["cause"])
    s = [x[1] for x in picked[:3]] + [0, 0, 0]
    return round(min(100, max(.85 * s[0], .60 * s[0] + .25 * s[1] + .15 * s[2])), 1), [k for k, _ in picked[:3]]


def assess(cache, live, evs, now, news_ok=True):
    sigs = market_signals(cache.get("hist", {}), now) + macro_signals(cache, now) + hazard_signals(live, now) + event_signals(evs, now)
    out = {}
    for f in C.FOCUS:
        doms = {d: domain_score(f, d, sigs, news_ok) for d in C.DOMAINS}
        score, top = country_score(doms)
        out[f] = {"score": score, "top": top, "domains": doms}
    return out, sigs
