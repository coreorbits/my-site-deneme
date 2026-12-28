"""Uyarı durum makinesi: histerezis, kalıcılık, bağımsız doğrulama, bekleme süresi. Bildirim ntfy üzerinden."""
import json
import os
import urllib.request

from . import config as C
from .net import CTX

ORDER = ["sakin", "izle", "uyari", "kritik"]
ENTER = {n: e for n, e, _ in C.LEVELS}
EXIT = {n: x for n, _, x in C.LEVELS}
COOL = {"izle": 12, "uyari": 6, "kritik": 2}  # saat


def wanted(score, confirmed):
    score = round(score)  # ekranda görünen tam sayıyla aynı eşik
    lv = "sakin"
    for n in ORDER[1:]:
        if score >= ENTER[n]:
            lv = n
    return "izle" if lv in ("uyari", "kritik") and not confirmed else lv


def step(st, score, confirmed, shock, ts, blind=False):
    """st yerinde güncellenir; seviye değiştiyse 'up' / 'down' döner.
    blind: kaynakların önemli kısmı okunamadı; bu durumda seviye düşürülmez."""
    cur = st.setdefault("level", "sakin")
    want = wanted(score, confirmed)
    if ORDER.index(want) > ORDER.index(cur):
        st["down"] = 0
        st["up"] = st.get("up", 0) + 1
        if st["up"] >= 2 or (want == "kritik" and shock):
            st.update(level=want, since=ts, up=0)
            return "up"
        return None
    st["up"] = 0
    if cur != "sakin" and round(score) < EXIT[cur] and not blind:
        st["down"] = st.get("down", 0) + 1
        if st["down"] >= 3:
            st.update(level=want, since=ts, down=0)
            return "down"
        return None
    st["down"] = 0
    return None


def update(state, result, ts, blind):
    """Alan bazında uyarıları yürütür, olay günlüğüne yazar, gönderilecek bildirimleri döndürür."""
    states, log, send = state.setdefault("levels", {}), state.setdefault("alert_log", []), []
    first_run = not states
    for f, res in result.items():
        for d, x in res["domains"].items():
            st = states.setdefault(f"{f}-{d}", {})
            shock = any(w[1].get("official") and w[1]["c"] == "E" and w[1]["s"] >= 75 for w in x["why"])
            if first_run:  # ilk taramada mevcut durum başlangıç sayılır, yeni uyarı gibi duyurulmaz
                st.update(level=wanted(x["score"], x["confirmed"]), since=ts)
                x["level"] = st["level"]
                x["since"] = ts
                continue
            before = st.get("level", "sakin")
            move = step(st, x["score"], x["confirmed"], shock, ts, blind)
            x["level"], x["since"] = st["level"], st.get("since", ts)
            if not move:
                continue
            why = x["why"][0][1] if x["why"] else None
            item = {"ts": ts, "f": f, "d": d, "from": before, "to": st["level"], "score": x["score"], "dir": move,
                    "why": (why.get("title") or f"{why['label']}: {why['value']}") if why else "", "u": why.get("u") if why else None}
            log.append(item)
            top = st["level"] if move == "up" else before
            quiet = ts - st.get("sent", 0) < COOL.get(top, 12) * 3600
            if top in ("uyari", "kritik") and (move == "up" or not quiet):
                st["sent"] = ts
                send.append(item)
    for f, res in result.items():
        res["level"] = max((x["level"] for x in res["domains"].values()), key=ORDER.index)
    state["alert_log"] = log[-200:]
    return send


def notify(items, page="", private=False):
    """private: ntfy sunucusu mesajı okuyabildiği için içerik yazılmaz, yalnız panoya çağırır."""
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    if not topic or not items:
        return 0
    n = 0
    if private:
        items = items[:1]
    for i in items:
        up = i["dir"] == "up"
        body = {"topic": topic, "title": f"{C.FOCUS[i['f']]} · {C.DOMAINS[i['d']]}: {C.LEVEL_NAMES[i['to']]}" + ("" if up else " (geriledi)"),
                "message": f"Risk puanı {round(i['score'])}/100. {i['why']}"[:400], "priority": 5 if i["to"] == "kritik" else 4 if up else 2,
                "tags": ["rotating_light" if i["to"] == "kritik" else "warning" if up else "white_check_mark"]}
        if private:
            body = {"topic": topic, "title": "my-site-deneme", "message": "Yeni güncelleme var.", "priority": 4}  # şiddet ve yön de belli olmasın
        if page:
            body["click"] = page
        try:
            req = urllib.request.Request("https://ntfy.sh/", json.dumps(body).encode(), {"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=15, context=CTX).read()
            n += 1
        except Exception as e:  # bildirim hatası taramayı bozmasın; konu adı günlüğe yazılmaz
            print("bildirim gönderilemedi:", type(e).__name__)
    return n
