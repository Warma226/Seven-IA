/* Moteur autonome (navigateur) — utilisé par la version en ligne sur GitHub Pages.
 *
 * GitHub Pages n'héberge que des fichiers statiques : le serveur Python ne peut pas y tourner.
 * Ce module réimplémente en JavaScript les mêmes calculs que le backend (probabilités exactes,
 * statistiques, cotes) et répond aux mêmes routes /api/... . Les données sont stockées dans
 * le navigateur (localStorage) : chaque visiteur a sa propre base.
 */
const LocalEngine = (() => {
  const KEY = "sept_static_v1";
  const N = 42, K = 7;
  const DEFAULT_RULES = {
    game_name: "7Bet", provider: "TVBET", total_balls: 42, drawn_balls: 7,
    colors: { bleu: Array.from({ length: 21 }, (_, i) => 2 * i + 2), noir: Array.from({ length: 21 }, (_, i) => 2 * i + 1) }, colors_verified: false,
    sum_thresholds: { under: [50.5, 75.5, 100.5, 125.5, 150.5, 175.5], over: [125.5, 150.5, 175.5, 200.5, 225.5, 250.5] },
    color_sum_thresholds: [50.5, 60.5, 73.5, 80.5, 90.5, 100.5], sum_histogram_bin_width: 10,
    analysis_windows: [20, 50, 100, 500, 1000, 0], expected_draw_interval_seconds: 180,
  };
  const DISCLAIMER = "Fréquences observées sur l'historique. Chaque tirage est indépendant : ces chiffres ne prédisent pas le prochain tirage.";

  /* ---------------------------------------------------------------- stockage */
  let db = load();
  function load() {
    try { const d = JSON.parse(localStorage.getItem(KEY)); if (d && d.draws) return { rules: DEFAULT_RULES, odds: [], alerts: [], logs: [], ...d }; } catch (e) {}
    return { draws: [], odds: [], alerts: [], logs: [], rules: DEFAULT_RULES };
  }
  function save() { try { localStorage.setItem(KEY, JSON.stringify(db)); } catch (e) { console.warn("Stockage local plein ou indisponible", e); } }
  const nowIso = () => new Date().toISOString().replace(/\.\d{3}Z$/, "+00:00");
  function log(level, component, message) { db.logs.unshift({ id: Date.now(), level, component, message, created_at: nowIso() }); db.logs = db.logs.slice(0, 500); }
  function alert(kind, severity, message) { db.alerts.unshift({ id: Date.now() + Math.random(), kind, severity, message, created_at: nowIso(), acknowledged: false }); db.alerts = db.alerts.slice(0, 300); }

  /* ---------------------------------------------------------------- probabilités exactes */
  function comb(n, k) { if (k < 0 || k > n) return 0; let r = 1; for (let i = 1; i <= k; i++) r = (r * (n - k + i)) / i; return Math.round(r); }
  function subsetTable(nums, maxK) {
    const t = Array.from({ length: maxK + 1 }, () => new Map()); t[0].set(0, 1);
    for (const x of nums) for (let j = Math.min(maxK, nums.length); j > 0; j--) for (const [s, c] of t[j - 1]) t[j].set(s + x, (t[j].get(s + x) || 0) + c);
    return t;
  }
  const _sumCounts = (() => { const m = subsetTable(Array.from({ length: N }, (_, i) => i + 1), K)[K]; return new Map([...m].sort((a, b) => a[0] - b[0])); })();
  const TOTAL = comb(N, K);
  const pUnder = (t) => { let c = 0; for (const [s, v] of _sumCounts) if (s < t) c += v; return c / TOTAL; };
  const pOver = (t) => { let c = 0; for (const [s, v] of _sumCounts) if (s > t) c += v; return c / TOTAL; };
  const moments = (() => {
    let m = 0; for (const [s, c] of _sumCounts) m += s * c; m /= TOTAL;
    let v = 0; for (const [s, c] of _sumCounts) v += (s - m) ** 2 * c; v /= TOTAL;
    let mode = 0, best = 0; for (const [s, c] of _sumCounts) if (c > best) { best = c; mode = s; }
    return { min: 28, max: 273, mean: m, variance: v, std: Math.sqrt(v), mode, combinations: TOTAL };
  })();
  function rangeProbs(bw) {
    const out = []; for (let a = Math.floor(28 / bw) * bw; a <= 273; a += bw) {
      let c = 0; for (const [s, v] of _sumCounts) if (s >= a && s <= a + bw - 1) c += v;
      out.push({ from: a, to: a + bw - 1, probability: c / TOTAL });
    } return out;
  }
  const parityDist = () => { const o = {}; for (let e = 0; e <= K; e++) o[e] = comb(21, e) * comb(21, K - e) / TOTAL; return o; };
  const colorCountDist = (g) => { const o = {}; for (let j = 0; j <= Math.min(g, K); j++) o[j] = comb(g, j) * comb(N - g, K - j) / TOTAL; return o; };
  function colorSumDist(group) {
    const t = subsetTable(group, K), out = new Map();
    for (let j = 0; j <= Math.min(group.length, K); j++) { const w = comb(N - group.length, K - j); if (!w) continue; for (const [s, c] of t[j]) out.set(s, (out.get(s) || 0) + c * w); }
    return out;
  }

  /* ---------------------------------------------------------------- validation / ingestion */
  function parseNumbers(v) {
    const items = Array.isArray(v) ? v : String(v ?? "").trim().split(/[\s,;\-|/]+/).filter(Boolean);
    const nums = items.map((x) => Number(x)); if (nums.some((x) => !Number.isInteger(x))) throw new Error(`Numéro non entier dans ${JSON.stringify(v)}`); return nums;
  }
  function parseDate(v) {
    if (v === null || v === undefined || v === "") return nowIso();
    if (typeof v === "number") return new Date(v > 1e11 ? v : v * 1000).toISOString().replace(/\.\d{3}Z$/, "+00:00");
    let s = String(v).trim(), m;
    if ((m = s.match(/^(\d{1,2})[./](\d{1,2})[./](\d{4})[ T,]+(\d{1,2}):(\d{2})(?::(\d{2}))?$/))) s = `${m[3]}-${m[2].padStart(2, "0")}-${m[1].padStart(2, "0")}T${m[4].padStart(2, "0")}:${m[5]}:${m[6] || "00"}Z`;
    else if (/^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(:\d{2})?$/.test(s)) s = s.replace(" ", "T") + "Z";
    const d = new Date(s); if (isNaN(d)) throw new Error(`Date illisible : ${v}`);
    return d.toISOString().replace(/\.\d{3}Z$/, "+00:00");
  }
  function hash(s) { let h = 2166136261; for (const ch of s) { h ^= ch.charCodeAt(0); h = Math.imul(h, 16777619); } return (h >>> 0).toString(16); }
  function ingest(source, f) {
    try {
      const nums = parseNumbers(f.numbers);
      if (nums.length !== K) throw new Error(`${nums.length} numéros reçus, ${K} attendus`);
      if (new Set(nums).size !== K) throw new Error(`Numéros en double : ${nums}`);
      const bad = nums.filter((x) => x < 1 || x > N); if (bad.length) throw new Error(`Numéros hors plage 1-${N} : ${bad}`);
      const total = nums.reduce((a, b) => a + b, 0);
      if (f.total !== undefined && f.total !== null && f.total !== "" && Number(f.total) !== total) throw new Error(`Somme déclarée ${f.total} ≠ somme calculée ${total}`);
      const drawn_at = parseDate(f.drawn_at);
      const game_id = f.game_id ? String(f.game_id).trim() : `auto-${hash(drawn_at + "|" + [...nums].sort((a, b) => a - b))}`;
      if (db.draws.some((d) => d.game_id === game_id)) return { status: "duplicate" };
      const d = { id: db.draws.length + 1, game_id, drawn_at, numbers: nums, numbers_sorted: [...nums].sort((a, b) => a - b), total,
        even_count: nums.filter((x) => x % 2 === 0).length, source, received_at: nowIso() };
      db.draws.push(d);
      return { status: "inserted", draw: d };
    } catch (e) { return { status: "invalid", error: e.message, input: f }; }
  }
  const sorted = () => [...db.draws].sort((a, b) => (a.drawn_at < b.drawn_at ? -1 : a.drawn_at > b.drawn_at ? 1 : a.id - b.id));

  function parseCSV(text) {
    text = text.replace(/^﻿/, ""); const lines = text.split(/\r?\n/).filter((l) => l.trim());
    if (!lines.length) return [];
    const sep = (lines[0].match(/;/g) || []).length >= (lines[0].match(/,/g) || []).length ? ";" : ",";
    const head = lines[0].split(sep).map((h) => h.trim().toLowerCase());
    return lines.slice(1).map((l) => {
      const cells = l.split(sep).map((c) => c.trim()); const r = {}; head.forEach((h, i) => (r[h] = cells[i] || ""));
      const numbers = r.numbers || r.numeros || r["numéros"] || [1, 2, 3, 4, 5, 6, 7].map((i) => r["n" + i]).filter(Boolean);
      return { game_id: r.game_id || r.partie || r.id || null, drawn_at: r.drawn_at || r.date || r.heure || null, numbers, total: r.total || r.somme || null };
    });
  }

  /* ---------------------------------------------------------------- statistiques */
  const mean = (a) => a.reduce((x, y) => x + y, 0) / a.length;
  const median = (a) => { const s = [...a].sort((x, y) => x - y), m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };
  const pstdev = (a) => { const m = mean(a); return Math.sqrt(mean(a.map((x) => (x - m) ** 2))); };
  const z = (obs, n, p) => (n && p > 0 && p < 1 ? (obs - n * p) / Math.sqrt(n * p * (1 - p)) : null);
  function erfc(x) { const t = 1 / (1 + 0.5 * Math.abs(x)); const r = t * Math.exp(-x * x - 1.26551223 + t * (1.00002368 + t * (0.37409196 + t * (0.09678418 + t * (-0.18628806 + t * (0.27886807 + t * (-1.13520398 + t * (1.48851587 + t * (-0.82215223 + t * 0.17087277))))))))); return x >= 0 ? r : 2 - r; }
  const pTwo = (zz) => (zz === null ? null : erfc(Math.abs(zz) / Math.SQRT2));
  const chi2sf = (x, df) => { if (x <= 0) return 1; const t = (Math.cbrt(x / df) - (1 - 2 / (9 * df))) / Math.sqrt(2 / (9 * df)); return 0.5 * erfc(t / Math.SQRT2); };
  const colorOf = (n) => { for (const [k, v] of Object.entries(db.rules.colors || {})) if (v.includes(n)) return k; return null; };

  function sums(draws) {
    const s = draws.map((d) => d.total), out = { count: s.length, theoretical: moments, disclaimer: DISCLAIMER };
    if (!s.length) return { ...out, mean: null, median: null, min: null, max: null, std: null, variations: {}, histogram: [], series: [] };
    const v = s.slice(1).map((x, i) => x - s[i]); const m = mean(s);
    return { ...out, mean: m, median: median(s), min: Math.min(...s), max: Math.max(...s), std: s.length > 1 ? pstdev(s) : 0,
      mean_z_score: (m - moments.mean) / (moments.std / Math.sqrt(s.length)),
      variations: { mean_abs: v.length ? mean(v.map(Math.abs)) : null, max_up: v.length ? Math.max(...v) : null, max_down: v.length ? Math.min(...v) : null },
      histogram: rangeProbs(db.rules.sum_histogram_bin_width).map((b) => { const c = s.filter((x) => x >= b.from && x <= b.to).length; return { ...b, observed: c, observed_frequency: c / s.length, expected: b.probability * s.length }; }),
      series: draws.map((d) => ({ game_id: d.game_id, drawn_at: d.drawn_at, total: d.total })) };
  }
  function thresholds(draws, xu = [], xo = []) {
    const s = draws.map((d) => d.total), n = s.length, rows = [];
    for (const [kind, list] of [["under", [...db.rules.sum_thresholds.under, ...xu]], ["over", [...db.rules.sum_thresholds.over, ...xo]]]) for (const t of list) {
      const p = kind === "under" ? pUnder(t) : pOver(t), hits = s.filter((x) => (kind === "under" ? x < t : x > t)).length, f = n ? hits / n : null, zz = z(hits, n, p);
      rows.push({ market: `${kind === "under" ? "Moins de" : "Plus de"} ${t}`, kind, threshold: t, theoretical_probability: p, observed_frequency: f, hits, misses: n - hits, gap: f === null ? null : f - p, z_score: zz, p_value: pTwo(zz) });
    }
    return { count: n, rows, disclaimer: DISCLAIMER };
  }
  function numbers(draws) {
    const n = draws.length, p = K / N, counts = Array(N + 1).fill(0), lastI = {}, lastD = {};
    draws.forEach((d, i) => d.numbers.forEach((x) => { counts[x]++; lastI[x] = i; lastD[x] = d; }));
    const wins = [20, 50, 100, 500].map((w) => { const sub = draws.slice(-w), c = Array(N + 1).fill(0); sub.forEach((d) => d.numbers.forEach((x) => c[x]++)); return [w, sub.length, c]; });
    const list = []; for (let x = 1; x <= N; x++) list.push({ number: x, color: colorOf(x), parity: x % 2 ? "impair" : "pair", hits: counts[x], frequency: n ? counts[x] / n : null,
      theoretical_probability: p, expected_hits: n * p, z_score: z(counts[x], n, p), last_game_id: lastD[x]?.game_id ?? null, last_drawn_at: lastD[x]?.drawn_at ?? null,
      draws_since_last: x in lastI ? n - 1 - lastI[x] : null, windows: Object.fromEntries(wins.map(([w, wn, c]) => [String(w), { draws: wn, hits: c[x], frequency: wn ? c[x] / wn : null }])) });
    let chi = null; if (n) { const e = n * p; let raw = 0; for (let x = 1; x <= N; x++) raw += (counts[x] - e) ** 2 / e; const st = raw * (N - 1) / (N - K);
      chi = { statistic: st, df: N - 1, p_value: chi2sf(st, N - 1), interpretation: "p > 0.05 : aucune preuve d'écart à l'uniformité" }; }
    return { count: n, numbers: list, uniformity_test: chi, disclaimer: DISCLAIMER };
  }
  function parity(draws) {
    const th = parityDist(), n = draws.length, obs = Array(K + 1).fill(0); draws.forEach((d) => obs[d.even_count]++);
    return { count: n, rows: [...Array(K + 1).keys()].map((e) => ({ even: e, odd: K - e, theoretical_probability: th[e], hits: obs[e], observed_frequency: n ? obs[e] / n : null, gap: n ? obs[e] / n - th[e] : null })),
      mean_even: n ? mean(draws.map((d) => d.even_count)) : null, theoretical_mean_even: 3.5, disclaimer: DISCLAIMER };
  }
  function colors(draws) {
    const cols = db.rules.colors || {}; if (!Object.keys(cols).length) return { enabled: false, message: "Répartition des couleurs non configurée. Recopiez-la depuis les règles officielles du jeu (Administration → Règles)." };
    const n = draws.length, out = { enabled: true, verified: db.rules.colors_verified, count: n, colors: {}, disclaimer: DISCLAIMER };
    for (const [name, nums] of Object.entries(cols)) {
      const set = new Set(nums), cnt = draws.map((d) => d.numbers.filter((x) => set.has(x)).length), sm = draws.map((d) => d.numbers.filter((x) => set.has(x)).reduce((a, b) => a + b, 0));
      const sd = colorSumDist(nums); let es = 0; for (const [s, c] of sd) es += (s * c) / TOTAL;
      out.colors[name] = { balls: nums, size: nums.length, total_hits: cnt.reduce((a, b) => a + b, 0), mean_count: n ? mean(cnt) : null, expected_count: K * nums.length / N, mean_sum: n ? mean(sm) : null, expected_sum: es,
        count_distribution: Object.entries(colorCountDist(nums.length)).map(([j, p]) => ({ count: +j, theoretical_probability: p, hits: cnt.filter((c) => c === +j).length, observed_frequency: n ? cnt.filter((c) => c === +j).length / n : null })),
        sum_over: db.rules.color_sum_thresholds.map((t) => { let c = 0; for (const [s, v] of sd) if (s > t) c += v; const p = c / TOTAL, hits = sm.filter((x) => x > t).length;
          return { market: `Somme ${name} > ${t}`, threshold: t, theoretical_probability: p, hits, observed_frequency: n ? hits / n : null, z_score: z(hits, n, p) }; }) };
    }
    return out;
  }

  /* ---------------------------------------------------------------- cotes */
  function theoFor(market, sel) {
    const m = market.toLowerCase().trim(), s = sel.trim(); let g;
    if (["total", "somme", "sum"].includes(m)) {
      if ((g = s.match(/^(?:moins de|under|<)\s*([0-9]+(?:[.,][0-9]+)?)$/i))) return pUnder(parseFloat(g[1].replace(",", ".")));
      if ((g = s.match(/^(?:plus de|over|>)\s*([0-9]+(?:[.,][0-9]+)?)$/i))) return pOver(parseFloat(g[1].replace(",", ".")));
    }
    if (["pair_impair", "pair/impair"].includes(m)) return 0.5;
    if (["numero", "numéro", "number"].includes(m) && /^\d+$/.test(s) && +s >= 1 && +s <= N) return K / N;
    return null;
  }
  function compare(market, sels) {
    const over = sels.reduce((a, s) => a + 1 / s.odd, 0), complete = sels.length >= 2;
    return { market, overround: complete ? over : null, margin_percent: complete ? (over - 1) * 100 : null,
      rows: sels.map((s) => { const p = theoFor(market, s.selection); return { market, selection: s.selection, odd: s.odd, implied_probability_raw: 1 / s.odd,
        implied_probability_fair: complete ? 1 / s.odd / over : null, theoretical_probability: p, gap_raw: p === null ? null : p - 1 / s.odd, expected_value_per_unit: p === null ? null : p * s.odd - 1 }; }) };
  }
  function latestOdds() { const m = new Map(); for (const o of db.odds) m.set(o.market + "|" + o.selection, o); return [...m.values()]; }

  /* ---------------------------------------------------------------- collage de résultats */
  /* Analyse un texte copié depuis une page de résultats (MelBet, TVBET…) : repère les suites
     de 7 numéros distincts entre 1 et 42, ainsi que la date et l'identifiant de partie proches. */
  function parsePasted(text) {
    const re = /(\d{1,2}[./]\d{1,2}[./]\d{4}[ T,]+\d{1,2}:\d{2}(?::\d{2})?)|(\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?)|(\d{1,2}:\d{2}(?::\d{2})?)|(\d+(?:[.,]\d+)?)/g;
    const out = []; let run = [], date = null, id = null, m;
    const flush = () => { run = []; };
    while ((m = re.exec(text))) {
      if (m[1] || m[2]) { date = m[1] || m[2]; flush(); continue; }
      if (m[3]) { flush(); continue; }               // heure seule : ignorée
      if (/[.,]/.test(m[4])) { flush(); continue; }  // cote ou décimal : ignoré
      const v = Number(m[4]);
      if (m[4].length >= 5) { id = m[4]; flush(); continue; }
      if (v >= 1 && v <= N && !run.includes(v)) {
        run.push(v);
        if (run.length === K) {
          const rec = { game_id: id, drawn_at: date, numbers: [...run] };
          const after = text.slice(re.lastIndex).match(/^\D{0,12}(\d{2,3})/);
          if (after && +after[1] === run.reduce((a, b) => a + b, 0)) { rec.total = +after[1]; re.lastIndex += after[0].length; }
          out.push(rec); id = null; date = null; flush();
        }
      } else { flush(); if (v >= 1 && v <= N) run.push(v); }
    }
    return out;
  }

  /* ---------------------------------------------------------------- routeur */
  function scoped(q) {
    const real = sorted().filter((d) => d.source !== "simulation"), sim = sorted().filter((d) => d.source === "simulation");
    let scope = q.get("scope") || "auto", draws;
    if (scope === "reel") draws = real; else if (scope === "simulation") draws = sim; else if (scope === "tout") draws = sorted();
    else { draws = real; scope = "reel"; if (!real.length && sim.length) { draws = sim; scope = "simulation"; } }
    const w = +(q.get("window") || 0); const sub = w > 0 ? draws.slice(-w) : draws;
    return [sub, { scope, window: w, available: draws.length, simulated: sub.some((d) => d.source === "simulation") }];
  }
  const floats = (q, k) => (q.get(k) || "").split(";").map((x) => parseFloat(x.replace(",", "."))).filter((x) => !isNaN(x));
  const ok = (data, status = 200) => ({ status, data });
  const counts = () => { const by = {}; db.draws.forEach((d) => (by[d.source] = (by[d.source] || 0) + 1)); return { total: db.draws.length, by_source: by }; };
  const lastDraw = () => { const all = sorted(), real = all.filter((d) => d.source !== "simulation"), s = real.length ? real : all; return s.length ? s[s.length - 1] : null; };
  const collector = () => ({ connector: { name: "navigateur (version en ligne)", source: "local", poll_interval: 0,
    reason: "La version GitHub Pages fonctionne sans serveur : pas de collecte automatique." }, status: "hors_ligne_statique",
    last_poll_at: null, last_success_at: null, last_draw_received_at: db.draws.length ? db.draws[db.draws.length - 1].received_at : null,
    last_error: "Version en ligne statique : importez, collez ou saisissez les résultats. La collecte automatique nécessite la version serveur.",
    consecutive_failures: 0, draws_inserted: 0, duplicates: 0, invalid: 0 });

  function handle(method, url, body) {
    const u = new URL(url, location.origin), p = u.pathname, q = u.searchParams;
    const route = `${method} ${p}`;
    switch (true) {
      case route === "GET /api/health": return ok({ status: "ok", mode: "statique", database: true });
      case route === "GET /api/status": { const real = db.draws.filter((d) => d.source !== "simulation");
        return ok({ version: "1.0.0-web", mode: "statique", collector: collector(), last_draw: lastDraw(), draws: counts(),
          historical_mean_real: real.length ? mean(real.map((d) => d.total)) : null, theoretical_mean: 150.5, database_ok: true, websocket_clients: 0, colors_configured: !!Object.keys(db.rules.colors || {}).length }); }
      case route === "GET /api/rules": return ok(db.rules);
      case route === "GET /api/draws": {
        let rows = sorted().reverse(); const src = q.get("source"), mn = q.get("min_sum"), mx = q.get("max_sum"), num = q.get("number"), df = q.get("date_from"), dt = q.get("date_to");
        if (src) rows = rows.filter((d) => d.source === src); if (mn) rows = rows.filter((d) => d.total >= +mn); if (mx) rows = rows.filter((d) => d.total <= +mx);
        if (num) rows = rows.filter((d) => d.numbers.includes(+num)); if (df) rows = rows.filter((d) => d.drawn_at >= df); if (dt) rows = rows.filter((d) => d.drawn_at <= dt + "T23:59:59");
        const off = +(q.get("offset") || 0), lim = +(q.get("limit") || 100); return ok({ total: rows.length, items: rows.slice(off, off + lim) }); }
      case route === "POST /api/draws": { const r = ingest("manual", body || {}); if (r.status === "inserted") log("INFO", "saisie", `Tirage manuel ${r.draw.game_id}`); save(); return ok(r, r.status === "inserted" ? 201 : r.status === "duplicate" ? 409 : 422); }
      case route === "POST /api/import/csv" || route === "POST /api/import/paste": {
        const paste = p.endsWith("paste"); const rows = paste ? parsePasted(String(body)) : parseCSV(String(body));
        const rep = { rows: rows.length, inserted: 0, duplicates: 0, invalid: 0, errors: [], detected: paste ? rows : undefined };
        rows.forEach((f, i) => { const r = ingest("import", f); if (r.status === "inserted") rep.inserted++; else if (r.status === "duplicate") rep.duplicates++; else { rep.invalid++; if (rep.errors.length < 50) rep.errors.push({ line: i + 2, error: r.error }); } });
        if (rep.invalid) alert("data_anomaly", "warning", `${rep.invalid} ligne(s) rejetée(s) à l'import`);
        log("INFO", "import", `${paste ? "Collage" : "Import CSV"} : ${rep.inserted} ajoutés, ${rep.duplicates} doublons, ${rep.invalid} rejetés`); save(); return ok(rep); }
      case route === "GET /api/analysis/sums": { const [d, m] = scoped(q); return ok({ ...m, ...sums(d) }); }
      case route === "GET /api/analysis/thresholds": { const [d, m] = scoped(q); return ok({ ...m, ...thresholds(d, floats(q, "extra_under"), floats(q, "extra_over")) }); }
      case route === "GET /api/analysis/numbers": { const [d, m] = scoped(q); return ok({ ...m, ...numbers(d) }); }
      case route === "GET /api/analysis/parity": { const [d, m] = scoped(q); return ok({ ...m, ...parity(d) }); }
      case route === "GET /api/analysis/colors": { const [d, m] = scoped(q); return ok({ ...m, ...colors(d) }); }
      case route === "GET /api/probability/custom": { const t = parseFloat((q.get("threshold") || "150.5").replace(",", ".")); return ok({ threshold: t, under: pUnder(t), over: pOver(t) }); }
      case route === "GET /api/probability/sum-distribution": return ok({ combinations: TOTAL, moments, distribution: [..._sumCounts].map(([s, c]) => ({ sum: s, combinations: c, probability: c / TOTAL })) });
      case route === "GET /api/odds": return ok({ items: latestOdds() });
      case route === "POST /api/odds": {
        const sels = (body.selections || []).map((s) => ({ selection: String(s.selection).trim(), odd: Number(s.odd) }));
        if (!sels.length || sels.some((s) => !(s.odd > 1))) return ok({ error: "Cotes invalides (décimales > 1 attendues)" }, 400);
        sels.forEach((s) => { const prev = latestOdds().find((o) => o.market === body.market && o.selection === s.selection);
          if (prev && prev.odd !== s.odd) alert("odds_changed", "info", `Cote ${body.market} / ${s.selection} : ${prev.odd} → ${s.odd}`);
          db.odds.push({ market: body.market, selection: s.selection, odd: s.odd, source: "manual", captured_at: nowIso() }); });
        save(); return ok(compare(body.market, sels), 201); }
      case route === "GET /api/odds/compare": { const by = {}; latestOdds().forEach((o) => (by[o.market] = by[o.market] || []).push({ selection: o.selection, odd: o.odd }));
        return ok({ markets: Object.entries(by).map(([m, s]) => compare(m, s)), warning: "Une probabilité implicite inférieure à la probabilité théorique ne garantit aucun gain : chaque tirage est aléatoire et la marge du jeu s'applique sur la durée." }); }
      case route === "GET /api/alerts": return ok({ items: q.get("open") === "1" ? db.alerts.filter((a) => !a.acknowledged) : db.alerts });
      case /^POST \/api\/alerts\/[^/]+\/ack$/.test(route): { const id = p.split("/")[3]; const a = db.alerts.find((x) => String(x.id) === id); if (a) a.acknowledged = true; save(); return ok({ acknowledged: !!a }); }
      case route === "GET /api/admin/logs": return ok({ items: db.logs });
      case route === "PUT /api/admin/rules": {
        const r = { ...DEFAULT_RULES, ...body }; const cols = r.colors || {}, seen = new Map();
        for (const [k, v] of Object.entries(cols)) for (const n of v) { if (n < 1 || n > N) return ok({ error: `Couleur ${k} : numéro ${n} hors plage` }, 400); if (seen.has(n)) return ok({ error: `Numéro ${n} attribué à deux couleurs` }, 400); seen.set(n, k); }
        if (Object.keys(cols).length && seen.size !== N) return ok({ error: `Règles invalides : ${N - seen.size} numéro(s) sans couleur` }, 400);
        db.rules = r; save(); return ok(r); }
      case route === "DELETE /api/admin/draws": { const src = q.get("source"); const before = db.draws.length;
        db.draws = src === "tout" ? [] : db.draws.filter((d) => d.source !== src); save(); return ok({ deleted: before - db.draws.length }); }
      case route === "POST /api/admin/simulate": { const n = Math.min(+(body?.count || 100), 5000); const t0 = Date.now() - n * 300000;
        for (let i = 0; i < n; i++) { const pool = Array.from({ length: N }, (_, j) => j + 1), nums = [];
          for (let j = 0; j < K; j++) nums.push(pool.splice(Math.floor(Math.random() * pool.length), 1)[0]);
          ingest("simulation", { game_id: `SIM-${t0 + i * 300000}`, drawn_at: new Date(t0 + i * 300000).toISOString(), numbers: nums }); }
        log("INFO", "simulation", `${n} tirages simulés générés`); save(); return ok({ inserted: n }); }
      case route === "GET /api/admin/backup": return ok(db);
      case route === "POST /api/admin/restore": { if (!body || !Array.isArray(body.draws)) return ok({ error: "Fichier de sauvegarde invalide" }, 400); db = { ...load(), ...body }; save(); return ok({ draws: db.draws.length }); }
      default: return ok({ error: `Route non disponible dans la version en ligne : ${route}` }, 404);
    }
  }

  function exportCSV() {
    const rows = [["game_id", "drawn_at", "n1", "n2", "n3", "n4", "n5", "n6", "n7", "total", "pairs", "source"].join(";")];
    sorted().forEach((d) => rows.push([d.game_id, d.drawn_at, ...d.numbers, d.total, d.even_count, d.source].join(";")));
    return rows.join("\n") + "\n";
  }

  return { handle, exportCSV, parsePasted, _test: { pUnder, pOver, moments, TOTAL } };
})();
