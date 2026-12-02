/* Mode simple : un seul bouton.
 *
 * Ce que fait le bouton, honnêtement :
 * 1. calcule la distribution EXACTE de la prochaine somme (26 978 328 combinaisons) ;
 * 2. teste sur VOS tirages passés toutes les méthodes « à partir des résultats précédents »
 *    (dernière somme, moyennes glissantes, tendance, médiane…) et affiche leur erreur réelle ;
 * 3. tire 7 numéros au hasard (aucune combinaison n'a plus de chances qu'une autre).
 * Les tirages étant indépendants, aucune méthode ne peut prédire la somme exacte : la page
 * le montre par les chiffres au lieu de le cacher. */
Pages.tirer = {
  toolbar: false,
  simple: true,
  render(view) {
    view.innerHTML = `<div class="simple">
      <div class="card hero simple-hero">
        <div class="hero-icon"><span class="ball">7</span></div>
        <p class="hero-title" style="margin-top:14px">Un tirage pour chaque partie</p>
        <p class="hero-sub">7 numéros et leur somme pour chaque partie (toutes les 3 min), comparés automatiquement aux vrais résultats.</p>
        <div class="next-draw" id="next"></div>
        <button class="primary big-btn" id="go">Tirer</button>
        <div id="out"></div>
      </div>
      <p class="muted" style="text-align:center"><a href="#/accueil">Analyses détaillées</a> · <a href="#/admin">Ajouter des résultats</a></p>
    </div>`;
    document.getElementById("go").onclick = () => Pages.tirer.run();
    Pages.tirer.startClock();
  },

  INTERVAL: 180, // un tirage toutes les 3 minutes (tvbet.tv)

  /* Un tirage par partie, conservé (localStorage) pour ne pas changer au rechargement. */
  _picks() { try { return JSON.parse(localStorage.getItem("sept_picks") || "{}"); } catch (e) { return {}; } },
  _savePicks(p) { try { const keys = Object.keys(p).sort().slice(-500); localStorage.setItem("sept_picks", JSON.stringify(Object.fromEntries(keys.map((k) => [k, p[k]])))); } catch (e) {} },
  pickFor(t) {
    const p = this._picks(), k = String(t);
    if (!p[k]) {
      const pool = Array.from({ length: 42 }, (_, i) => i + 1), d = [], a = new Uint32Array(7); crypto.getRandomValues(a);
      for (let i = 0; i < 7; i++) d.push(pool.splice(a[i] % pool.length, 1)[0]);
      p[k] = d; this._savePicks(p);
    }
    return p[k];
  },

  /* Heure des prochains tirages : calée sur le dernier tirage connu, sinon sur la grille des 3 minutes. */
  async schedule() {
    let anchor = null, exact = false;
    try { const st = await API.get("/api/status"); if (st.last_draw) { anchor = new Date(st.last_draw.drawn_at).getTime(); exact = st.last_draw.source !== "simulation"; } } catch (e) {}
    const step = this.INTERVAL * 1000, now = Date.now();
    if (!anchor) anchor = Math.floor(now / step) * step;
    const k = Math.floor((now - anchor) / step) + 1;
    return { next: anchor + k * step, step, exact };
  },

  async startClock() {
    clearInterval(this._clock);
    this._sched = await this.schedule();
    const el = document.getElementById("next");
    const hm = (t) => new Date(t).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
    const tick = () => {
      if (!document.body.contains(el)) return clearInterval(this._clock);
      const sc = this._sched; let moved = false; while (sc.next <= Date.now()) { sc.next += sc.step; moved = true; }
      if (moved && document.querySelector(".simple-result")) Pages.tirer.run(true);
      const left = Math.max(0, Math.round((sc.next - Date.now()) / 1000));
      el.innerHTML = `<div class="nd-time">Prochain tirage à <b>${hm(sc.next)}</b> <span class="nd-cd">dans ${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}</span></div>
        <div class="muted nd-note">${sc.exact ? "Horaire calé sur le dernier tirage enregistré" : "Horaire approximatif (un tirage toutes les 3 min) — ajoutez des résultats réels pour le caler"}</div>`;
    };
    tick(); this._clock = setInterval(tick, 1000);
  },

  quantiles(dist) {
    let acc = 0; const cdf = dist.map((d) => ({ s: d.sum, c: (acc += d.probability) }));
    const q = (p) => cdf.find((x) => x.c >= p).s;
    return { q025: q(0.025), q10: q(0.10), q25: q(0.25), q50: q(0.5), q75: q(0.75), q90: q(0.90), q975: q(0.975) };
  },

  /* Backtest : pour chaque tirage, prédiction faite avec les seuls tirages précédents. */
  backtest(sums, mean) {
    const avg = (a) => a.reduce((x, y) => x + y, 0) / a.length;
    const med = (a) => { const s = [...a].sort((x, y) => x - y), m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };
    const trend = (a) => { const n = a.length, xs = [...a.keys()], mx = avg(xs), my = avg(a);
      const b = xs.reduce((t, x, i) => t + (x - mx) * (a[i] - my), 0) / xs.reduce((t, x) => t + (x - mx) ** 2, 0); return my + b * (n - mx); };
    const methods = [
      ["Moyenne théorique (150,5)", () => mean],
      ["Répéter la dernière somme", (h) => h[h.length - 1]],
      ["Moyenne des 5 dernières", (h) => avg(h.slice(-5))],
      ["Moyenne des 20 dernières", (h) => avg(h.slice(-20))],
      ["Moyenne des 100 dernières", (h) => avg(h.slice(-100))],
      ["Médiane de tout l'historique", (h) => med(h)],
      ["Tendance des 10 dernières", (h) => trend(h.slice(-10))],
      ["Inverse de la dernière (rebond)", (h) => 2 * mean - h[h.length - 1]],
    ];
    const start = 20, rows = [];
    for (const [name, f] of methods) {
      let err = 0, hit = 0, side = 0, n = 0;
      for (let t = start; t < sums.length; t++) {
        const h = sums.slice(0, t), p = f(h), y = sums[t];
        err += Math.abs(p - y); if (Math.abs(p - y) <= 10) hit++;
        if ((p > 150.5) === (y > 150.5) || p === 150.5) side += p === 150.5 ? 0.5 : 1; n++;
      }
      rows.push({ name, mae: err / n, within10: hit / n, side: side / n, n });
    }
    return rows.sort((a, b) => a.mae - b.mae);
  },

  async run(quiet = false) {
    const btn = document.getElementById("go"), out = document.getElementById("out");
    btn.disabled = true; btn.textContent = "Calcul en cours…";
    const [dist, sums] = await Promise.all([API.get("/api/probability/sum-distribution"), API.get("/api/analysis/sums?window=0&scope=auto")]);
    const q = this.quantiles(dist.distribution), mean = dist.moments.mean;
    const best = dist.distribution.reduce((a, b) => (b.probability > a.probability ? b : a));
    const hist = sums.series.map((s) => s.total);
    const bt = hist.length >= 40 ? this.backtest(hist, mean) : null;

    const sc = this._sched || (await this.schedule());
    const hm = (t) => new Date(t).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
    const draw = this.pickFor(sc.next), drawSum = draw.reduce((a, b) => a + b, 0);
    let reals = [];
    try { reals = (await API.get("/api/draws?limit=200")).items.filter((d) => d.source !== "simulation"); } catch (e) {}
    const realAt = (t) => reals.find((d) => Math.abs(new Date(d.drawn_at).getTime() - t) <= sc.step / 2);
    const picks = this._picks();
    const past = Object.keys(picks).map(Number).filter((t) => t < sc.next).sort((a, b) => b - a).slice(0, 5).reverse();
    const games = [...past, ...Array.from({ length: 10 }, (_, i) => sc.next + i * sc.step)].map((t) => ({ t, pick: this.pickFor(t), real: realAt(t) }));
    const cmp = Object.keys(picks).map(Number).map((t) => ({ pick: picks[t], real: realAt(t) })).filter((x) => x.real);
    const stat = cmp.length ? { n: cmp.length, avg: cmp.reduce((a, x) => a + x.pick.filter((n) => x.real.numbers.includes(n)).length, 0) / cmp.length } : null;
    out.innerHTML = `
      <div class="simple-result">
        <p class="hero-title" style="font-size:20px;margin-top:22px">Tirage pour la partie de ${hm(sc.next)}</p>
        <div class="hero-balls" id="balls">${draw.map((n, i) => `<div class="slot"><span>${i + 1}${i ? "e" : "re"}</span><div class="nball" style="opacity:0;transform:scale(.4);transition:all .25s ${i * 0.18}s">${n}</div></div>`).join("")}</div>
        <div class="hero-number" style="margin:18px 0 4px;font-size:64px">${drawSum}</div>
        <p class="hero-sub" style="margin:0">Somme du tirage</p>
        <p class="hero-meta" style="white-space:normal">Repères exacts pour toute partie : somme moyenne ${fmt.num(mean, 1)} · 50 % de chances entre ${q.q25} et ${q.q75} · plus ou moins de 150,5 : 50 / 50.<br>Tirage au hasard : aucune combinaison n'a plus de chances qu'une autre.</p>
      </div>
      <div class="stats-inner" style="margin-top:18px;text-align:left">
        <h2 style="text-align:center">Un tirage pour chaque partie</h2>
        <div class="form-row" style="justify-content:center"><label>Choisir une heure</label><input type="time" id="at" step="60"><button id="at-go">Voir</button></div>
        <div id="at-res" style="text-align:center;white-space:normal;margin-bottom:8px"></div>
        <div class="table-wrap"><table class="games"><thead><tr><th>Partie</th><th>Tirage</th><th class="num">Somme</th><th>Résultat réel</th></tr></thead><tbody>
          ${games.map((g) => `<tr${g.t === sc.next ? ' class="next-row"' : ""}><td><b>${hm(g.t)}</b>${g.t === sc.next ? ' <span class="nd-cd" style="margin:0 0 0 6px">prochaine</span>' : g.t < Date.now() ? ' <span class="muted">passée</span>' : ""}</td>
            <td><div class="mini-balls">${g.pick.map((n) => `<span class="nball sm${g.real && g.real.numbers.includes(n) ? " hit" : ""}">${n}</span>`).join("")}</div></td>
            <td class="num"><b>${g.pick.reduce((a, b) => a + b, 0)}</b></td>
            <td>${g.real ? `${g.real.numbers.join("-")} (somme ${g.real.total}) — <b>${g.pick.filter((n) => g.real.numbers.includes(n)).length}/7</b> bon(s)` : '<span class="muted">—</span>'}</td></tr>`).join("")}
        </tbody></table></div>
        ${stat ? `<p style="text-align:center;margin:10px 0 0">Sur ${stat.n} partie(s) comparée(s) : <b>${fmt.num(stat.avg, 2)}</b> bon numéro par tirage en moyenne (le hasard pur donne <b>1,17</b>).</p>` : ""}
        <p class="muted" style="white-space:normal;margin:10px 0 0">Chaque tirage est fait au hasard (générateur cryptographique), une fois par partie, puis conservé. Les vrais résultats ajoutés sont comparés automatiquement.</p>
      </div>
      <div class="stats-inner" style="margin-top:18px;text-align:left">
        <h2 style="text-align:center">Méthodes testées sur vos ${hist.length} tirages précédents</h2>
        ${bt ? `<div class="table-wrap"><table><thead><tr><th>Méthode</th><th class="num">Erreur moyenne</th><th class="num">À ±10 près</th><th class="num">Bon côté de 150,5</th></tr></thead><tbody>
          ${bt.map((r, i) => `<tr${i === 0 ? ' style="font-weight:700"' : ""}><td>${i === 0 ? "🏆 " : ""}${r.name}</td><td class="num">${fmt.num(r.mae, 1)}</td><td class="num">${fmt.pct(r.within10, 0)}</td><td class="num">${fmt.pct(r.side, 0)}</td></tr>`).join("")}
          </tbody></table></div>
          <p class="muted" style="white-space:normal;margin:10px 0 0">Chaque méthode a prédit chaque tirage en n'utilisant que les tirages d'avant (${bt[0].n} prédictions). Aucune ne dépasse nettement 50 % sur « le bon côté de 150,5 » : c'est la preuve que les résultats précédents n'annoncent pas la somme suivante. L'estimation affichée plus haut est donc la meilleure possible.</p>`
        : `<p class="muted" style="text-align:center;white-space:normal">Ajoutez au moins 40 tirages (Administration → coller ou capturer les résultats) pour tester les méthodes sur vos données.</p>`}
      </div>`;
    document.getElementById("at-go").onclick = () => {
      const v = document.getElementById("at").value; if (!v) return;
      const [h, m] = v.split(":").map(Number), target = new Date(); target.setHours(h, m, 0, 0);
      if (target.getTime() < Date.now() - 60000) target.setDate(target.getDate() + 1);
      const k = Math.max(0, Math.round((target.getTime() - sc.next) / sc.step)), t = sc.next + k * sc.step;
      const pk = Pages.tirer.pickFor(t);
      document.getElementById("at-res").innerHTML = `Partie de <b>${hm(t)}</b>${new Date(t).toDateString() !== new Date().toDateString() ? " (demain)" : ""} :
        <div class="mini-balls" style="justify-content:center;margin:8px 0">${pk.map((n) => `<span class="nball sm">${n}</span>`).join("")}</div>somme <b>${pk.reduce((a, b) => a + b, 0)}</b>`;
    };
    requestAnimationFrame(() => document.querySelectorAll("#balls .nball").forEach((b) => { b.style.opacity = 1; b.style.transform = "none"; }));
    btn.disabled = false; btn.textContent = "Actualiser";
  },
};
