import json
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from app import alerts, collect, config as C, engine, events, forecast, net, run, vault

NOW = datetime(2026, 12, 28, 21, 0, tzinfo=timezone.utc)


def item(t, src="Kaynak", country=None, hours=1, **k):
    return {"t": t, "u": "https://ornek.test/" + str(abs(hash(t + src))), "ts": NOW.timestamp() - hours * 3600, "src": src, "country": country, "official": False, **k}


# ---------------------------------------------------------------- ayrıştırıcılar
WEEKLY = """2.  Yurt içi para karşılığında
0
0
86.182
23,630
0
13.676
150
7.359
143.260
49.569
1.130
48.439
34.761
Uluslararası Rezervler ve Döviz Likiditesi (*)
(Milyon ABD Doları)
18.12.2026
1.  Döviz kredileri, menkul kıymetler ve mevduatlar -38.337 -4.272 -9.997 -24.068
      (a) Açık pozisyonlar (-) -34.125 -17.706 0 -16.419
143.260
131.475
11.785
"""
MONTHLY = """23,487
13.221
152
7.417
85.907
42.032
1.163
40.869
27.646
(Milyon ABD Doları)
Kasım 2026
135.508
"""


def test_reserves_both_layouts():
    w = collect.parse_reserves(WEEKLY, 3604)
    assert (w["date"], w["gold"], w["fx"], w["exgold"], w["drains"], w["swaps"]) == ("2026-12-18", 86182, 49569, 57078, 38337, 34125)
    m = collect.parse_reserves(MONTHLY, 3604)
    assert (m["date"], m["gold"], m["exgold"], m["drains"]) == ("2026-11-30", 85907, 49601, None)


def test_reserves_rejects_unverifiable():
    assert collect.parse_reserves(WEEKLY.replace("49.569", "41.569"), 3604) is None
    assert collect.parse_reserves("boş", 3604) is None


def test_clean_keeps_real_vix_spike_and_last_day():
    pts = [["1", 24.0], ["2", 32.0], ["3", 24.0]]
    assert len(collect.clean(pts, "VIX")) == 3
    assert [p[0] for p in collect.clean([["1", 40.0], ["2", 4.0], ["3", 40.1], ["4", 55.0]], "USDTRY")] == ["1", "3", "4"]


def test_policy_and_cpi_tables():
    assert collect.parse_cpi("11-2026 30.08 1.11 10-2026 29.77 2.58")[-1] == ["2026-11", 30.08, 1.11]
    assert collect.parse_policy("23.01.2026 - 37.00 23.10.2026 - 36.00")[-1] == ["2026-10-23", 36.0]


# ---------------------------------------------------------------- olaylar
@pytest.mark.parametrize("title,country,want", [
    ("Trump announces new tariffs on European cars", None, ("sanction", "EU")),
    ("Russia, China and Iran condemn US strikes on Cuba", None, ("strike", "CU")),
    ("Belçika'da üniversitelere siber saldırı", "TR", ("cyber", "XX")),
    ("Trump threatens strike on Iran", None, ("buildup", "IR")),
    ("İran'da petrol tankerinde patlama", None, ("energy", "IR")),
])
def test_classify(title, country, want):
    assert events.classify(item(title, country=country))[:2] == want


@pytest.mark.parametrize("title", ["Teachers union strike on Monday in Los Angeles", "Galatasaray maçında saldırı", "İnsanlık bombalardan güçlüdür", "Nefis kek tarifi", "What this means for us"])
def test_noise_is_ignored(title):
    assert events.classify(item(title, country="TR")) is None


def test_syndicated_copies_count_once():
    same = "Missile attack hits port city in southern Ukraine overnight killing four"
    assert events.independent([item(same, s) for s in ("A", "B", "C")]) == 1
    assert events.independent([item("İlk haber: füze saldırısı", "AA"), item("Bambaşka cümlelerle ikinci anlatım", "AA Ekonomi")]) == 1


def test_event_survives_feed_but_hedged_followup_does_not_refresh():
    st = {"days_seen": []}
    e = [x for x in events.build([item("US imposes new sanctions on Russia", "Fed", official=True, hours=2)], st, NOW)][0]
    later = NOW + timedelta(hours=80)
    kept = events.build([], st, later)
    assert [k["id"] for k in kept] == [e["id"]] and 0 < events.score(kept[0], "US", "trade", later) < events.score(e, "US", "trade", NOW)
    assert events.build([], st, NOW + timedelta(days=80)) == []


# ---------------------------------------------------------------- puanlama ve uyarı
def s(f, d, c, v, factor, family="piyasa", **k):
    return engine.sig(f, d, c, v, factor, factor, "", family, "x", **k)


def test_same_cause_is_not_double_counted():
    one = engine.domain_score("TR", "fx", [s("TR", "fx", "P", 60, "kur")])
    two = engine.domain_score("TR", "fx", [s("TR", "fx", "P", 60, "kur"), s("TR", "fx", "P", 58, "kur")])
    assert one["score"] == two["score"]


def test_missing_news_is_not_calm():
    sig = [s("TR", "fx", "V", 50, "a")]
    assert "E" not in engine.domain_score("TR", "fx", sig, news_ok=False)["comp"]
    assert engine.domain_score("TR", "fx", sig, news_ok=True)["comp"]["E"] == 0


def test_unconfirmed_stays_at_watch():
    assert alerts.wanted(80, False) == "izle" and alerts.wanted(80, True) == "kritik"


def test_alert_needs_persistence_and_never_drops_when_blind():
    st = {}
    assert alerts.step(st, 60, True, False, 1) is None
    assert alerts.step(st, 60, True, False, 2) == "up" and st["level"] == "uyari"
    for t in range(5):
        assert alerts.step(st, 10, True, False, 3 + t, blind=True) is None
    assert [alerts.step(st, 10, True, False, 9 + t) for t in range(3)] == [None, None, "down"]
    assert alerts.step({}, 90, True, True, 1) == "up"  # doğrulanmış şok beklemez


# ---------------------------------------------------------------- tahmin
def test_outcome_definitions():
    p = np.array([100, 90, 104.0])
    assert forecast.outcome(np.float64(100), p, "dd", .10) and not forecast.outcome(np.float64(100), p, "up", .05)
    assert forecast.outcome(np.float64(100), np.array([99.0, 94.9]), "dd", .05)


def test_nested_selection_ignores_unresolved_outcomes():
    rng = np.random.default_rng(0)
    t = np.arange(750, 2250, 5)
    y = (rng.random(len(t)) < .2).astype(float)
    a = np.stack([t, y, np.full(len(t), .2), np.full(len(t), .2), np.full(len(t), .2)], 1)
    assert forecast.nested(a, 20)["method"] == "taban"
    oracle = a.copy()
    oracle[:, 3] = y
    assert forecast.nested(oracle, 20)["skill"] > .9
    # sonucu henüz bilinmeyen son dönemi değiştirmek geçmişteki seçimi değiştirmemeli
    assert forecast.nested(oracle, 20)["method"] == "fhs"


def test_ledger_resolves_once_and_only_after_horizon():
    days = [(datetime(2026, 1, 1) + timedelta(days=i)).date().isoformat() for i in range(200)]
    hist = {"USDTRY": {"p": [[d, 40 + (3 if i > 152 else 0)] for i, d in enumerate(days)]}}
    f = {"id": "x", "p": .3, "base": .1, "h": 5, "method": "fhs", "key": "USDTRY", "kind": "up", "th": .05, "p0": 40.0, "from": days[150]}
    book = []
    at = lambda i: datetime.fromisoformat(days[i] + "T22:00:00+00:00")
    forecast.ledger(book, [f], {"USDTRY": {"p": hist["USDTRY"]["p"][:152]}}, at(151))
    forecast.ledger(book, [f | {"p": .9}], {"USDTRY": {"p": hist["USDTRY"]["p"][:152]}}, at(151))
    assert len(book) == 1 and book[0]["p"] == .3 and book[0]["y"] is None
    live = forecast.ledger(book, [], hist, at(160))
    assert book[0]["y"] == 1 and live["done"] == 1


# ---------------------------------------------------------------- kesinti
def test_total_outage_keeps_last_publication(tmp_path, monkeypatch):
    monkeypatch.setattr(net, "get", lambda *a, **k: None)
    monkeypatch.setattr(collect, "get", lambda *a, **k: None)
    monkeypatch.setattr(collect, "get_json", lambda *a, **k: None)
    out = tmp_path / "out"
    out.mkdir()
    (out / "latest.json").write_text('{"eski": 1}')
    assert run.main(["--state", str(tmp_path / "s"), "--out", str(out)]) == 1
    assert json.loads((out / "latest.json").read_text()) == {"eski": 1}


def test_config_is_consistent():
    for f in C.FOCUS:
        assert set(C.EXPOSURE[f]) <= set(C.COUNTRIES)
        assert all(set(v) <= set(C.DOMAINS) for v in C.EXPOSURE[f].values())
    assert all(set(e[2]) <= set(C.DOMAINS) for e in C.EVENT_TYPES)


def test_level_matches_displayed_integer():
    assert alerts.wanted(34.6, True) == "izle" and alerts.wanted(34.4, True) == "sakin"


# ---------------------------------------------------------------- kasa
@pytest.fixture(scope="module")
def box():
    return vault.Vault(vault.new_key())


def test_seal_roundtrip_and_padding(box):
    small, big = box.seal({"a": 1}, "site"), box.seal({"a": "ğüşi" * 50}, "site")
    assert box.open(small, "site") == {"a": 1} and len(small) == len(big) and small != box.seal({"a": 1}, "site")


def test_wrong_key_wrong_purpose_and_tampering_all_fail(box):
    blob = box.seal({"gizli": True}, "site")
    for other, purpose, data in ((vault.Vault(vault.new_key()), "site", blob), (box, "state", blob), (box, "site", blob[:-1] + bytes([blob[-1] ^ 1])), (box, "site", b"RR2" + blob[3:])):
        with pytest.raises(vault.Locked):
            other.open(data, purpose)


@pytest.mark.parametrize("weak", ["", "parola123", "0000-0000-0000-0000-0000-0000-0000", "A" * 52, "ABCD-EFGH-JKMN-PQRS-TVWX-YZ01-2345"])
def test_hand_picked_passwords_are_refused(weak):
    with pytest.raises(vault.Locked):
        vault.Vault(weak)


def test_key_typing_is_forgiving():
    k = vault.new_key()
    assert vault.normalize(k) == vault.normalize(" " + k.lower().replace("-", " ").replace("0", "o").replace("1", "l")) and len(vault.normalize(k)) == vault.LENGTH == 52


def work(tmp_path, book):
    import gzip
    (tmp_path / "w/out").mkdir(parents=True, exist_ok=True)
    (tmp_path / "w/state").mkdir(exist_ok=True)
    (tmp_path / "w/out/latest.json").write_text('{"at": 1}')
    (tmp_path / "w/out/history.json").write_text('{"h": []}')
    with gzip.open(tmp_path / "w/state/state.json.gz", "wt") as f:
        json.dump({"book": book}, f)
    return ["lock", str(tmp_path / "w"), str(tmp_path / "s/data.bin"), str(tmp_path / "s/state.bin"), str(tmp_path / "s/ledger.bin")]


def test_lock_unlock_cycle_and_wrong_key_changes_nothing(tmp_path, monkeypatch):
    key, row = vault.new_key(), {"id": "a", "from": "2026-01-01", "p": .2, "y": None}
    monkeypatch.setenv("SITE_KEY", key)
    args = work(tmp_path, [row])
    assert vault.main(args) == 0
    snap = {p.name: p.read_bytes() for p in (tmp_path / "s").iterdir()}
    assert vault.main(["unlock", args[3], str(tmp_path / "geri.gz")]) == 0 and run.load(tmp_path / "geri.gz")["book"] == [row]
    assert vault.main(args) == 0 and (tmp_path / "s/ledger.bin").read_bytes() == snap["ledger.bin"]  # içerik aynıysa defter commit'i yok
    snap = {p.name: p.read_bytes() for p in (tmp_path / "s").iterdir()}
    for bad in (vault.new_key(), "", "parola123"):
        monkeypatch.setenv("SITE_KEY", bad)
        assert vault.main(args) == 3 and vault.main(["unlock", args[3], str(tmp_path / "x.gz")]) == 3
    assert snap == {p.name: p.read_bytes() for p in (tmp_path / "s").iterdir()} and not (tmp_path / "x.gz").exists()


def test_past_forecasts_cannot_be_rewritten(tmp_path, monkeypatch):
    monkeypatch.setenv("SITE_KEY", vault.new_key())
    row = {"id": "a", "from": "2026-01-01", "p": .2, "y": None}
    assert vault.main(work(tmp_path, [row])) == 0
    assert vault.main(work(tmp_path, [row | {"p": .9}])) == 3 and vault.main(work(tmp_path, [])) == 3
    assert vault.main(work(tmp_path, [row | {"id": "baska"}])) == 3 and vault.main(work(tmp_path, [row | {"base": .5}])) == 3
    assert vault.main(work(tmp_path, [row | {"y": 1}])) == 0 and vault.main(work(tmp_path, [row | {"y": 0}])) == 3


def test_private_run_hides_error_details(monkeypatch, capsys):
    monkeypatch.setattr(run, "main", lambda a: {}["çok gizli başlık"])
    assert run.guarded(["--private"]) == 1
    assert "gizli" not in "".join(capsys.readouterr())


def test_private_notification_has_no_content(monkeypatch):
    sent = []
    monkeypatch.setenv("NTFY_TOPIC", "deneme")
    monkeypatch.setattr(alerts.urllib.request, "urlopen", lambda req, **k: sent.append(req.data.decode()) or type("R", (), {"read": lambda s: b""})())
    i = {"f": "TR", "d": "fx", "to": "kritik", "dir": "up", "score": 81, "why": "çok gizli neden"}
    alerts.notify([i, i], private=True)
    alerts.notify([i | {"to": "sakin", "dir": "down"}], private=True)
    assert len(sent) == 2 and sent[0] == sent[1] and "gizli" not in sent[0]  # şiddet ve yön ayırt edilemez
