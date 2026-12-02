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
        <p class="hero-title" style="margin-top:14px">Prochaine somme</p>
        <p class="hero-sub">Calcul exact sur les 26 978 328 combinaisons + test de toutes les méthodes sur vos tirages précédents.</p>
        <button class="primary big-btn" id="go">Calculer et tirer</button>
        <div id="out"></div>
      </div>
      <p class="muted" style="text-align:center"><a href="#/accueil">Analyses détaillées</a> · <a href="#/admin">Ajouter des résultats</a></p>
    </div>`;
    document.getElementById("go").onclick = () => Pages.tirer.run();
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

  async run() {
    const btn = document.getElementById("go"), out = document.getElementById("out");
    btn.disabled = true; btn.textContent = "Calcul en cours…";
    const [dist, sums] = await Promise.all([API.get("/api/probability/sum-distribution"), API.get("/api/analysis/sums?window=0&scope=auto")]);
    const q = this.quantiles(dist.distribution), mean = dist.moments.mean;
    const best = dist.distribution.reduce((a, b) => (b.probability > a.probability ? b : a));
    const hist = sums.series.map((s) => s.total);
    const bt = hist.length >= 40 ? this.backtest(hist, mean) : null;

    // tirage animé
    const pool = Array.from({ length: 42 }, (_, i) => i + 1), draw = [];
    const rnd = (n) => { const a = new Uint32Array(1); crypto.getRandomValues(a); return a[0] % n; };
    for (let i = 0; i < 7; i++) draw.push(pool.splice(rnd(pool.length), 1)[0]);

    out.innerHTML = `
      <div class="simple-result">
        <div class="hero-number" style="margin:18px 0 6px">${fmt.num(mean, 1)}</div>
        <p class="hero-title" style="font-size:20px">Somme attendue</p>
        <p class="hero-sub" style="margin-bottom:16px">
          <b>50 %</b> de chances entre <b>${q.q25} et ${q.q75}</b> · <b>80 %</b> entre ${q.q10} et ${q.q90} · <b>95 %</b> entre ${q.q025} et ${q.q975}<br>
          Plus de 150,5 : <b>50 %</b> · Moins de 150,5 : <b>50 %</b> · Somme exacte la plus fréquente : ${best.sum} (${fmt.pct(best.probability, 2)})
        </p>
        <div class="hero-balls" id="balls">${draw.map((n, i) => `<div class="slot"><span>${i + 1}${i ? "e" : "re"}</span><div class="nball" style="opacity:0;transform:scale(.4);transition:all .25s ${i * 0.18}s">${n}</div></div>`).join("")}</div>
        <p class="hero-meta">Tirage au hasard : somme ${draw.reduce((a, b) => a + b, 0)}. Aucune combinaison n'a plus de chances qu'une autre.</p>
      </div>
      <div class="stats-inner" style="margin-top:18px;text-align:left">
        <h2 style="text-align:center">Méthodes testées sur vos ${hist.length} tirages précédents</h2>
        ${bt ? `<div class="table-wrap"><table><thead><tr><th>Méthode</th><th class="num">Erreur moyenne</th><th class="num">À ±10 près</th><th class="num">Bon côté de 150,5</th></tr></thead><tbody>
          ${bt.map((r, i) => `<tr${i === 0 ? ' style="font-weight:700"' : ""}><td>${i === 0 ? "🏆 " : ""}${r.name}</td><td class="num">${fmt.num(r.mae, 1)}</td><td class="num">${fmt.pct(r.within10, 0)}</td><td class="num">${fmt.pct(r.side, 0)}</td></tr>`).join("")}
          </tbody></table></div>
          <p class="muted" style="white-space:normal;margin:10px 0 0">Chaque méthode a prédit chaque tirage en n'utilisant que les tirages d'avant (${bt[0].n} prédictions). Aucune ne dépasse nettement 50 % sur « le bon côté de 150,5 » : c'est la preuve que les résultats précédents n'annoncent pas la somme suivante. L'estimation affichée plus haut est donc la meilleure possible.</p>`
        : `<p class="muted" style="text-align:center;white-space:normal">Ajoutez au moins 40 tirages (Administration → coller ou capturer les résultats) pour tester les méthodes sur vos données.</p>`}
      </div>`;
    requestAnimationFrame(() => document.querySelectorAll("#balls .nball").forEach((b) => { b.style.opacity = 1; b.style.transform = "none"; }));
    btn.disabled = false; btn.textContent = "Recalculer et tirer";
  },
};
