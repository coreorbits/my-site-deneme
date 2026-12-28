"""Kural tabanlı Türkçe özet ve takvim. Yapay zekâ gerekmez; varsa site/data/brief.json ayrıca gösterilir."""
from datetime import date, datetime, timedelta, timezone

from . import config as C
from .engine import fmt

IST = timezone(timedelta(hours=3))


def reason(sig):
    if sig.get("title"):
        return f"{sig['label']}: “{sig['title']}”"
    return f"{sig['label']} ({sig['value']})"


def headline(result, prev):
    """En önemli gelişme: önce son 24 saatte en çok yükselen, yoksa en yüksek alan."""
    rows = []
    for f, res in result.items():
        for d, x in res["domains"].items():
            old = prev.get(f"{f}-{d}")
            rows.append((x["score"] - old if old is not None else 0, x["score"], f, d, x))
    rise = max(rows, key=lambda r: r[0])
    pick = rise if rise[0] >= 8 and rise[1] >= 30 else max(rows, key=lambda r: r[1])
    delta, score, f, d, x = pick
    text = f"{C.FOCUS[f]} için öne çıkan alan {C.DOMAINS[d].lower()}: puan {round(score)}/100"
    if delta >= 8:
        text += f", son 24 saatte {round(delta)} puan yükseldi"
    if x["why"]:
        text += f". Başlıca neden: {reason(x['why'][0][1])}"
    return {"f": f, "d": d, "text": text.rstrip(".") + ".", "delta": round(delta, 1), "u": x["why"][0][1].get("u") if x["why"] else None}


def country_text(f, res, hist):
    top = [d for d in res["top"] if res["domains"][d]["score"] >= 20][:2]
    if not top:
        return f"{C.FOCUS[f]} için belirgin bir baskı görünmüyor."
    parts = [f"{C.DOMAINS[d].lower()} ({round(res['domains'][d]['score'])})" for d in top]
    s = f"Baskının yoğunlaştığı alanlar: {' ve '.join(parts)}."
    calm = [C.DOMAINS[d].lower() for d, x in res["domains"].items() if x["score"] < 15]
    if calm:
        s += f" Sakin görünenler: {', '.join(calm[:3])}."
    return s


TITLES = {"FOMC Meeting Minutes": "Fed toplantı tutanakları", "Federal Funds Rate": "Fed faiz kararı", "Non-Farm Employment Change": "ABD tarım dışı istihdam", "Unemployment Rate": "ABD işsizlik oranı",
          "CPI m/m": "ABD aylık enflasyon", "CPI y/y": "ABD yıllık enflasyon", "Core CPI m/m": "ABD çekirdek enflasyon", "Unemployment Claims": "ABD haftalık işsizlik başvuruları", "FOMC Statement": "Fed karar metni",
          "Core PCE Price Index m/m": "ABD çekirdek PCE enflasyonu", "Retail Sales m/m": "ABD perakende satışlar", "ISM Manufacturing PMI": "ABD ISM imalat endeksi", "ISM Services PMI": "ABD ISM hizmet endeksi", "Bank Holiday": "Resmî tatil",
          "President Trump Speaks": "Trump konuşması", "PPI m/m": "ABD üretici fiyatları", "Main Refinancing Rate": "Avrupa Merkez Bankası faiz kararı", "JOLTS Job Openings": "ABD açık iş sayısı", "Prelim GDP q/q": "ABD büyüme (öncü)", "Advance GDP q/q": "ABD büyüme (ilk)"}


def calendar(cache, live, now, days=45):
    out, today = [], now.astimezone(IST).date()

    def add(d, f, title, kind, at=None, est=False):
        if today <= d <= today + timedelta(days=days):
            out.append({"date": d.isoformat(), "time": at, "f": f, "title": title, "kind": kind, "est": est})
    for s in cache.get("tcmb", {}).get("ppk", []):
        add(date.fromisoformat(s), "TR", "TCMB faiz kararı (PPK)", "yüksek", "14:00")
    for s in cache.get("fomc", {}).get("dates", []):
        add(date.fromisoformat(s) + timedelta(days=0), "US", "Fed faiz kararı (FOMC)", "yüksek", "akşam")
    for k in range(3):  # TÜİK TÜFE'yi ayın 3'ünde, hafta sonuna gelirse izleyen iş gününde açıklar
        y, m = today.year + (today.month - 1 + k) // 12, (today.month - 1 + k) % 12 + 1
        d = date(y, m, 3)
        while d.weekday() > 4:
            d += timedelta(days=1)
        add(d, "TR", "TÜİK enflasyon verisi", "yüksek", "10:00", True)
    for e in live.get("calendar") or []:
        try:
            t = datetime.fromisoformat(e["at"]).astimezone(IST)
        except ValueError:
            continue
        if t < now - timedelta(hours=1) or e["title"] in ("Federal Funds Rate",):
            continue
        name = TITLES.get(e["title"], e["title"])
        if e["cur"] != "USD":
            name = {"EUR": "Euro bölgesi", "CNY": "Çin", "JPY": "Japonya"}[e["cur"]] + ": " + name
        add(t.date(), "US" if e["cur"] == "USD" else "DÜNYA", name, "yüksek" if e["impact"] == "High" else "orta", t.strftime("%H:%M"))
    return sorted(out, key=lambda x: (x["date"], x["time"] or "99"))


def triggers(result, hist):
    """Hangi hareket seviyeyi yükseltir: kullanıcıya somut izleme eşikleri."""
    import numpy as np

    from .engine import arr, change
    out = []
    for f, key, n, sign, text in (("TR", "USDTRY", 5, 1, "Dolar/TL"), ("TR", "XU100", 5, -1, "BIST 100"), ("TR", "BRENT", 5, 1, "Brent"), ("US", "SPX", 5, -1, "S&P 500"), ("US", "US10Y", 5, 1, "ABD 10 yıllık faizi")):
        _, v = arr(hist, key)
        if v is None:
            continue
        diff = key == "US10Y"
        ref = change(v, n, diff)[-505:-1] * sign
        med = np.median(ref)
        spread = max(1.4826 * np.median(np.abs(ref - med)), {"USDTRY": .8, "XU100": 2.0, "BRENT": 2.5, "SPX": 1.5, "US10Y": .12}[key])
        need = med + spread * (.5 + 3.5 * 55 / 80)  # M bileşeni 0,8 ağırlıkla 'Uyarı' eşiğine (55) ulaşsın
        level = v[-6] + sign * need if diff else v[-6] * (1 + sign * need / 100)
        out.append({"f": f, "text": text, "dir": "üstü" if sign > 0 else "altı", "level": fmt(level, 0 if level > 1000 else 2), "last": fmt(v[-1], 0 if v[-1] > 1000 else 2), "gap": round(float(level - v[-1] if diff else (level / v[-1] - 1) * 100), 2 if diff else 1), "diff": diff})
    return out
