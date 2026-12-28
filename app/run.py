"""Tek tarama: topla -> puanla -> uyar -> yayımla. Kullanım: python -m app.run [--state DİZİN] [--out DİZİN] [--private]
Bu program anahtarı hiç görmez; şifreleme ayrı bir süreçte yapılır (app/vault.py)."""
import argparse
import gzip
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone

import numpy as np

from . import alerts, backtest, collect, config as C, engine, events, forecast, net, summary


def load(path):
    try:
        with gzip.open(path, "rt", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def plain(o):
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    raise TypeError(type(o))


def save(path, data, gz=False):
    """Önce geçici dosyaya yazar: yarıda kesilen bir tarama eski dosyayı bozmaz."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path) or ".")
    os.close(fd)
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=plain, allow_nan=False)
    with (gzip.open(tmp, "wt", encoding="utf-8") if gz else open(tmp, "w", encoding="utf-8")) as f:
        f.write(text)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def board(hist):
    out = []
    for k in C.BOARD:
        days, v = engine.arr(hist, k)
        if v is None:
            continue
        diff = k in engine.DIFF
        ch = lambda n: round(float(v[-1] - v[-1 - n] if diff else (v[-1] / v[-1 - n] - 1) * 100), 2)
        out.append({"k": k, "name": C.TICKERS[k][1], "v": round(float(v[-1]), 4), "d1": ch(1), "d5": ch(5), "d20": ch(20), "diff": diff, "spark": [round(float(x), 4) for x in v[-60:]], "day": days[-1]})
    return out


def past_scores(history, ts, hours):
    """Yaklaşık 'hours' saat önceki tarama; yakında kayıt yoksa boş."""
    want = ts - hours * 3600
    near = min(history, key=lambda h: abs(h["ts"] - want), default=None)
    return near["s"] if near and abs(near["ts"] - want) <= max(3, hours * .15) * 3600 else {}


def health_table(state, ts):
    seen = state.setdefault("health", {})
    for k, h in net.HEALTH.items():
        s = seen.setdefault(k, {"ok_at": None, "fails": 0})
        if h["ok"]:
            s.update(ok_at=ts, fails=0, err="")
        else:
            s.update(fails=s["fails"] + 1, err=h["err"])
        s["seen"] = ts
    for k in [k for k, s in seen.items() if ts - s.get("seen", 0) > 14 * 86400]:
        del seen[k]
    ok = sum(1 for h in net.HEALTH.values() if h["ok"])
    return {"ok": ok, "total": len(net.HEALTH), "bad": sorted([{"src": k, "err": s["err"], "ok_at": s["ok_at"], "fails": s["fails"]} for k, s in seen.items() if s["fails"]], key=lambda x: -x["fails"])}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default="state")
    ap.add_argument("--out", default="site/data")
    ap.add_argument("--page", default=os.environ.get("PAGE_URL", ""))
    ap.add_argument("--private", action="store_true", help="günlük ve bildirimde içerik yok; bulutta kullanılır")
    a = ap.parse_args(argv)
    now = datetime.now(timezone.utc)
    ts, today = now.timestamp(), now.date().isoformat()
    state = load(f"{a.state}/state.json.gz")
    cache = state.setdefault("cache", {})

    live = collect.everything(state, now)
    news = live.get("news") or []
    if not news and not cache.get("hist"):
        print("hiç veri alınamadı; önceki yayın korunuyor", file=sys.stderr)
        return 1
    if news:
        days_seen = state.setdefault("days_seen", [])
        if today not in days_seen:
            state["days_seen"] = (days_seen + [today])[-60:]
        evs = events.build(news, state, now)
    else:
        evs = list(state.get("incidents", {}).values())  # haber alınamadıysa son bilinen olaylar yaşlanarak sürer

    result, sigs = engine.assess(cache, live, evs, now, bool(news or evs))
    health = health_table(state, ts)
    share = health["ok"] / max(1, health["total"])
    blind = share < .7 or len(news) < 200

    history = state.setdefault("history", [])
    d1, d7 = past_scores(history, ts, 24), past_scores(history, ts, 168)
    send = alerts.update(state, result, ts, blind)

    if state.get("bt", {}).get("at", 0) < ts - 7 * 86400:  # geriye dönük test haftada bir yenilenir
        state["bt"] = {"at": ts, "fc": forecast.backtest(cache["hist"]), "cov": forecast.coverage(cache["hist"]), "alert": backtest.run(cache["hist"])}
    bt = state["bt"]
    fc = forecast.current(cache["hist"], bt["fc"], cache, now)
    live_score = forecast.ledger(state.setdefault("book", []), fc, cache["hist"], now)
    prev_fc = state.setdefault("fc_days", {})
    prev_fc[today] = {f["id"]: f["p"] for f in fc}
    for d in sorted(prev_fc)[:-40]:
        del prev_fc[d]
    week = next((prev_fc[d] for d in sorted(prev_fc) if d >= (now.date() - timedelta(days=7)).isoformat() and d < today), {})
    for f in fc:
        f["prev"] = week.get(f["id"])

    scores = {f: r["score"] for f, r in result.items()} | {f"{f}-{d}": x["score"] for f, r in result.items() for d, x in r["domains"].items()}
    history.append({"ts": int(ts), "s": scores})
    # 7 gün tam çözünürlük, öncesi günde en yüksek tek kayıt
    recent = [h for h in history if h["ts"] > ts - 7 * 86400]
    older = {}
    for h in history:
        if h["ts"] <= ts - 7 * 86400:
            k = datetime.fromtimestamp(h["ts"], timezone.utc).date().isoformat()
            if k not in older or h["s"]["TR"] + h["s"]["US"] > older[k]["s"]["TR"] + older[k]["s"]["US"]:
                older[k] = h
    state["history"] = [older[k] for k in sorted(older)][-400:] + recent

    countries = {}
    for f, r in result.items():
        doms = {}
        for d, x in r["domains"].items():
            doms[d] = {k: x[k] for k in ("score", "comp", "rule", "confirmed", "coverage", "level", "since")} | {
                "d1": None if d1.get(f"{f}-{d}") is None else round(x["score"] - d1[f"{f}-{d}"], 1), "d7": None if d7.get(f"{f}-{d}") is None else round(x["score"] - d7[f"{f}-{d}"], 1),
                "why": [{"pts": w[0], "lead": len(w) > 2, "c": w[1]["c"], "s": w[1]["s"], "label": w[1]["label"], "value": w[1]["value"], "title": w[1].get("title"), "src": w[1]["src"], "asof": w[1]["asof"], "u": w[1]["u"]} for w in x["why"]]}
        countries[f] = {"name": C.FOCUS[f], "score": r["score"], "level": r["level"], "top": r["top"], "d1": None if d1.get(f) is None else round(r["score"] - d1[f], 1), "d7": None if d7.get(f) is None else round(r["score"] - d7[f], 1),
                        "text": summary.country_text(f, r, history), "domains": doms}

    ranked = []
    for e in evs:
        s = {f: max([events.score(e, f, d, now) for d in e["domains"]] or [0]) for f in C.FOCUS}
        ranked.append({"id": e["id"], "type": e["type"], "name": e["name"], "country": C.COUNTRIES[e["country"]][0], "title": e["title"], "ts": e["ts"], "n": e["n24"], "conf": e["conf"], "avg": e["avg"], "links": e["links"], "s": {f: round(v, 1) for f, v in s.items()}, "domains": e["domains"]})
    relief = [r for r in ranked if r["type"] == "relief"][:6]
    ranked = sorted([r for r in ranked if r["type"] != "relief" and max(r["s"].values()) >= 6], key=lambda r: -max(r["s"].values()))[:40]
    mf = cache.get("manifold", {})
    crowd = sorted([{**m, "d": round(m["p"] - mf["hist"][k][0][1], 3) if len(mf["hist"].get(k, [])) > 1 else None} for k, m in mf.get("m", {}).items() if .03 <= m["p"] <= .97], key=lambda m: -m["n"])[:14]

    out = {
        "v": 1, "at": int(ts), "domains": C.DOMAINS, "levels": C.LEVEL_NAMES, "thresholds": {n: [e, x] for n, e, x in C.LEVELS}, "components": C.COMPONENT_NAMES,
        "headline": summary.headline(result, d1), "countries": countries, "events": ranked, "relief": relief,
        "calendar": summary.calendar(cache, live, now), "triggers": summary.triggers(result, cache["hist"]), "forecasts": fc, "ranges": forecast.ranges(cache["hist"], bt["cov"], now),
        "crowd": crowd, "board": board(cache["hist"]), "alerts": state["alert_log"][-40:][::-1],
        "trust": {"alert": bt["alert"], "fc": bt["fc"], "at": int(bt["at"]), "live": live_score}, "health": health, "blind": blind, "news_count": len(news), "learning_days": len(state["days_seen"]),
        "seconds": live["seconds"],
    }
    hist_out = {"at": int(ts), "h": [[h["ts"], h["s"]] for h in state["history"]]}
    save(f"{a.out}/latest.json", out)
    save(f"{a.out}/history.json", hist_out)
    save(f"{a.state}/state.json.gz", state, gz=True)
    sent = alerts.notify(send, a.page, a.private)
    if a.private:
        print("tamam")
        return 0
    print(f"{now:%Y-%m-%d %H:%M}Z  kaynak {health['ok']}/{health['total']}  haber {len(news)}  olay {len(evs)}  TR {result['TR']['score']}  ABD {result['US']['score']}  uyarı {len(send)} (gönderilen {sent})")
    return 0


def guarded(argv):
    """Herkese açık günlükte hata ayrıntısı veri sızdırmasın: yalnız hatanın türü ve satırı yazılır."""
    try:
        return main(argv)
    except Exception as e:
        if "--private" not in argv:
            raise
        tb = e.__traceback__
        while tb.tb_next:
            tb = tb.tb_next
        print(f"durdu: {type(e).__name__}, {os.path.basename(tb.tb_frame.f_code.co_filename)}:{tb.tb_lineno}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(guarded(sys.argv[1:]))
