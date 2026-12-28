"use strict";
const $ = (id) => document.getElementById(id), NS = "http://www.w3.org/2000/svg", TZ = "Europe/Istanbul";
const S = { d: null, h: null, open: null, filter: "all", shown: 10 };

/* ---------- küçük yardımcılar: dış veri her zaman metin olarak yazılır, asla HTML olarak değil ---------- */
function el(tag, props, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") e.className = v; else if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else e.setAttribute(k, v === true ? "" : v);
  }
  e.append(...kids.flat().filter((x) => x !== null && x !== undefined && x !== false));
  return e;
}
function svg(tag, attrs, ...kids) { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); e.append(...kids); return e; }
const num = (x, n = 0) => Number(x).toLocaleString("tr-TR", { minimumFractionDigits: n, maximumFractionDigits: n });
const pct = (p) => (p < .01 ? "<%1" : "%" + num(p * 100));
const signed = (x, n = 0, pre = "", post = "") => (x > 0 ? "+" : x < 0 ? "−" : "") + pre + num(Math.abs(x), n) + post;
const link = (u, ...kids) => (/^https?:\/\//.test(u || "") ? el("a", { href: u, target: "_blank", rel: "noopener noreferrer" }, ...kids) : el("span", {}, ...kids));
const when = (ts) => new Date(ts * 1000).toLocaleString("tr-TR", { timeZone: TZ, day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const dayName = (iso, o = { day: "numeric", month: "short" }) => new Date(iso + "T12:00:00Z").toLocaleDateString("tr-TR", { timeZone: "UTC", ...o });
function ago(ts) { const m = Math.max(0, Math.round((Date.now() / 1000 - ts) / 60)); return m < 1 ? "az önce" : m < 60 ? m + " dk önce" : m < 1440 ? Math.floor(m / 60) + " sa önce" : Math.floor(m / 1440) + " gün önce"; }

const SHAPE = { sakin: ["circle", { cx: 6, cy: 6, r: 4, fill: "none", stroke: "currentColor", "stroke-width": 2 }], izle: ["circle", { cx: 6, cy: 6, r: 5, fill: "currentColor" }], uyari: ["path", { d: "M6 .8 11.600 11H.4z", fill: "currentColor" }], kritik: ["path", { d: "M3.600 0h4.800L12 3.600v4.800L8.400 12H3.600L0 8.400V3.600z", fill: "currentColor" }] };
const icon = (lv) => svg("svg", { class: "ico " + lv, viewBox: "0 0 12 12", "aria-hidden": "true" }, svg(...SHAPE[lv]));
const chip = (lv) => el("span", { class: "chip " + lv }, icon(lv), S.d.levels[lv]);
const px = (key, v) => num(v, key === "US10Y" || Math.abs(v) < 1000 ? 2 : 0);

const tip = $("tip");
function showTip(e, text) {
  tip.textContent = text; tip.hidden = false;
  const r = tip.getBoundingClientRect();
  tip.style.left = Math.min(innerWidth - r.width - 8, Math.max(8, e.clientX + 12)) + "px";
  tip.style.top = Math.max(8, e.clientY - r.height - 12) + "px";
}
const hideTip = () => { tip.hidden = true; };

/* ---------- bölümler ---------- */
function fresh() {
  const d = S.d, age = Date.now() / 1000 - d.at, f = $("fresh");
  f.textContent = `Son tarama ${ago(d.at)} · ${d.health.ok}/${d.health.total} kaynak`;
  f.title = when(d.at); f.classList.toggle("old", age > 7200);
  const n = $("notices"); n.replaceChildren();
  if (age > 7200) n.append(el("p", { class: "notice bad", role: "alert" }, `Bu veriler ${ago(d.at)} alındı. Güncelleme durmuş olabilir; puanları güncel sayma.`));
  if (d.blind) n.append(el("p", { class: "notice bad" }, "Son taramada kaynakların önemli bir kısmı okunamadı. Bu sırada hiçbir uyarı seviyesi düşürülmez."));
  if (d.learning_days < 6) n.append(el("p", { class: "notice" }, `Sistem haber akışının olağan yoğunluğunu öğreniyor (${d.learning_days}. gün). İlk 5 gün boyunca haber kaynaklı puanlar daha kaba tahmindir.`));
}

function spark(points, w, h, cls) {
  const v = points.map((p) => p[1]), lo = Math.min(...v), hi = Math.max(...v), t0 = points[0][0], t1 = points[points.length - 1][0] || 1;
  const x = (t) => 2 + (w - 4) * (t - t0) / Math.max(1e-9, t1 - t0), y = (q) => h - 3 - (h - 6) * (q - lo) / Math.max(1e-9, hi - lo);
  return svg("svg", { viewBox: `0 0 ${w} ${h}`, width: w, height: h, "aria-hidden": "true", class: cls || "" }, svg("path", { d: points.map((p, i) => (i ? "L" : "M") + x(p[0]).toFixed(1) + " " + y(p[1]).toFixed(1)).join(""), fill: "none", stroke: "var(--series)", "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" }));
}

function countries() {
  $("countries").replaceChildren(...Object.entries(S.d.countries).map(([k, c]) => {
    const meta = el("div", { class: "meta" }, chip(c.level));
    if (c.d1 !== null) meta.append(el("span", {}, `24 saat: ${signed(c.d1) || "0"}`));
    if (c.d7 !== null) meta.append(el("span", {}, `7 gün: ${signed(c.d7) || "0"}`));
    const hist = (S.h?.h || []).map((r) => [r[0], r[1][k]]).filter((r) => r[1] !== undefined);
    if (hist.length > 8) meta.append(spark(hist.slice(-340), 120, 36, "hist"));
    return el("article", { class: "cty" }, el("div", {}, el("h2", {}, c.name), el("p", { class: "num" }, num(c.score), el("small", {}, "/100"))), meta, el("p", { class: "txt" }, c.text));
  }));
}

function lead() {
  const h = S.d.headline, box = $("lead"); box.hidden = false;
  box.replaceChildren(el("h2", { id: "lead-h" }, "En önemli gelişme"), el("p", {}, h.text, " ", h.u ? link(h.u, "Kaynağı aç") : ""));
}

function grid() {
  const g = $("grid"), C = Object.keys(S.d.countries);
  g.replaceChildren(el("div", { class: "hd first" }, "Alan"), ...C.map((c) => el("div", { class: "hd" }, S.d.countries[c].name)));
  for (const [d, name] of Object.entries(S.d.domains)) {
    g.append(el("div", { class: "dom" }, name));
    C.forEach((c, i) => {
      const x = S.d.countries[c].domains[d], id = `${c}-${d}`, fill = el("i", { class: x.level });
      fill.style.width = Math.round(x.score) + "%";
      g.append(el("button", { class: "cell" + (i ? "" : " a"), type: "button", id: "c-" + id, "aria-expanded": String(S.open === id), "aria-controls": "detail", "aria-label": `${S.d.countries[c].name}, ${name}: ${Math.round(x.score)} puan, ${S.d.levels[x.level]}`, onclick: () => { S.open = S.open === id ? null : id; history.replaceState(null, "", S.open ? "#" + id : location.pathname); grid(); detail(); $("c-" + id).focus({ preventScroll: true }); if (S.open) $("detail").scrollIntoView({ block: "nearest", behavior: matchMedia("(prefers-reduced-motion:reduce)").matches ? "auto" : "smooth" }); } },
        icon(x.level), el("b", {}, num(x.score)), el("span", { class: "bar" }, fill), el("span", { class: "dl" }, x.d1 === null || Math.abs(x.d1) < 1 ? "" : signed(x.d1))));
    });
  }
}

const RULE = { "ağırlıklı": "Puan, aşağıdaki işaretlerin ağırlıklı toplamı.", E: "Puanı ilk sıradaki olay belirliyor; diğerleri destekleyici işaret.", P: "Puanı ilk sıradaki öncü baskı belirliyor; diğerleri destekleyici işaret.", M: "Puanı ilk sıradaki piyasa hareketi belirliyor; diğerleri destekleyici işaret." };
function detail() {
  const box = $("detail"); box.replaceChildren();
  if (!S.open) return;
  const [c, d] = S.open.split("-"), x = S.d.countries[c]?.domains[d]; if (!x) return;
  const next = S.d.thresholds, up = ["izle", "uyari", "kritik"].find((k) => next[k][0] > x.score);
  let say = x.score < 5 && !x.why.length ? "Bu alanda dikkat çeken bir işaret yok." : RULE[x.rule];
  if (x.score >= next.uyari[0] && !x.confirmed) say += " Henüz ikinci bir bağımsız veri türü doğrulamadığı için seviye “İzle”de tutuluyor.";
  if (up) say += ` “${S.d.levels[up]}” eşiği ${next[up][0]}.`;
  box.append(el("div", { class: "detail-h" }, el("h3", {}, `${S.d.countries[c].name}: ${S.d.domains[d]}, ${num(x.score)}/100`), el("button", { class: "x", type: "button", onclick: () => { const id = S.open; S.open = null; history.replaceState(null, "", location.pathname); grid(); detail(); $("c-" + id).focus(); } }, "Kapat")), el("p", { class: "say" }, say));
  box.append(el("div", { class: "comps" }, Object.entries(S.d.components).map(([k, n]) => el("div", {}, el("b", {}, x.comp[k] === undefined ? "—" : num(x.comp[k])), n))));
  box.append(el("ol", { class: "why" }, x.why.map((w) => el("li", {}, el("span", { class: "pts", title: "Puana etkisi" }, w.lead || x.rule === "ağırlıklı" ? num(w.pts) : "·"),
    el("div", {}, w.title ? el("span", { class: "q" }, w.title) : w.label, el("span", { class: "src q" }, (w.title ? w.label + " · " : "") + S.d.components[w.c] + " · ", link(w.u, w.src))), el("span", { class: "val" }, w.value)))));
}

function calendar() {
  const today = new Date().toLocaleDateString("en-CA", { timeZone: TZ });
  $("calendar").replaceChildren(...S.d.calendar.filter((e) => e.date >= today).slice(0, 9).map((e) => el("li", {}, el("time", { datetime: e.date }, e.date === today ? "Bugün" : dayName(e.date, { day: "numeric", month: "short", weekday: "short" }), e.time ? " " + e.time : ""), el("span", {}, e.title, e.est ? el("span", { class: "tag" }, " (tahmini gün)") : ""), el("span", { class: "tag" }, S.d.countries[e.f]?.name || "Dünya"))));
}
function triggers() {
  $("triggers").replaceChildren(...S.d.triggers.map((t) => el("li", {}, el("span", {}, t.text), el("b", {}, `${t.level} ${t.dir}`), el("small", {}, `Şu an ${t.last}; ${t.diff ? signed(t.gap, 2, "", " puan") : signed(t.gap, 1, "%")} uzakta`))));
}

function forecasts() {
  $("forecasts").replaceChildren(...[...S.d.forecasts].sort((a, b) => Math.abs(b.p - b.base) - Math.abs(a.p - a.base)).map((f) => {
    const W = 240, x = (p) => 6 + (W - 12) * Math.min(1, p / .6), same = f.method === "taban";
    const s = svg("svg", { viewBox: `0 0 ${W} 24`, role: "img", "aria-label": `Tahmin ${pct(f.p)}, ortalama ${pct(f.base)}`, preserveAspectRatio: "none" });
    s.append(svg("line", { x1: 6, x2: W - 6, y1: 12, y2: 12, stroke: "var(--line2)", "stroke-width": 1 }));
    if (!same) s.append(svg("line", { x1: x(f.base), x2: x(f.p), y1: 12, y2: 12, stroke: "var(--series)", "stroke-width": 2 }));
    s.append(svg("line", { x1: x(f.base), x2: x(f.base), y1: 4, y2: 20, stroke: "var(--ink2)", "stroke-width": 2 }));
    if (!same) s.append(svg("circle", { cx: x(f.p), cy: 12, r: 5, fill: "var(--series)", stroke: "var(--card)", "stroke-width": 2 }));
    s.setAttribute("preserveAspectRatio", "xMinYMid meet");
    const note = same ? "Model geçmişte ortalamayı geçemedi; tarihsel oran gösteriliyor." : `Ortalama ${pct(f.base)}` + (f.prev !== null && Math.abs(f.prev - f.p) >= .02 ? `, geçen hafta ${pct(f.prev)}` : "");
    const plot = el("div", { class: "plot" }, s);
    plot.addEventListener("pointermove", (e) => showTip(e, `Tahmin ${pct(f.p)}\n10 yıllık ortalama ${pct(f.base)}`)); plot.addEventListener("pointerleave", hideTip);
    return el("div", { class: "fr" }, el("p", {}, f.title, el("small", {}, note)), plot, el("b", {}, pct(f.p)));
  }));
}

const NAMES = { USDTRY: "Dolar/TL", XU100: "BIST 100", SPX: "S&P 500", US10Y: "ABD 10 yıllık faizi", BRENT: "Brent petrol", GOLD: "Altın (ons)" };
function fan(r) {
  const W = 340, H = 170, L = 4, R = 52, T = 8, B = 22, past = r.past, n = past.length, h = r.q[0].length, all = [...past.map((p) => p[1]), ...r.q[0], ...r.q[4]];
  const lo = Math.min(...all), hi = Math.max(...all), pad = (hi - lo) * .05, x = (i) => L + (W - L - R) * i / (n - 1 + h), y = (v) => T + (H - T - B) * (1 - (v - lo + pad) / (hi - lo + 2 * pad));
  const s = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `${NAMES[r.key]}: 20 işlem günü sonra %80 olasılıkla ${px(r.key, r.q[0][h - 1])} ile ${px(r.key, r.q[4][h - 1])} arası` });
  for (const v of [lo, (lo + hi) / 2, hi]) s.append(svg("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), stroke: "var(--line)" }), (() => { const t = svg("text", { x: W - R + 6, y: y(v) + 4 }); t.textContent = px(r.key, v); return t; })());
  const band = (a, b, fill) => svg("path", { fill, d: `M${x(n - 1)} ${y(r.last)}` + r.q[b].map((v, i) => `L${x(n + i)} ${y(v)}`).join("") + [...r.q[a]].map((v, i) => [v, i]).reverse().map(([v, i]) => `L${x(n + i)} ${y(v)}`).join("") + "Z" });
  s.append(band(0, 4, "var(--band1)"), band(1, 3, "var(--band2)"));
  s.append(svg("path", { d: past.map((p, i) => (i ? "L" : "M") + x(i) + " " + y(p[1])).join(""), fill: "none", stroke: "var(--ink)", "stroke-width": 2, "stroke-linejoin": "round" }));
  s.append(svg("path", { d: `M${x(n - 1)} ${y(r.last)}` + r.q[2].map((v, i) => `L${x(n + i)} ${y(v)}`).join(""), fill: "none", stroke: "var(--series)", "stroke-width": 2 }));
  const label = (i, t, a) => { const e = svg("text", { x: x(i), y: H - 6, "text-anchor": a }); e.textContent = t; s.append(e); };
  label(0, dayName(past[0][0]), "start"); label(n - 1, "bugün", "middle"); label(n - 1 + h, "+20 gün", "end");
  const cross = svg("line", { y1: T, y2: H - B, stroke: "var(--ink2)", "stroke-width": 1, visibility: "hidden" }); s.append(cross);
  s.addEventListener("pointermove", (e) => {
    const b = s.getBoundingClientRect(), i = Math.max(0, Math.min(n - 1 + h, Math.round(((e.clientX - b.left) / b.width * W - L) / (W - L - R) * (n - 1 + h))));
    cross.setAttribute("x1", x(i)); cross.setAttribute("x2", x(i)); cross.setAttribute("visibility", "visible");
    showTip(e, i < n ? `${dayName(past[i][0])}: ${px(r.key, past[i][1])}` : `${i - n + 1}. işlem günü\nOrta: ${px(r.key, r.q[2][i - n])}\n%80 aralık: ${px(r.key, r.q[0][i - n])} – ${px(r.key, r.q[4][i - n])}`);
  });
  s.addEventListener("pointerleave", () => { hideTip(); cross.setAttribute("visibility", "hidden"); });
  return el("figure", { class: "fan" }, el("figcaption", {}, el("h3", {}, NAMES[r.key]), el("b", {}, px(r.key, r.last))), s,
    el("p", {}, `%80 aralık: ${px(r.key, r.q[0][h - 1])} – ${px(r.key, r.q[4][h - 1])}. Yükselme olasılığı ${pct(r.up)}.` + (r.cov ? ` Geçmişte bu aralık %${num(r.cov[0] * 100)} tuttu.` : "")));
}

function events() {
  const F = $("evfilter"), opts = [["all", "Hepsi"], ["TR", "Türkiye"], ["US", "ABD"]];
  F.replaceChildren(...opts.map(([k, n]) => el("button", { type: "button", "aria-pressed": String(S.filter === k), onclick: () => { S.filter = k; S.shown = 10; events(); } }, n)));
  const val = (e) => (S.filter === "all" ? Math.max(e.s.TR, e.s.US) : e.s[S.filter]);
  const list = S.d.events.filter((e) => val(e) >= 8).sort((a, b) => val(b) - val(a));
  $("events").replaceChildren(...list.slice(0, S.shown).map((e) => el("li", {}, el("div", {}, el("h3", {}, link(e.links[0].u, e.title)),
    el("p", { class: "m" }, `${e.name} · ${e.country} · ${ago(e.ts)} · ` + (e.n ? `son 24 saatte ${e.n} bağımsız kaynak` : "yeni haber yok") + (e.conf < .5 ? " · doğrulanmadı" : ""))),
  el("p", { class: "sc" }, "Etki", el("br"), "TR ", el("b", {}, num(e.s.TR)), "  ABD ", el("b", {}, num(e.s.US))),
  e.links.length > 1 ? el("p", { class: "ln" }, e.links.slice(1).map((l) => link(l.u, l.s))) : null)));
  if (!list.length) $("events").append(el("li", {}, el("p", { class: "empty" }, "Bu süzgece uyan kayda değer bir gelişme yok.")));
  const more = $("more"); more.hidden = list.length <= S.shown; more.onclick = () => { S.shown += 15; events(); };
  $("relief").replaceChildren(...(S.d.relief.length ? [el("details", {}, el("summary", {}, `Rahatlatıcı gelişmeler (${S.d.relief.length})`), el("ul", { class: "events" }, S.d.relief.map((e) => el("li", {}, el("div", {}, el("h3", {}, link(e.links[0].u, e.title)), el("p", { class: "m" }, `${e.country} · ${ago(e.ts)}`))))))] : []),
    ...(S.d.crowd.length ? [el("details", {}, el("summary", {}, "Tahmin topluluğu ne diyor?"), el("p", { class: "empty" }, "Manifold kullanıcılarının oyun parasıyla verdiği olasılıklar. Sorular İngilizcedir ve risk puanına katılmaz."), el("div", { class: "scroll wraptd" }, el("table", {}, el("thead", {}, el("tr", {}, el("th", {}, "Soru"), el("th", {}, "Olasılık"), el("th", {}, "Katılımcı"))), el("tbody", {}, S.d.crowd.map((m) => el("tr", {}, el("td", {}, link(m.u, m.q)), el("td", {}, pct(m.p)), el("td", {}, num(m.n))))))))] : []));
}

function board() {
  const ch = (b, k) => el("td", {}, b.diff ? signed(b[k], 2) || "0" : signed(b[k], 1, "%") || "0");
  $("board").replaceChildren(el("thead", {}, el("tr", {}, ["Gösterge", "Son", "1 gün", "5 gün", "20 gün", "60 gün"].map((h) => el("th", { scope: "col" }, h)))), el("tbody", {}, S.d.board.map((b) => el("tr", {}, el("td", {}, b.name), el("td", { title: dayName(b.day) }, px(b.k, b.v)), ch(b, "d1"), ch(b, "d5"), ch(b, "d20"), el("td", {}, spark(b.spark.map((v, i) => [i, v]), 90, 26))))));
}

function alerts() {
  const a = S.d.alerts;
  $("alerts").replaceChildren(a.length ? el("ol", { class: "al" }, a.slice(0, 15).map((x) => el("li", {}, el("time", {}, when(x.ts)), el("div", {}, chip(x.to), `${S.d.countries[x.f].name}, ${S.d.domains[x.d].toLocaleLowerCase("tr")}: ${S.d.levels[x.from]} seviyesinden ${x.dir === "up" ? "yükseldi" : "indi"}. `, x.why ? link(x.u, x.why) : "")))) : el("p", { class: "empty" }, "Sistem kurulduğundan beri seviye değişikliği olmadı. Bir alan yükseldiğinde veya sakinleştiğinde burada görünür."));
}

function trust() {
  const T = S.d.trust, N = { "TR-fx": ["Dolar/TL", "1 ayda %6+ yükseliş"], "TR-markets": ["BIST 100", "1 ayda %10+ düşüş"], "US-markets": ["S&P 500", "1 ayda %7+ düşüş"] }, V = { "güçlü": "Öncü", "zayıf": "Zayıf kanıt", yok: "Öncü değil" };
  const M = { fhs: "benzetim", benzer: "benzer dönemler", karma: "ikisinin ortalaması" };
  const alertRows = Object.entries(T.alert).filter(([, v]) => v.levels.izle).map(([k, v]) => el("tr", {}, el("td", {}, `${N[k][0]}: ${N[k][1]}`), el("td", {}, pct(v.base)), el("td", {}, pct(v.levels.izle.hit)), el("td", {}, num(v.levels.izle.lift, 1) + " kat"), el("td", {}, V[v.verdict])));
  const fcRows = S.d.forecasts.filter((f) => T.fc[f.id]).map((f) => { const b = T.fc[f.id]; return el("tr", {}, el("td", {}, f.title), el("td", {}, b.skill > 0 && b.method !== "taban" ? signed(b.skill * 100, 0, "%") : "yok"), el("td", {}, M[b.method] || "tarihsel oran"), el("td", {}, `${num(b.hits)}/${num(b.n)}`)); });
  const L = T.live, bad = S.d.health.bad;
  $("trust").replaceChildren(
    el("div", { class: "prose" },
      el("p", {}, "Risk puanı, mevcut baskının ve tehlike işaretlerinin şiddetini 0–100 arasında gösterir. 75 puan, kriz çıkma ihtimalinin %75 olduğu anlamına gelmez. Yüzdeyle yazılan olasılıklar yalnızca belirtilen olay ve süre içindir."),
      el("p", {}, "Sistem depremi, saldırıyı veya siyasi bir kararı önceden bilemez. Yaptığı şey, birikmiş baskıyı ve yeni gelişmeyi hızlıca fark edip göstermektir.")),
    el("details", { open: true }, el("summary", {}, "Piyasa uyarıları geçmişte işe yaradı mı?"), el("div", { class: "scroll wraptd" }, el("table", {}, el("thead", {}, el("tr", {}, ["Ne oldu", "Normalde", "“İzle” açıkken", "Fark", "Sonuç"].map((h) => el("th", {}, h)))), el("tbody", {}, alertRows))), el("p", { class: "empty" }, "2019'dan bugüne, her gün yalnız o güne kadarki veriyle ölçüldü. Haber kaynaklı uyarıların geçmiş testi yok; onların başarısı zamanla burada birikecek.")),
    el("details", {}, el("summary", {}, "Olasılık tahminleri ne kadar isabetli?"), el("div", { class: "scroll wraptd" }, el("table", {}, el("thead", {}, el("tr", {}, ["Tahmin", "Ortalamaya üstünlük", "Yöntem", "Olay/deneme"].map((h) => el("th", {}, h)))), el("tbody", {}, fcRows))), el("p", { class: "empty" }, L.done ? `Canlı karne: ${L.done} tahmin sonuçlandı, ${L.open} tahmin bekliyor. Hata puanı ${num(L.brier, 3)}, tarihsel oranınki ${num(L.brier_base, 3)} (düşük olan iyidir).` : `Canlı karne: ${L.open} tahmin kayda alındı, henüz vadesi dolan yok. Tahminler her gün bir kez kaydedilir ve sonradan değiştirilmez.`)),
    el("details", {}, el("summary", {}, bad.length ? `Kaynak durumu: ${bad.length} kaynak okunamıyor` : "Kaynak durumu: hepsi çalışıyor"), bad.length ? el("ul", {}, bad.map((b) => el("li", {}, `${b.src}: ${b.err}` + (b.ok_at ? `, son başarılı ${ago(b.ok_at)}` : "")))) : el("p", { class: "empty" }, `Son taramada ${S.d.health.total} adres okundu, ${num(S.d.news_count)} haber incelendi.`)),
    el("details", {}, el("summary", {}, "Puan nasıl hesaplanıyor?"), el("div", { class: "prose" }, el("p", {}, "Her alan dört parçadan oluşur: yapısal kırılganlık, biriken baskı, gözlenen stres ve doğrulanmış olaylar. Her gösterge kendi son iki yılıyla karşılaştırılır. Haberlerde manşet sayısına değil bağımsız kaynak sayısına ve olağandan sapmaya bakılır; aynı ajans metninin kopyaları tek kaynak sayılır."), el("p", {}, `Eşikler: İzle ${S.d.thresholds.izle[0]}, Uyarı ${S.d.thresholds.uyari[0]}, Kritik ${S.d.thresholds.kritik[0]}. Uyarı ve Kritik için iki farklı veri türü ya da resmî doğrulama gerekir. Seviye ancak iki taramada yükselir, üç taramada düşer.`))));
}

function render() { fresh(); countries(); lead(); grid(); detail(); calendar(); triggers(); forecasts(); $("ranges").replaceChildren(...S.d.ranges.map(fan)); events(); board(); alerts(); trust(); }

// Sayfa düzeni: şifre doğru girilmeden belgeye eklenmez, kilitlenince tamamen kaldırılır.
const LAYOUT = `<a class="skip" href="#main">İçeriğe geç</a>
<header class="top">
  <div class="wrap top-in">
    <h1>Risk Radarı</h1>
    <div class="top-r"><p id="fresh" class="fresh" role="status">Yükleniyor…</p><button id="relock" class="x" type="button" hidden>Kilitle</button></div>
  </div>
</header>
<main id="main" class="wrap">
  <div id="notices"></div>
  <section id="countries" class="countries" aria-label="Ülke risk puanları"></section>
  <section id="lead" class="lead" aria-labelledby="lead-h" hidden></section>
  <section aria-labelledby="map-h">
    <div class="sec-h"><h2 id="map-h">Risk nerede?</h2><p>Bir hücreye dokun, puanın nedenini gör.</p></div>
    <div id="grid" class="grid"></div>
    <div id="detail" class="detail" aria-live="polite"></div>
  </section>
  <div class="cols">
    <section aria-labelledby="cal-h"><div class="sec-h"><h2 id="cal-h">Sırada ne var?</h2></div><ol id="calendar" class="cal"></ol></section>
    <section aria-labelledby="trg-h"><div class="sec-h"><h2 id="trg-h">Alarm seviyeleri</h2><p>Bu hafta aşılırsa ilgili alan “Uyarı”ya geçer.</p></div><ul id="triggers" class="trg"></ul></section>
  </div>
  <section aria-labelledby="fc-h">
    <div class="sec-h"><h2 id="fc-h">Olasılıklar</h2><p>Dolu nokta bugünkü tahmin, dikey çizgi son 10 yılın ortalaması.</p></div>
    <div id="forecasts" class="fc"></div>
  </section>
  <section aria-labelledby="rg-h">
    <div class="sec-h"><h2 id="rg-h">Önümüzdeki 20 işlem günü</h2><p>Koyu bant yarı yarıya, açık bant %80 olasılıkla içinde kalınan aralık.</p></div>
    <div id="ranges" class="fans"></div>
  </section>
  <section aria-labelledby="ev-h">
    <div class="sec-h"><h2 id="ev-h">Gelişmeler</h2><div class="seg" id="evfilter" role="group" aria-label="Ülkeye göre süz"></div></div>
    <ol id="events" class="events"></ol>
    <button id="more" class="btn" type="button" hidden>Daha fazla göster</button>
    <div id="relief"></div>
  </section>
  <section aria-labelledby="mk-h">
    <div class="sec-h"><h2 id="mk-h">Piyasa panosu</h2><p>Günlük kapanışlar, son 60 gün.</p></div>
    <div class="scroll"><table id="board"></table></div>
  </section>
  <section aria-labelledby="al-h">
    <div class="sec-h"><h2 id="al-h">Uyarı geçmişi</h2></div>
    <div id="alerts"></div>
  </section>
  <section aria-labelledby="tr-h">
    <div class="sec-h"><h2 id="tr-h">Bu sisteme ne kadar güvenmeli?</h2></div>
    <div id="trust"></div>
  </section>
</main>
<footer class="wrap foot"><p>Otomatik üretilir, hata içerebilir. Yatırım tavsiyesi değildir; resmî acil durum uyarılarının yerine geçmez.</p></footer>`;

/* ---------- kasa: veri yalnız bu tarayıcıda, kullanıcının anahtarıyla açılır (biçim: app/vault.py) ---------- */
const K = { key: null, kept: false, blob: null, tag: "", gen: 0 }, enc = new TextEncoder();
async function deriveKey(text) {
  const t = text.toUpperCase().replace(/[^0-9A-Z]/g, "").replace(/O/g, "0").replace(/[IL]/g, "1");
  if (t.length !== 52) return null;
  const base = await crypto.subtle.importKey("raw", enc.encode(t), "PBKDF2", false, ["deriveBits"]);
  const root = await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-512", salt: enc.encode("site/v1"), iterations: 210000 }, base, 256);
  const hk = await crypto.subtle.importKey("raw", root, "HKDF", false, ["deriveKey"]);
  // dışa aktarılamaz anahtar: "açık kalsın" seçilse bile anahtarın kendisi diske okunabilir biçimde yazılmaz
  return crypto.subtle.deriveKey({ name: "HKDF", hash: "SHA-512", salt: new Uint8Array(64), info: enc.encode("site") }, hk, { name: "AES-GCM", length: 256 }, false, ["decrypt"]);
}
async function unseal(buf, key) {
  const b = new Uint8Array(buf);
  if (String.fromCharCode(...b.slice(0, 3)) !== "RR1") throw new Error("biçim");
  const p = new Uint8Array(await crypto.subtle.decrypt({ name: "AES-GCM", iv: b.slice(3, 15), additionalData: enc.encode("RR1|site") }, key, b.slice(15)));
  const n = new DataView(p.buffer).getUint32(0);
  return new Response(new Blob([p.slice(4, 4 + n)]).stream().pipeThrough(new DecompressionStream("gzip"))).json();
}
function store(mode, act) {
  return new Promise((ok, no) => {
    const o = indexedDB.open("site", 1);
    o.onupgradeneeded = () => o.result.createObjectStore("k");
    o.onerror = () => no(o.error);
    o.onsuccess = () => { const t = o.result.transaction("k", mode), r = act(t.objectStore("k")); t.oncomplete = () => { ok(r.result); o.result.close(); }; t.onerror = () => no(t.error); };
  });
}
const tabs = "BroadcastChannel" in self ? new BroadcastChannel("site") : null;
function showLock(msg) {
  K.gen++; K.key = null; S.d = S.h = null; K.tag = ""; hideTip(); tip.textContent = "";
  $("app").replaceChildren();  // çözülmüş veri bellekte ve sayfada kalmasın
  $("lock").hidden = false; $("lock-msg").textContent = msg || ""; $("key").focus();
}
function show(pack) {
  S.d = pack.latest; S.h = pack.history; $("lock").hidden = true;
  if (!$("main")) {
    $("app").innerHTML = LAYOUT;  // sabit metin; dış veri içermez
    $("relock").hidden = !K.key;
    $("relock").addEventListener("click", async () => { await relock(); tabs?.postMessage("kilitle"); });
  }
  render();
}
async function forget() {
  K.key = null; K.kept = false;
  try { await store("readwrite", (s) => s.clear()); return !(await store("readonly", (s) => s.count())); } catch { return false; }
}
async function relock(msg) {
  const kept = K.kept;
  showLock(msg);  // önce ekran kapanır, sonra kayıtlı anahtar silinir
  history.replaceState(null, "", location.pathname);
  if (!(await forget()) && kept) $("lock-msg").textContent = "Kayıtlı şifre bu cihazdan silinemedi. Tarayıcı ayarlarından bu sitenin verilerini sil.";
}
tabs?.addEventListener("message", () => { if (K.key) relock(); });
let idle = Date.now();
for (const n of ["pointerdown", "keydown", "scroll"]) addEventListener(n, () => { idle = Date.now(); }, { passive: true });
const idleCheck = () => { if (K.key && !K.kept && Date.now() - idle > 15 * 60000) relock("15 dakika işlem yapılmadığı için kapandı."); };
setInterval(idleCheck, 20000);
$("lock").addEventListener("submit", async (e) => {
  e.preventDefault();
  const b = $("unlock"), box = $("key"); b.disabled = true; $("lock-msg").textContent = "";
  try {
    if (!K.blob) { await load(); if (!K.blob) return; }  // veri henüz inmediyse "şifre yanlış" deme
    const key = await deriveKey(box.value);
    if (!key) return showLock("Şifre eksik ya da fazla karakter içeriyor. Tamamını yapıştır.");
    let pack;
    try { pack = await unseal(K.blob, key); } catch { return showLock("Şifre yanlış."); }
    K.key = key; box.value = "";
    if ($("keep").checked) try { await store("readwrite", (s) => s.put(key, "site")); K.kept = true; } catch { /* gizli sekmede hatırlanmaz */ }
    show(pack);
  } finally { b.disabled = false; }
});

async function load() {
  const t = Math.floor(Date.now() / 60000), local = ["localhost", "127.0.0.1"].includes(location.hostname);
  try {
    const r = await fetch(`data/data.bin?t=${t}`, { cache: "no-store" });
    if (!r.ok) {
      if (r.status !== 404 || !local) throw new Error(r.status);
      const j = async (p) => (await fetch(`data/${p}?t=${t}`, { cache: "no-store" })).json();  // yalnız geliştirme: mühürsüz yerel tarama
      return show({ latest: await j("latest.json"), history: await j("history.json") });
    }
    K.blob = await r.arrayBuffer();
    if (!K.key) return $("lock").hidden && showLock();
    const tag = String(new Uint8Array(K.blob, 3, 12));
    if (tag === K.tag) return fresh();
    let pack;
    const gen = K.gen;
    try { pack = await unseal(K.blob, K.key); } catch { if (gen !== K.gen) return; return relock("Kayıtlı şifre artık geçerli değil. Yenisini gir."); }
    if (gen !== K.gen) return;  // çözme sürerken pano kilitlendi
    if (S.d && pack.latest.at < S.d.at) return fresh();  // eski bir kopya yeni verinin yerine geçemez
    K.tag = tag; show(pack);
  } catch (e) {
    if (S.d) return fresh();
    showLock("Şu an açılamıyor. İnternet bağlantını kontrol edip sayfayı yenile.");
    console.error(e);
  }
}
async function start() {
  if (self !== top) return;  // başka bir sitenin çerçevesinde açılmaz
  S.open = /^#(TR|US)-\w+$/.test(location.hash) ? location.hash.slice(1) : null;
  try { K.key = (await store("readonly", (s) => s.get("site"))) || null; K.kept = !!K.key; } catch { /* depolama kapalı: her açılışta anahtar sorulur */ }
  await load(); setInterval(load, 120000);
}
start();
addEventListener("hashchange", () => { S.open = /^#(TR|US)-\w+$/.test(location.hash) ? location.hash.slice(1) : null; if (S.d) { grid(); detail(); } });
document.addEventListener("visibilitychange", () => { if (!document.hidden) { idleCheck(); load(); } });
addEventListener("scroll", hideTip, { passive: true });
if ("serviceWorker" in navigator && location.protocol === "https:") navigator.serviceWorker.register("sw.js").catch(() => {});
