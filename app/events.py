"""Manşetleri olaylara dönüştürür: tür + ülke bazında kümeler, bağımsız kaynakları sayar, yenilik derecesini ölçer."""
import hashlib
import re
from collections import defaultdict

from . import config as C


def norm(s):
    s = re.sub(r"\bU\.?S\.?(A\b)?(?=\W|$)", "united states", s)  # küçük harfte "us" zamirine karışmasın
    return s.replace("İ", "i").replace("I", "ı" if re.search(r"[şğıçöüŞĞÇÖÜİ]", s) else "i").lower().replace("’", "'").replace("‘", "'")


_CT = {k: re.compile(p) for k, (_, p) in C.COUNTRIES.items()}
_EV = [(e[0], e[1], e[2], e[3], e[4], e[5], re.compile(e[6])) for e in C.EVENT_TYPES]
_EX, _HE, _RE = re.compile(C.EXCLUDE), re.compile(C.HEDGE), re.compile(C.RELIEF)
_SOFT = re.compile(r"şampiyon|konser|festival|turnuva|kupa\b|lig\b|celebrity|ünlü (oyuncu|şarkıcı)|yarışma")
TYPES = {e[0]: e for e in _EV}


def tokens(s):
    return {w[:6] for w in re.findall(r"\w{4,}", norm(s))}


def classify(item):
    """Manşet -> (tür, ülke, kesinlik dışı mı, ülke açıkça geçiyor mu) veya None."""
    t = norm(item["t"])
    if _EX.search(t) or _SOFT.search(t):
        return None
    named = any(rx.search(t) for rx in _CT.values())
    if _RE.search(t):
        return ("relief", country_of(t, item), False, named)
    for eid, _, _, _, _, _, rx in _EV:
        if m := rx.search(t):
            if eid in ("strike", "war") and _THREAT.search(t):
                eid = "buildup"
            return (eid, country_of(t, item, m), bool(_HE.search(t)), named)
    return None


_THREAT = re.compile(r"threat|in the event of|if attacked|would strike|could strike|prepar\w* (for|to)|tehdit|vurabilir|hazırlan")


def country_of(t, item, m=None):
    """Olayın yaşandığı ülke: saldırıda hedef, yoksa ilk geçen. Hiç yoksa kaynağın ülkesi."""
    hits = sorted((x.start(), k) for k, x in ((k, rx.search(t)) for k, rx in _CT.items()) if x)
    if not hits:
        return item.get("country")
    if m and len(hits) > 1:  # olay ifadesinin hemen ardından gelen ülke hedeftir: "strikes on Cuba"
        seg = t[m.start():m.end() + 25]
        after = sorted((x.start(), k) for k, x in ((k, rx.search(seg)) for k, rx in _CT.items()) if x)
        after = [k for _, k in after if k != "US"] or [k for _, k in after]
        if after:
            return after[0]
    target = re.search(r"\b(?:on|in|against|into|near|hits|across)\s+(?:\w+\s){0,2}?(.{0,40})", t)
    if target and len(hits) > 1:
        seg = target[1]
        for _, k in hits:
            if _CT[k].search(seg):
                return k
    others = [k for _, k in hits if k not in ("US", "TR")]
    # "ABD İran'ı vurdu": odak ülke dışındaki taraf olayın yeridir
    return others[0] if others else hits[0][1]


def publisher(name):
    """Aynı yayıncının farklı akışları tek kaynaktır: 'AA Ekonomi' = 'Anadolu Ajansı'."""
    n = norm(name or "")
    n = re.sub(r"^(www\.)|\.(com|net|org|co)(\.\w\w)?$", "", n)
    n = re.sub(r"\s+(ekonomi|dünya|economy|world|haber|türkçe|news|son dakika)$", "", n)
    return {"aa": "anadolu ajansı", "anadolu agency": "anadolu ajansı", "the new york times": "new york times", "bbc world": "bbc", "the guardian": "guardian"}.get(n, n)


def independent(items):
    """Aynı ajans metninin kopyaları tek köken sayılır."""
    groups = []
    for i in items:
        tk = tokens(i["t"])
        for g in groups:
            if len(tk & g["tk"]) / max(1, len(tk | g["tk"])) > .7:
                g["srcs"].add(publisher(i["src"]))
                break
        else:
            groups.append({"tk": tk, "srcs": {publisher(i["src"])}})
    # her metin grubu en fazla bir köken; aynı yayın iki kez sayılmaz
    used, n = set(), 0
    for g in groups:
        fresh = g["srcs"] - used
        if fresh:
            n += 1
            used |= g["srcs"]
    return n


def build(news, state, now):
    ts, clusters = now.timestamp(), defaultdict(list)
    for i in news:
        c = classify(i)
        if c and c[1]:
            clusters[(c[0], c[1])].append({**i, "hedge": c[2], "named": c[3], "foc": [f for f in C.FOCUS if _CT[f].search(norm(i["t"]))]})
    base = state.setdefault("news_base", {})  # "tür|ülke" -> {"gün": köken sayısı}
    today, out = now.date().isoformat(), []
    for (eid, ct), items in clusters.items():
        items.sort(key=lambda x: -x["ts"])
        day = [i for i in items if ts - i["ts"] < 86400]
        n24, n72 = independent(day), independent(items[:60])
        hist = base.setdefault(f"{eid}|{ct}", {})
        hist[today] = max(hist.get(today, 0), n24)
        for d in sorted(hist)[:-30]:
            del hist[d]
        watched = [d for d in state.get("days_seen", []) if d < today][-21:]  # yalnız haberin okunabildiği günler; sessiz gün sıfırdır
        if len(watched) >= 5:
            avg = sum(hist.get(d, 0) for d in watched) / len(watched)
            novelty = min(1.0, max(.35, .5 * (n24 + 1) / (avg + 1)))
        else:
            avg, novelty = None, 1.0 if n24 >= 10 else .85 if n24 >= 5 else .75  # geçmiş birikene kadar yaygınlıktan tahmin
        firm = [i for i in items if not i["hedge"]]
        official = any(i.get("official") for i in firm)
        nf = independent(firm[:60])
        conf = 1.0 if official else .85 if nf >= 2 else .55 if nf == 1 else .25
        if not firm and n72 >= 3:
            conf = .4
        if not any(i["named"] for i in items):  # ülke yalnızca kaynağın yerinden tahmin edildi
            conf = min(conf, .4)
        share = {f: independent([i for i in items if f in i["foc"]]) / max(1, n72) for f in C.FOCUS}
        lead = pick(firm or items)
        seen, links = set(), []
        for i in [lead] + (firm or items):
            if publisher(i["src"]) not in seen and len(links) < 5:
                seen.add(publisher(i["src"]))
                links.append({"s": i["src"], "t": i["t"], "u": i["u"], "ts": int(i["ts"])})
        typ = TYPES.get(eid)
        out.append({"id": hashlib.sha1(f"{eid}|{ct}".encode()).hexdigest()[:10], "type": eid, "name": typ[1] if typ else "Rahatlatıcı gelişme", "country": ct,
                    "title": lead["t"], "ts": int((firm or items)[0]["ts"]), "n24": n24, "n72": n72, "avg": None if avg is None else round(avg, 1),
                    "novelty": round(novelty, 2), "share": {f: round(v, 3) for f, v in share.items()}, "conf": conf, "official": official, "links": links,
                    "impact": round(min(1, typ[3] * (1 + min(1, max(0, (n24 - 10) / 20)) / 3)), 2) if typ else 0, "half": typ[4] if typ else 72, "comp": typ[5] if typ else "R", "domains": typ[2] if typ else []})
    return persist(out, state, now)


def persist(fresh, state, now):
    """Olay, haber akışından düşse de yarı ömrü bitene kadar yaşar. Akıştaki hâli her zaman önceliklidir."""
    store = state.setdefault("incidents", {})
    for e in fresh:
        old = store.get(e["id"])
        e["first"] = old["first"] if old and e["ts"] - old["ts"] < 7 * 86400 else e["ts"]
        store[e["id"]] = e
    live = {e["id"] for e in fresh}
    for k, e in list(store.items()):
        if now.timestamp() - e["ts"] > 4 * e["half"] * 3600:
            del store[k]
        elif k not in live:
            e["n24"] = 0
    return list(store.values())


def pick(items):
    """Kümeyi en iyi temsil eden manşet: diğerleriyle en çok ortak kelimesi olan, eşitlikte en yeni."""
    top = items[:25]
    tk = [tokens(i["t"]) for i in top]
    react = re.compile(r"\boil\b|prices?\b|stocks?\b|shares\b|petrol fiyat|borsa|celebrat|rall(y|ies)|protest|condemn|react|analys|says?\b|steady|kınad|tepki|açıkla|dedi\b|calls? for|: ")
    def fit(a):
        shared = sum(len(tk[a] & tk[b]) for b in range(len(top)) if b != a) / (6 + len(tk[a]))
        return (shared + .1) * (.5 if react.search(norm(top[a]["t"])) else 1) * (1.3 if re.search("[şğıİ]", top[a]["t"]) else 1)  # Türkçe manşet tercih edilir
    best = max(range(len(top)), key=lambda a: (fit(a), top[a]["ts"]))
    return top[best]


def exposure(focus, country, domain, share=0):
    """Matristeki maruziyet; odak ülke manşetlerin en az üçte birinde taraf olarak geçiyorsa en az .75."""
    if country == focus:
        return 1.0
    x = C.EXPOSURE[focus].get(country, {}).get(domain, C.REMOTE)
    return max(x, .75) if share >= .33 else x


def score(ev, focus, domain, now):
    age = max(0, (now.timestamp() - ev["ts"]) / 3600)
    return 100 * ev["impact"] * ev["conf"] * ev["novelty"] * exposure(focus, ev["country"], domain, ev["share"][focus]) * 2 ** (-age / ev["half"])
