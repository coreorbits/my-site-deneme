"""Toplayıcılar. Her biri ham veriyi döndürür; başarısızlık None'dır ve net.HEALTH'e yazılır."""
import csv
import io
import re
import time
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from html import unescape

import feedparser

from . import config as C
from .net import fail, get, get_json, pmap

MONTHS_TR = {m: i + 1 for i, m in enumerate("Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık".split())}
TCMB = "https://www.tcmb.gov.tr/wps/wcm/connect/TR/TCMB+TR/Main+Menu"


def text_of(html_bytes):
    s = html_bytes.decode("utf-8", "ignore")
    s = re.sub(r"<(script|style).*?</\1>", " ", s, flags=re.S | re.I)
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", s)))


# ------------------------------------------------------------------ piyasalar
FX_KEYS = {"USDTRY", "EURTRY", "USDCNY", "USDJPY"}


def clean(points, key=""):
    """Birim değişikliklerini düzeltir. Tek günlük sıçrama yalnız kur serilerinde (Yahoo'nun bilinen hatalı baskıları) silinir;
    VIX gibi serilerde gerçek bir sıçrama olabileceği için dokunulmaz. Son gün hiçbir zaman silinmez."""
    pts = [[d, v] for d, v in points if v is not None and v > 0]
    for i in range(len(pts) - 1, 0, -1):  # paydadan sıfır atma gibi 50 kattan büyük sıçrama
        ratio = pts[i - 1][1] / pts[i][1]
        if ratio > 50 or ratio < 0.02:
            for p in pts[:i]:
                p[1] /= ratio
    out = []
    for i, (d, v) in enumerate(pts):
        if key in FX_KEYS and 0 < i < len(pts) - 1:
            a, b = pts[i - 1][1], pts[i + 1][1]
            if abs(v / a - 1) > .12 and abs(v / b - 1) > .12 and abs(a / b - 1) < .03 and (v > a) == (v > b):
                continue
        out.append([d, v])
    return out


def yahoo(key, rng):
    sym = urllib.parse.quote(C.TICKERS[key][0])
    j = get_json(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range={rng}&interval=1d", f"yahoo:{key}", ua="Mozilla/5.0", tries=3)
    try:
        r = j["chart"]["result"][0]
        off = r["meta"].get("gmtoffset", 0)
        closes = r["indicators"]["quote"][0]["close"]
        pts = {}
        for t, v in zip(r["timestamp"], closes):
            if v is not None:
                pts[datetime.fromtimestamp(t + off, timezone.utc).date().isoformat()] = float(v)
        return {"points": sorted(pts.items()), "time": r["meta"].get("regularMarketTime")}
    except (TypeError, KeyError, IndexError):
        if j is not None:
            fail(f"yahoo:{key}", "beklenmeyen yanıt")
        return None


def markets(hist, now):
    """hist: {key: {"p": [[gün, kapanış]...], "t": son işlem zamanı}}; yerinde güncellenir. İlk seferde 10 yıl, sonra 1 ay çeker."""
    def one(key):
        old = hist.get(key)
        full = not old or len(old["p"]) < 200 or now.timestamp() - old.get("full", 0) > 7 * 86400
        got = yahoo(key, "10y" if full else "1mo")
        if not got or not got["points"]:
            return
        if full:
            merged = dict(got["points"])
        else:
            merged = {d: v for d, v in old["p"]}
            merged.update(got["points"])
        hist[key] = {"p": clean(sorted(merged.items()), key), "t": got["time"], "full": now.timestamp() if full else old["full"]}
    pmap(one, C.TICKERS, 6)


# ------------------------------------------------------------------ makro
def fred(cache, now):
    def one(sid):
        old = cache.get(sid)
        if old and now.timestamp() - old["at"] < 6 * 3600:
            return
        body = get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}", f"fred:{sid}", ua="curl/8.7.1", tries=2)
        if not body:
            return
        rows = []
        for row in list(csv.reader(io.StringIO(body.decode("utf-8", "ignore"))))[1:]:
            try:
                rows.append([row[0], float(row[1])])
            except (ValueError, IndexError):
                continue
        if rows:
            cache[sid] = {"p": rows[-3000:], "at": now.timestamp()}
        else:
            fail(f"fred:{sid}", "boş seri")
    pmap(one, C.FRED, 4)


def parse_cpi(text):
    rows = re.findall(r"\b(\d{2})-(\d{4}) (-?\d+\.\d+) (-?\d+\.\d+)", text)
    return sorted([f"{y}-{m}", float(a), float(b)] for m, y, a, b in rows)


def parse_policy(text):
    out = []
    for d, m, y, v in re.findall(r"(\d\d)\.(\d\d)\.(\d{2,4})\s+[-\d,.]+\s+(\d+[.,]\d+)", text):
        y = int(y) + (2000 if len(y) == 2 else 0)
        try:
            out.append([date(y, int(m), int(d)).isoformat(), float(v.replace(",", "."))])
        except ValueError:
            continue
    return sorted(out)


def parse_reserves(text, ounce=None):
    """TCMB rezerv tablosu (haftalık ve ay sonu). PDF'te sayılar etiketlerden kopuk geldiği için iki sağlama yapılır:
    toplam = döviz + altın + SDR + IMF özdeşliği ve altının ons başına değerinin piyasa fiyatına (ounce) yakınlığı."""
    m = re.search(r"\(Milyon ABD Doları\)\s*(?:(\d\d)\.(\d\d)\.(\d{4})|(%s) (\d{4}))" % "|".join(MONTHS_TR), text)
    oz = [int(x.replace(",", "")) for x in re.findall(r"(?m)^\s*(\d{1,3},\d{3})\s*$", text)]  # bin ons
    nums = {int(n.replace(".", "")) for n in re.findall(r"(?m)^\s*(\d{1,3}(?:\.\d{3})*)\s*$", text)}
    if not m or not oz:
        return None
    if m[1]:
        day = date(int(m[3]), int(m[2]), int(m[1]))
    else:
        y, mo = int(m[5]), MONTHS_TR[m[4]]
        day = date(y + mo // 12, mo % 12 + 1, 1) - timedelta(days=1)
    found = []
    big, sdrs, imfs = [n for n in nums if n > 5000], [n for n in nums if 1000 <= n <= 20000], [n for n in nums if 50 <= n <= 500]
    for gold in big:
        price = gold * 1000 / oz[0]
        if not 500 < price < 20000 or (ounce and abs(price / ounce - 1) > .25):
            continue
        for fx in big:
            for sdr in sdrs:
                for imf in imfs:
                    total = gold + fx + sdr + imf
                    hit = next((t for t in (total - 1, total, total + 1) if t in nums), None)
                    if hit and len({gold, fx, sdr}) == 3 and fx > sdr:
                        found.append((abs(price - (ounce or price)), hit, gold, fx))
    if not found or len({f[2:] for f in found if f[0] == min(found)[0]}) != 1:
        return None
    _, total, gold, fx = min(found)
    drains = re.search(r"Döviz kredileri, menkul kıymetler ve mevduatlar\s+(-?[\d.]+)", text)
    swaps = re.search(r"\(a\)\s+Açık pozisyonlar\s+\(-\)\s+(-?[\d.]+)", text)
    value = lambda x: abs(int(x[1].replace(".", ""))) if x else None
    return {"date": day.isoformat(), "total": total, "gold": gold, "fx": fx, "exgold": total - gold, "drains": value(drains), "swaps": value(swaps)}


def tcmb(cache, now, ounce=None):
    """Enflasyon, politika faizi, PPK takvimi, haftalık rezervler. 6 saatte bir yenilenir."""
    if now.timestamp() - cache.get("at", 0) < 6 * 3600 and not cache.get("incomplete"):
        return
    year = now.astimezone(timezone(timedelta(hours=3))).year
    urls = {
        "cpi": f"{TCMB}/Istatistikler/Enflasyon+Verileri/Tuketici+Fiyatlari",
        "policy": f"{TCMB}/Temel+Faaliyetler/Para+Politikasi/Merkez+Bankasi+Faiz+Oranlari/1+Hafta+Repo",
        "ppk0": f"{TCMB}/Temel+Faaliyetler/Para+Politikasi/PPK/{year}", "ppk1": f"{TCMB}/Temel+Faaliyetler/Para+Politikasi/PPK/{year + 1}",
        "res": f"{TCMB}/Istatistikler/Odemeler+Dengesi+ve+Ilgili+Istatistikler/Uluslararasi+Rezervler+ve+Doviz+Likiditesi",
    }
    raw = dict(zip(urls, pmap(lambda k: get(urls[k], f"tcmb:{k}"), urls, 5)))
    ok = True
    for key, parser in (("cpi", parse_cpi), ("policy", parse_policy)):
        rows = parser(text_of(raw[key])) if raw[key] else []
        if len(rows) >= 6:
            cache[key] = rows
        else:
            ok = False
            if raw[key]:
                fail(f"tcmb:{key}", "tablo okunamadı")
    meetings = set()
    for key in ("ppk0", "ppk1"):
        if raw[key]:
            days = [date(int(y), MONTHS_TR[mo], int(d)).isoformat() for d, mo, y in
                    re.findall(r"(\d{1,2}) (" + "|".join(MONTHS_TR) + r") (20\d\d)", text_of(raw[key]))]
            meetings.update(days[::2])  # tablo: karar günü, özet günü, karar günü, ...
    if meetings:
        cache["ppk"] = sorted(meetings)
    if raw["res"]:
        page = unescape(raw["res"].decode("utf-8", "ignore"))
        # haftalık (RTyyyymmdd) ve ay sonu (RTyyyymm) tabloları: ikisi de okunur ki değişim aynı kaynaktan hesaplansın
        links = {m[2]: m[1] for m in re.finditer(r'href="(/wps/wcm/connect/[^"]+/RT(\d{6,8})TR\.pdf[^"]*)"', page)}
        hist = {r["date"]: r for r in cache.get("reserves", [])}
        done = cache.setdefault("res_seen", [])
        for tag in sorted(links)[-4:]:
            if tag in done:
                continue
            pdf = get("https://www.tcmb.gov.tr" + links[tag].replace(" ", "%20"), f"tcmb:rezerv:{tag}")
            if not pdf:
                continue
            try:
                import pypdf
                parsed = parse_reserves("\n".join(p.extract_text() or "" for p in pypdf.PdfReader(io.BytesIO(pdf)).pages), ounce)
            except Exception as e:
                parsed = None
                fail(f"tcmb:rezerv:{tag}", type(e).__name__)
            if parsed:
                hist[parsed["date"]] = parsed
                done.append(tag)
            else:
                fail(f"tcmb:rezerv:{tag}", "rezerv özdeşliği doğrulanamadı")
        cache["reserves"] = [hist[k] for k in sorted(hist)][-160:]
        cache["res_seen"] = done[-40:]
    cache["at"] = now.timestamp()
    cache["incomplete"] = not ok or not cache.get("reserves")


# ------------------------------------------------------------------ takvim
def fomc_dates(cache, now):
    if now.timestamp() - cache.get("at", 0) < 3 * 86400:
        return
    body = get("https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm", "fed:takvim")
    if not body:
        return
    text, out = text_of(body), []
    names = "January February March April May June July August September October November December".split()
    for block in re.finditer(r"(20\d\d) FOMC Meetings(.*?)(?=20\d\d FOMC Meetings|$)", text):
        for mon, d1, d2 in re.findall(r"\b((?:%s)(?:/(?:%s))?) (\d{1,2})-(\d{1,2})\*?" % ("|".join(names + [n[:3] for n in names]), "|".join(names + [n[:3] for n in names])), block[2].split("Note: A two-day")[0]):
            last = mon.split("/")[-1][:3]
            month = [n[:3] for n in names].index(last) + 1
            try:
                out.append(date(int(block[1]), month, int(d2)).isoformat())
            except ValueError:
                continue
    if out:
        cache.update(dates=sorted(set(out)), at=now.timestamp())
    else:
        fail("fed:takvim", "takvim okunamadı")


def econ_calendar(cache, now):
    if now.timestamp() - cache.get("at", 0) < 4 * 3600:  # kaynak sık isteği sınırlıyor
        return cache["v"]
    j = get_json("https://nfs.faireconomy.media/ff_calendar_thisweek.json", "takvim:ekonomi")
    out = []
    for e in j or []:
        if e.get("country") in ("USD", "EUR", "CNY", "JPY") and e.get("impact") in ("High", "Medium"):
            out.append({"at": e["date"], "cur": e["country"], "title": str(e.get("title", ""))[:120], "impact": e["impact"], "forecast": e.get("forecast"), "previous": e.get("previous")})
    if j is None:
        return cache.get("v") if now.timestamp() - cache.get("at", 0) < 48 * 3600 else None
    cache.update(at=now.timestamp(), v=out)
    return out


# ------------------------------------------------------------------ haberler
def parse_feed(body):
    d = feedparser.parse(body)
    out = []
    for e in d.entries[:100]:
        title = re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", e.get("title", "")))).strip()
        link = e.get("link", "")
        if not title or not link.startswith(("http://", "https://")):
            continue
        t = e.get("published_parsed") or e.get("updated_parsed")
        ts = datetime(*t[:6], tzinfo=timezone.utc).timestamp() if t else None
        src = (e.get("source") or {}).get("title") if isinstance(e.get("source"), dict) else None
        out.append({"t": title[:260], "u": link[:900], "ts": ts, "src": src})
    return out


def news(now, undated):
    """undated: tarihsiz öğelerin ilk görülme zamanı; her taramada yeniden taze sayılmasınlar."""
    jobs = [("feed", f) for f in C.FEEDS] + [("gn", q) for q in C.GNEWS]

    def one(job):
        kind, x = job
        if kind == "feed":
            fid, name, url, country, official = x
            body = get(url, f"haber:{fid}", timeout=12)
            items = parse_feed(body) if body else []
            if body and not items:
                fail(f"haber:{fid}", "içerik okunamadı")
            for i in items:
                i.update(src=name, country=country, official=official)
        else:
            lang, q = x
            loc = "hl=tr&gl=TR&ceid=TR:tr" if lang == "tr" else "hl=en-US&gl=US&ceid=US:en"
            body = get(f"https://news.google.com/rss/search?q={urllib.parse.quote('(' + q + ') when:1d')}&{loc}", f"gnews:{lang}:{q[:28]}", timeout=12)
            items = parse_feed(body) if body else []
            for i in items:
                if i["src"] and i["t"].endswith(" - " + i["src"]):
                    i["t"] = i["t"][: -len(i["src"]) - 3]
                i.update(src=i["src"] or "Google News", country="TR" if lang == "tr" else None, official=False, gn=True)
        return items

    cut, out, seen = now.timestamp() - 72 * 3600, [], set()
    for items in pmap(one, jobs, 14):
        for i in items:
            ts = i["ts"] or undated.setdefault(i["u"][:300], now.timestamp() - 6 * 3600)
            if ts < cut:
                continue
            i["ts"] = min(ts, now.timestamp())
            key = (i["src"], i["t"].lower())
            if key not in seen:
                seen.add(key)
                out.append(i)
    for u in [u for u, t in undated.items() if t < now.timestamp() - 10 * 86400]:
        del undated[u]
    return out


# ------------------------------------------------------------------ tehlikeler ve resmî uyarılar
def quakes():
    j = get_json("https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_week.geojson", "usgs")
    k = get_json("https://www.seismicportal.eu/fdsnws/event/1/query?limit=100&format=json&minlat=35&maxlat=42.5&minlon=25&maxlon=45&minmag=4", "emsc")
    if j is None and k is None:
        return None
    out = [{"feed": n} for n, x in (("USGS", j), ("EMSC", k)) if x is not None]
    for f in (j or {}).get("features", []):
        p, g = f["properties"], f["geometry"]["coordinates"]
        out.append({"mag": p["mag"], "place": p["place"] or "", "ts": p["time"] / 1000, "lon": g[0], "lat": g[1], "depth": g[2] or 10, "u": p["url"], "src": "USGS", "alert": p.get("alert")})
    for f in (k or {}).get("features", []):
        p = f["properties"]
        ts = datetime.fromisoformat(p["time"].replace("Z", "+00:00")).timestamp()
        if any("mag" in o and abs(o["ts"] - ts) < 60 and abs(o["lat"] - p["lat"]) < 1 for o in out):
            continue
        out.append({"mag": p["mag"], "place": p.get("flynn_region", "").title(), "ts": ts, "lon": p["lon"], "lat": p["lat"], "depth": p.get("depth") or 10, "u": f"https://www.seismicportal.eu/eventdetails.html?unid={urllib.parse.quote(str(p.get('unid', '')))}", "src": "EMSC", "alert": None})
    return out


def gdacs():
    body = get("https://www.gdacs.org/xml/rss.xml", "gdacs")
    if not body:
        return None
    out = []
    for e in feedparser.parse(body).entries:
        t = e.get("published_parsed")
        out.append({"t": e.get("title", "")[:220], "u": e.get("link", ""), "ts": datetime(*t[:6], tzinfo=timezone.utc).timestamp() if t else 0,
                    "level": e.get("gdacs_alertlevel", ""), "country": e.get("gdacs_country", ""), "type": e.get("gdacs_eventtype", ""), "current": e.get("gdacs_iscurrent", "true")})
    return out


def nws():
    j = get_json("https://api.weather.gov/alerts/active?severity=Extreme,Severe&status=actual", "nws")
    if j is None:
        return None
    return [{"event": f["properties"]["event"], "area": (f["properties"]["areaDesc"] or "")[:160], "severity": f["properties"]["severity"], "urgency": f["properties"]["urgency"], "until": f["properties"].get("ends") or f["properties"].get("expires")} for f in j.get("features", [])]


def kev(cache, now):
    if now.timestamp() - cache.get("at", 0) < 6 * 3600:
        return
    j = get_json("https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json", "cisa")
    if j:
        cache.update(at=now.timestamp(), v=[[v["dateAdded"], v["cveID"], v["vendorProject"], v["product"], v.get("knownRansomwareCampaignUse") == "Known"] for v in j["vulnerabilities"]])


def travel(cache, now):
    if now.timestamp() - cache.get("at", 0) < 12 * 3600:
        return
    body = get("https://travel.state.gov/_res/rss/TAsTWs.xml", "seyahat_uyarilari")
    lv = {}
    for e in feedparser.parse(body).entries if body else []:
        m = re.match(r"(.+?)\s*(?:Travel Advisory)?\s*[-–:]\s*(?:Travel Advisory)?\s*Level (\d)", e.get("title", ""))
        if m:
            lv[m[1].strip()] = int(m[2])
    if len(lv) > 100:
        cache.update(at=now.timestamp(), levels=lv)
    elif body:
        fail("seyahat_uyarilari", f"yalnız {len(lv)} ülke okundu")


def space_weather():
    j = get_json("https://services.swpc.noaa.gov/products/noaa-scales.json", "noaa_uzay")
    try:
        return {"now": int(j["0"]["G"]["Scale"] or 0), "next": max(int(j[k]["G"]["Scale"] or 0) for k in ("1", "2", "3"))}
    except (TypeError, KeyError, ValueError):
        return None


def tariffs_docs(cache, now):
    """Federal Register: son 7 gün ile önceki 12 haftanın yaptırım/tarife belge sayısı."""
    if now.timestamp() - cache.get("at", 0) < 6 * 3600:
        return
    d = now.date()

    def count(a, b, term):
        q = urllib.parse.urlencode({"per_page": 1, "conditions[term]": term, "conditions[publication_date][gte]": a.isoformat(), "conditions[publication_date][lte]": b.isoformat()})
        j = get_json("https://www.federalregister.gov/api/v1/documents.json?" + q, "federal_register")
        return None if j is None else j.get("count", 0)
    term = '"sanctions" | "tariff" | "export controls"'
    week = count(d - timedelta(days=7), d, term)
    base = count(d - timedelta(days=91), d - timedelta(days=8), term)
    if week is not None and base is not None:
        cache.update(at=now.timestamp(), week=week, base=base / 12)


def manifold(cache, now):
    if now.timestamp() - cache.get("at", 0) < 3 * 3600:
        return
    found, year = {}, now.timestamp() + 400 * 86400

    def one(term):
        q = urllib.parse.urlencode({"term": term, "limit": 25, "filter": "open", "contractType": "BINARY", "sort": "liquidity"})
        return get_json("https://api.manifold.markets/v0/search-markets?" + q, "manifold") or []
    for rows in pmap(one, C.MANIFOLD_TERMS, 4):
        for r in rows:
            close = (r.get("closeTime") or 0) / 1000
            if r.get("uniqueBettorCount", 0) >= 40 and now.timestamp() + 2 * 86400 < close < year and r.get("probability") is not None:
                found[r["id"]] = {"q": r["question"][:200], "p": round(r["probability"], 3), "n": r["uniqueBettorCount"], "close": close, "u": r["url"]}
    if found:
        hist = cache.get("hist", {})
        day = now.date().isoformat()
        cache["hist"] = {k: ([h for h in hist.get(k, []) if h[0] != day] + [[day, v["p"]]])[-30:] for k, v in found.items()}
        cache.update(at=now.timestamp(), m=found)


def everything(state, now):
    """Bütün kaynakları tarar. state['cache'] yerinde güncellenir; dönen sözlük bu taramanın anlık verisidir."""
    c = state.setdefault("cache", {})
    def prices_then_tcmb():  # rezerv tablosunun sağlaması güncel ons fiyatını kullanır
        markets(c.setdefault("hist", {}), now)
        gold = c["hist"].get("GOLD")
        tcmb(c.setdefault("tcmb", {}), now, gold["p"][-1][1] if gold else None)

    slow = [
        prices_then_tcmb, lambda: fred(c.setdefault("fred", {}), now),
        lambda: fomc_dates(c.setdefault("fomc", {}), now), lambda: kev(c.setdefault("kev", {}), now), lambda: travel(c.setdefault("travel", {}), now),
        lambda: tariffs_docs(c.setdefault("fedreg", {}), now), lambda: manifold(c.setdefault("manifold", {}), now),
    ]
    fast = {"news": lambda: news(now, state.setdefault("undated", {})), "quakes": quakes, "gdacs": gdacs, "nws": nws, "space": space_weather, "calendar": lambda: econ_calendar(c.setdefault("ff", {}), now)}
    t0 = time.time()
    live = {}

    def run(job):
        name, fn = job
        try:
            r = fn()
            if name:
                live[name] = r
        except Exception as e:  # tek kaynağın hatası taramayı durdurmamalı; sağlık tablosunda görünür
            fail(f"toplayici:{name or getattr(fn, '__name__', '?')}", f"{type(e).__name__}: {str(e)[:80]}")
    pmap(run, [(None, f) for f in slow] + list(fast.items()), 14)
    # hızlı verilerin son iyi hâlini sakla: eksik veri 'sakin' demek değildir
    keep = c.setdefault("last_live", {})
    for k in ("quakes", "gdacs", "nws", "space", "calendar"):
        if live.get(k) is not None:
            keep[k] = {"at": now.timestamp(), "v": live[k]}
        elif k in keep and now.timestamp() - keep[k]["at"] < 24 * 3600:
            live[k] = keep[k]["v"]
    live["seconds"] = round(time.time() - t0, 1)
    return live
