/* Pages du tableau de bord. Chaque page : { toolbar: bool, render(view, ctx) } */
const COL_OBS = "#ee7a43", COL_THEO = "#6a5ae0";

const legend = () => `<div class="legend"><span><i style="background:${COL_OBS}"></i>Observé</span><span><i style="background:${COL_THEO}"></i>Théorique</span></div>`;
const disclaimer = (t) => `<p class="disclaimer">${fmt.esc(t || "Fréquences observées sur l'historique. Chaque tirage est indépendant : ces chiffres ne prédisent pas le prochain tirage.")}</p>`;
const scopeNote = (d) => `<p class="subtitle">${d.count ?? 0} tirage(s) analysé(s) — données : <b>${d.scope === "simulation" ? "simulation" : d.scope === "tout" ? "toutes sources" : "réelles"}</b>${d.window ? ` — fenêtre ${d.window}` : " — historique complet"}</p>`;
const qs = (ctx) => `window=${ctx.window}&scope=${ctx.scope}`;

const Pages = {
  /* ------------------------------------------------------------------ */
  accueil: {
    toolbar: false,
    async render(view) {
      const [st, sums, al] = await Promise.all([API.get("/api/status"), API.get("/api/analysis/sums?window=50"),
        API.get("/api/alerts?open=1&limit=99").catch(() => ({ items: [] }))]);
      const c = st.collector, last = st.last_draw, theo = sums.theoretical.mean;
      const statusLabel = { "connecté": "Source connectée", "reconnexion": "Reconnexion en cours", "non_configuré": "Source non configurée",
        "accès_refusé": "Accès refusé par la source", "arrêté": "Collecteur arrêté", "hors_ligne_statique": "Version en ligne (sans collecte automatique)" }[c.status] || c.status;
      const ord = (i) => (i === 0 ? "1re" : `${i + 1}e`);
      const delta = last ? last.total - theo : null;
      const deltaTxt = delta === null ? "" : delta === 0 ? "Exactement la moyenne théorique"
        : `${delta > 0 ? "+" : "−"}${fmt.num(Math.abs(delta), 1)} par rapport à la moyenne théorique (${fmt.num(theo, 1)})`;
      const nAl = al.items.length;
      view.innerHTML = `<div class="home">
        <div class="card hero" id="last-draw-card">
          <div class="hero-icon"><span class="ball">7</span></div>
          ${last ? `
            <div class="hero-number">${last.total}</div>
            <p class="hero-title">Somme du dernier tirage</p>
            <p class="hero-sub">${deltaTxt}</p>
            <div class="hero-balls">${last.numbers.map((n, i) => `<div class="slot"><span>${ord(i)}</span><div class="nball">${n}</div></div>`).join("")}</div>
            <div class="hero-meta">Partie ${fmt.esc(last.game_id)} · ${fmt.date(last.drawn_at)} · ${last.even_count} pair(s) / ${7 - last.even_count} impair(s) ${tag(last.source)}</div>`
          : `<div class="hero-number">—</div><p class="hero-title">Aucun tirage pour l'instant</p>
            <p class="hero-sub">Configurez une source, importez un CSV ou activez la simulation dans <a href="#/admin">Administration</a>.</p>`}
        </div>

        <div class="stats-shell">
          <h2>Statistiques</h2>
          <div class="stats-inner">
            <div class="stats-row">
              <div class="stat"><div class="l">Tirages</div><div class="v">${fmt.num(st.draws.total, 0)}</div><div class="s">enregistrés</div></div>
              <div class="stat"><div class="l">Moyenne</div><div class="v">${fmt.num(sums.mean, 1)}</div><div class="s">50 derniers</div></div>
              <div class="stat"><div class="l">Écart-type</div><div class="v">${fmt.num(sums.std, 1)}</div><div class="s">théo. ${fmt.num(sums.theoretical.std, 1)}</div></div>
              <div class="stat"><div class="l">Réception</div><div class="v" style="font-size:18px;margin-top:12px">${fmt.ago(c.last_draw_received_at)}</div><div class="s">dernier tirage reçu</div></div>
            </div>
            <div style="text-align:center">
              ${nAl ? `<a class="pill" href="#/alertes"><span class="spark">✦</span>${nAl} alerte${nAl > 1 ? "s" : ""} à consulter</a>`
                    : `<a class="pill" href="#/sommes"><span class="spark">✦</span>Voir les probabilités exactes</a>`}
            </div>
          </div>
        </div>

        <div class="card">
          <h2>Sommes — 50 derniers tirages</h2><canvas class="chart" id="home-chart"></canvas>
          <div class="legend"><span><i style="background:${COL_OBS}"></i>Somme</span><span><i style="background:${COL_THEO}"></i>Moyenne théorique ${fmt.num(theo, 1)}</span></div>
        </div>

        <div class="card">
          <h2>Source de données</h2>
          <p style="margin:0 0 6px"><b>${statusLabel}</b> — ${fmt.esc(c.connector.name)} ${c.connector.source === "simulation" ? tag("simulation") : ""}</p>
          <p class="muted" style="margin:0;white-space:normal">${c.last_error ? fmt.esc(c.last_error) : "Dernière interrogation " + fmt.ago(c.last_poll_at)}</p>
          <p class="muted" style="margin:8px 0 0">${Object.entries(st.draws.by_source).map(([k, v]) => `${SOURCE_LABEL[k] || k} : ${v}`).join(" · ") || ""}
            ${st.historical_mean_real !== null ? ` · moyenne réelle ${fmt.num(st.historical_mean_real, 2)}` : ""}</p>
        </div>
      </div>`;
      const vals = sums.series.map((s) => s.total);
      Charts.line(document.getElementById("home-chart"), [
        { values: vals, color: COL_OBS, points: true },
        { values: vals.map(() => theo), color: COL_THEO, dashed: true, width: 1.5 },
      ], { yMin: 28, yMax: 273 });
    },
  },

  /* ------------------------------------------------------------------ */
  sommes: {
    toolbar: true,
    async render(view, ctx) {
      const [s, t] = await Promise.all([API.get(`/api/analysis/sums?${qs(ctx)}`), API.get(`/api/analysis/thresholds?${qs(ctx)}`)]);
      view.innerHTML = `
        <h1>Analyse des sommes</h1>${scopeNote(s)}${disclaimer(s.disclaimer)}
        <div class="grid kpis">
          ${[["Moyenne", fmt.num(s.mean), `Théorique ${fmt.num(s.theoretical.mean, 1)}`],
             ["Médiane", fmt.num(s.median), ""],
             ["Écart-type", fmt.num(s.std), `Théorique ${fmt.num(s.theoretical.std)}`],
             ["Min / Max observés", s.min === null ? "—" : `${s.min} / ${s.max}`, "Possible : 28 / 273"],
             ["Variation moyenne", fmt.num(s.variations.mean_abs), "écart absolu entre 2 tirages"],
             ["Écart de moyenne (z)", s.mean_z_score === undefined ? "—" : fmt.z(s.mean_z_score), "|z| < 2 : rien d'inhabituel"],
          ].map(([l, v, h]) => `<div class="card kpi"><div class="label">${l}</div><div class="value">${v}</div><div class="hint">${h}</div></div>`).join("")}
        </div>
        <div class="card"><h2>Évolution des sommes</h2><canvas class="chart" id="c-series"></canvas></div>
        <div class="card"><h2>Distribution par intervalles</h2><canvas class="chart" id="c-hist"></canvas>${legend()}</div>
        <div class="card"><h2>Analyse des seuils</h2>
          <div class="form-row"><label>Seuils personnalisés (séparés par ;) — moins de</label><input id="xu" placeholder="ex. 140,5;160,5" size="14">
            <label>plus de</label><input id="xo" placeholder="ex. 145,5" size="14"><button id="xbtn">Calculer</button></div>
          <div class="table-wrap" id="thr"></div></div>
        <div class="card"><h2>Calculatrice de probabilité exacte</h2>
          <div class="form-row"><label>Seuil</label><input id="pthr" value="150,5" size="8"><button id="pbtn">Calculer</button><span id="pres" class="muted"></span></div></div>`;
      Charts.line(document.getElementById("c-series"), [
        { values: s.series.map((x) => x.total), color: COL_OBS },
        { values: s.series.map(() => s.theoretical.mean), color: COL_THEO, dashed: true, width: 1.5 },
      ]);
      Charts.bars(document.getElementById("c-hist"), s.histogram.map((b) => ({ label: `${b.from}`, values: [b.observed_frequency, b.probability] })), [COL_OBS, COL_THEO]);
      const renderThr = (data) => {
        document.getElementById("thr").innerHTML = `<table><thead><tr><th>Marché</th><th class="num">Probabilité théorique</th><th class="num">Fréquence observée</th>
          <th class="num">Réalisés</th><th class="num">Non réalisés</th><th class="num">Écart</th><th class="num">z</th></tr></thead><tbody>
          ${data.rows.map((r) => `<tr><td>${r.market}</td><td class="num">${fmt.pct(r.theoretical_probability, 2)}</td><td class="num">${fmt.pct(r.observed_frequency, 2)}</td>
            <td class="num">${r.hits}</td><td class="num">${r.misses}</td><td class="num">${fmt.gap(r.gap)}</td><td class="num">${fmt.z(r.z_score)}</td></tr>`).join("")}
          </tbody></table><p class="muted">z = écart en nombre d'écarts-types. Sur 12 marchés, un |z| proche de 2 de temps en temps est normal.</p>`;
      };
      renderThr(t);
      document.getElementById("xbtn").onclick = async () => {
        const xu = document.getElementById("xu").value.trim(), xo = document.getElementById("xo").value.trim();
        renderThr(await API.get(`/api/analysis/thresholds?${qs(ctx)}&extra_under=${encodeURIComponent(xu)}&extra_over=${encodeURIComponent(xo)}`));
      };
      document.getElementById("pbtn").onclick = async () => {
        const v = document.getElementById("pthr").value.replace(",", ".");
        const r = await API.get(`/api/probability/custom?threshold=${encodeURIComponent(v)}`);
        document.getElementById("pres").innerHTML = `P(somme &lt; ${fmt.num(r.threshold, 1)}) = <b>${fmt.pct(r.under, 3)}</b> · P(somme &gt; ${fmt.num(r.threshold, 1)}) = <b>${fmt.pct(r.over, 3)}</b>`;
      };
    },
  },

  /* ------------------------------------------------------------------ */
  numeros: {
    toolbar: true,
    async render(view, ctx) {
      const d = await API.get(`/api/analysis/numbers?${qs(ctx)}`);
      const maxF = Math.max(...d.numbers.map((n) => n.frequency || 0), 1 / 6);
      view.innerHTML = `<h1>Analyse des numéros</h1>${scopeNote(d)}${disclaimer(d.disclaimer)}
        <div class="card"><h2>Grille 1–42 (couleur = fréquence relative)</h2><div class="num-grid">
          ${d.numbers.map((n) => {
            const a = n.frequency === null ? 0 : n.frequency / maxF;
            return `<div class="num-cell" data-n="${n.number}" style="background:rgba(238,122,67,${(a * 0.42).toFixed(2)})">
              <div class="n">${n.number}</div><div class="f">${fmt.pct(n.frequency)}</div><div class="f">écart ${n.draws_since_last ?? "—"}</div></div>`;
          }).join("")}</div>
          <p class="muted">Probabilité théorique qu'un numéro sorte : ${fmt.pct(d.numbers[0].theoretical_probability, 2)} (7/42) à chaque tirage, quel que soit son historique.</p></div>
        <div class="card" id="num-detail"><p class="muted">Cliquez sur un numéro pour le détail.</p></div>
        <div class="card"><h2>Fréquences par numéro</h2><canvas class="chart" id="c-num"></canvas>${legend()}</div>
        ${d.uniformity_test ? `<div class="card"><h2>Test d'uniformité (khi-deux corrigé)</h2>
          <p>Statistique : <b>${fmt.num(d.uniformity_test.statistic)}</b> — ddl : ${d.uniformity_test.df} — valeur p ≈ <b>${fmt.num(d.uniformity_test.p_value, 4)}</b></p>
          <p class="muted">${d.uniformity_test.interpretation}. Valeur p < 0,01 sur un long historique : vérifier d'abord la qualité de la collecte.</p></div>` : ""}
        <div class="card table-wrap"><h2>Tableau complet</h2><table><thead><tr><th>N°</th><th class="num">Sorties</th><th class="num">Fréquence</th><th class="num">z</th>
          <th class="num">20 dern.</th><th class="num">50 dern.</th><th class="num">100 dern.</th><th class="num">500 dern.</th><th class="num">Tirages depuis</th><th>Dernière sortie</th></tr></thead><tbody>
          ${d.numbers.map((n) => `<tr><td><b>${n.number}</b></td><td class="num">${n.hits}</td><td class="num">${fmt.pct(n.frequency)}</td><td class="num">${fmt.z(n.z_score)}</td>
            ${["20", "50", "100", "500"].map((w) => `<td class="num">${n.windows[w].hits}</td>`).join("")}
            <td class="num">${n.draws_since_last ?? "—"}</td><td>${fmt.date(n.last_drawn_at)}</td></tr>`).join("")}</tbody></table></div>`;
      Charts.bars(document.getElementById("c-num"), d.numbers.map((n) => ({ label: String(n.number), values: [n.frequency, n.theoretical_probability] })), [COL_OBS, COL_THEO]);
      view.querySelectorAll(".num-cell").forEach((el) => el.onclick = () => {
        view.querySelectorAll(".num-cell").forEach((e) => e.classList.remove("sel")); el.classList.add("sel");
        const n = d.numbers[+el.dataset.n - 1];
        document.getElementById("num-detail").innerHTML = `<h2>Numéro ${n.number}</h2>
          <p>${n.parity}${n.color ? " · couleur " + fmt.esc(n.color) : ""} · ${n.hits} sorties sur ${d.count} tirages (attendu ${fmt.num(n.expected_hits, 1)})</p>
          <p>Dernière sortie : ${fmt.date(n.last_drawn_at)} (partie ${fmt.esc(n.last_game_id || "—")}), il y a ${n.draws_since_last ?? "—"} tirage(s).</p>
          <p class="muted">Un numéro « en retard » n'a pas plus de chances de sortir : la probabilité reste ${fmt.pct(n.theoretical_probability, 2)}.</p>`;
      });
    },
  },

  /* ------------------------------------------------------------------ */
  couleurs: {
    toolbar: true,
    async render(view, ctx) {
      const d = await API.get(`/api/analysis/colors?${qs(ctx)}`);
      if (!d.enabled) {
        view.innerHTML = `<h1>Analyse des couleurs</h1><div class="card"><p>${fmt.esc(d.message)}</p>
          <p class="muted">Les règles exactes (quelle boule porte quelle couleur) doivent être recopiées depuis la page Règles du jeu 7Bet sur MelBet. Le système n'invente pas cette répartition.</p></div>`;
        return;
      }
      view.innerHTML = `<h1>Analyse des couleurs</h1>${scopeNote(d)}${disclaimer(d.disclaimer)}
        ${d.verified ? "" : `<div class="sim-banner">Répartition des couleurs non marquée comme vérifiée (colors_verified=false).</div>`}
        ${Object.entries(d.colors).map(([name, c]) => `<div class="card"><h2>${fmt.esc(name)} — ${c.size} boules</h2>
          ${balls(c.balls, true)}
          <p>Nombre moyen par tirage : <b>${fmt.num(c.mean_count)}</b> (théorique ${fmt.num(c.expected_count)}) · Somme moyenne : <b>${fmt.num(c.mean_sum)}</b> (théorique ${fmt.num(c.expected_sum)})</p>
          <div class="grid two"><div class="table-wrap"><table><thead><tr><th>Boules ${fmt.esc(name)}</th><th class="num">Théorique</th><th class="num">Observé</th><th class="num">Nb</th></tr></thead><tbody>
            ${c.count_distribution.map((r) => `<tr><td>${r.count}</td><td class="num">${fmt.pct(r.theoretical_probability, 2)}</td><td class="num">${fmt.pct(r.observed_frequency, 2)}</td><td class="num">${r.hits}</td></tr>`).join("")}</tbody></table></div>
          <div class="table-wrap"><table><thead><tr><th>Somme de la couleur</th><th class="num">Théorique</th><th class="num">Observé</th><th class="num">z</th></tr></thead><tbody>
            ${c.sum_over.map((r) => `<tr><td>${fmt.esc(r.market)}</td><td class="num">${fmt.pct(r.theoretical_probability, 2)}</td><td class="num">${fmt.pct(r.observed_frequency, 2)}</td><td class="num">${fmt.z(r.z_score)}</td></tr>`).join("")}</tbody></table></div></div></div>`).join("")}`;
    },
  },

  /* ------------------------------------------------------------------ */
  "pair-impair": {
    toolbar: true,
    async render(view, ctx) {
      const d = await API.get(`/api/analysis/parity?${qs(ctx)}`);
      view.innerHTML = `<h1>Pair / Impair</h1>${scopeNote(d)}${disclaimer(d.disclaimer)}
        <div class="grid kpis"><div class="card kpi"><div class="label">Pairs par tirage (moyenne)</div><div class="value">${fmt.num(d.mean_even)}</div><div class="hint">Théorique ${fmt.num(d.theoretical_mean_even)}</div></div></div>
        <div class="card"><h2>Répartitions</h2><canvas class="chart" id="c-par"></canvas>${legend()}</div>
        <div class="card table-wrap"><table><thead><tr><th>Pairs / Impairs</th><th class="num">Probabilité théorique</th><th class="num">Fréquence observée</th><th class="num">Nb</th><th class="num">Écart</th></tr></thead><tbody>
          ${d.rows.map((r) => `<tr><td>${r.even} / ${r.odd}</td><td class="num">${fmt.pct(r.theoretical_probability, 2)}</td><td class="num">${fmt.pct(r.observed_frequency, 2)}</td><td class="num">${r.hits}</td><td class="num">${fmt.gap(r.gap)}</td></tr>`).join("")}
        </tbody></table><p class="muted">Avec 21 pairs et 21 impairs, « plus de pairs » et « plus d'impairs » ont chacun exactement 50 % de chances (7 boules : pas d'égalité possible).</p></div>`;
      Charts.bars(document.getElementById("c-par"), d.rows.map((r) => ({ label: `${r.even}P/${r.odd}I`, values: [r.observed_frequency, r.theoretical_probability] })), [COL_OBS, COL_THEO]);
    },
  },

  /* ------------------------------------------------------------------ */
  historique: {
    toolbar: false,
    state: { offset: 0, limit: 50 },
    async render(view) {
      const st = this.state;
      const f = (id) => document.getElementById(id)?.value || "";
      const draw = async () => {
        const p = new URLSearchParams({ limit: st.limit, offset: st.offset });
        for (const k of ["source", "min_sum", "max_sum", "number", "date_from", "date_to"]) if (f("h-" + k)) p.set(k, f("h-" + k));
        const d = await API.get(`/api/draws?${p}`);
        document.getElementById("h-table").innerHTML = `<table><thead><tr><th>Date</th><th>Partie</th><th>Numéros</th><th class="num">Somme</th><th class="num">Pairs</th><th>Source</th></tr></thead><tbody>
          ${d.items.map((r) => `<tr><td>${fmt.date(r.drawn_at)}</td><td>${fmt.esc(r.game_id)}</td><td>${r.numbers.join(" · ")}</td><td class="num"><b>${r.total}</b></td><td class="num">${r.even_count}</td><td>${tag(r.source)}</td></tr>`).join("") || `<tr><td colspan="6" class="muted">Aucun tirage</td></tr>`}
          </tbody></table><div class="pager"><button id="h-prev" ${st.offset ? "" : "disabled"}>◀</button>
          <span>${d.total ? st.offset + 1 : 0}–${Math.min(st.offset + st.limit, d.total)} sur ${d.total}</span>
          <button id="h-next" ${st.offset + st.limit < d.total ? "" : "disabled"}>▶</button></div>`;
        document.getElementById("h-prev").onclick = () => { st.offset = Math.max(0, st.offset - st.limit); draw(); };
        document.getElementById("h-next").onclick = () => { st.offset += st.limit; draw(); };
      };
      view.innerHTML = `<h1>Historique des tirages</h1>
        <div class="card"><div class="form-row">
          <label>Source</label><select id="h-source"><option value="">Toutes</option><option value="live">Direct</option><option value="import">Import</option><option value="manual">Saisie</option><option value="simulation">Simulation</option></select>
          <label>Somme min</label><input id="h-min_sum" type="number" style="width:80px">
          <label>max</label><input id="h-max_sum" type="number" style="width:80px">
          <label>Contient le n°</label><input id="h-number" type="number" min="1" max="42" style="width:70px">
          <label>Du</label><input id="h-date_from" type="date"><label>au</label><input id="h-date_to" type="date">
          <button class="primary" id="h-go">Filtrer</button>
          <button type="button" id="h-export">Export CSV</button></div>
          <div class="table-wrap" id="h-table"></div></div>`;
      document.getElementById("h-go").onclick = () => { st.offset = 0; draw(); };
      document.getElementById("h-export").onclick = () => {
        if (window.SEPT_STATIC) API.download("sept-intelligence-tirages.csv", LocalEngine.exportCSV());
        else location.href = "api/draws/export.csv";
      };
      await draw();
    },
  },

  /* ------------------------------------------------------------------ */
  cotes: {
    toolbar: false,
    async render(view) {
      const d = await API.get("/api/odds/compare");
      view.innerHTML = `<h1>Cotes</h1>
        <p class="disclaimer">${fmt.esc(d.warning)}</p>
        ${d.markets.length ? d.markets.map((m) => `<div class="card table-wrap"><h2>${fmt.esc(m.market)}</h2>
          ${m.error ? `<p class="neg">${fmt.esc(m.error)}</p>` : `<p class="muted">Marge du bookmaker : ${m.margin_percent === null ? "— (une seule sélection connue)" : fmt.num(m.margin_percent) + " %"}</p>
          <table><thead><tr><th>Sélection</th><th class="num">Cote</th><th class="num">Prob. implicite brute</th><th class="num">Prob. implicite sans marge</th><th class="num">Prob. théorique</th><th class="num">Écart (théo − brute)</th><th class="num">Espérance / 1 misé</th></tr></thead><tbody>
          ${m.rows.map((r) => `<tr><td>${fmt.esc(r.selection)}</td><td class="num">${fmt.num(r.odd)}</td><td class="num">${fmt.pct(r.implied_probability_raw, 2)}</td><td class="num">${fmt.pct(r.implied_probability_fair, 2)}</td>
            <td class="num">${fmt.pct(r.theoretical_probability, 2)}</td><td class="num">${fmt.gap(r.gap_raw)}</td><td class="num">${r.expected_value_per_unit === null ? "—" : `<span class="${r.expected_value_per_unit >= 0 ? "pos" : "neg"}">${fmt.num(r.expected_value_per_unit, 3)}</span>`}</td></tr>`).join("")}
          </tbody></table>`}</div>`).join("") : `<div class="card"><p class="muted">Aucune cote enregistrée. Les cotes arrivent automatiquement si la source autorisée les expose, ou peuvent être saisies ci-dessous (administrateur).</p></div>`}
        <div class="card"><h2>Saisir des cotes (administrateur)</h2>
          <div class="form-row"><label>Marché</label><select id="o-market"><option value="total">total (somme)</option><option value="pair_impair">pair_impair</option><option value="numero">numero</option></select></div>
          <p class="muted">Une sélection par ligne : <code>libellé;cote</code> — ex. <code>Plus de 150.5;1.90</code> et <code>Moins de 150.5;1.90</code></p>
          <textarea id="o-lines" placeholder="Plus de 150.5;1.90&#10;Moins de 150.5;1.90"></textarea>
          <div class="form-row" style="margin-top:8px"><button class="primary" id="o-send">Enregistrer</button><span id="o-res" class="muted"></span></div></div>`;
      document.getElementById("o-send").onclick = async () => {
        try {
          const selections = document.getElementById("o-lines").value.split("\n").map((l) => l.trim()).filter(Boolean).map((l) => {
            const i = l.lastIndexOf(";"); return { selection: l.slice(0, i).trim(), odd: parseFloat(l.slice(i + 1).replace(",", ".")) };
          });
          await API.send("POST", "/api/odds", { market: document.getElementById("o-market").value, selections });
          App.route();
        } catch (e) { document.getElementById("o-res").textContent = e.message; }
      };
    },
  },

  /* ------------------------------------------------------------------ */
  alertes: {
    toolbar: false,
    async render(view) {
      const d = await API.get("/api/alerts?limit=200");
      view.innerHTML = `<h1>Alertes</h1><div class="card table-wrap"><table><thead><tr><th>Date</th><th>Type</th><th>Gravité</th><th>Message</th><th></th></tr></thead><tbody>
        ${d.items.map((a) => `<tr><td>${fmt.date(a.created_at)}</td><td>${fmt.esc(a.kind)}</td><td class="sev-${a.severity}">${a.severity}</td>
          <td style="white-space:normal">${fmt.esc(a.message)}</td><td>${a.acknowledged ? `<span class="muted">vu</span>` : `<button data-ack="${a.id}">Marquer vu</button>`}</td></tr>`).join("") || `<tr><td colspan="5" class="muted">Aucune alerte</td></tr>`}
        </tbody></table></div>`;
      view.querySelectorAll("[data-ack]").forEach((b) => b.onclick = async () => {
        try { await API.send("POST", `/api/alerts/${b.dataset.ack}/ack`); App.route(); App.refreshBadge(); }
        catch (e) { App.toast(e.message + " (jeton administrateur requis)"); }
      });
    },
  },

  /* ------------------------------------------------------------------ */
  admin: {
    toolbar: false,
    async render(view) {
      if (window.SEPT_STATIC) return Pages._adminStatic(view);
      if (!API.token()) {
        view.innerHTML = `<h1>Administration</h1><div class="card"><p>Saisissez le jeton administrateur (valeur ADMIN_TOKEN du fichier .env).</p>
          <div class="form-row"><input type="password" id="a-tok" size="40"><button class="primary" id="a-login">Se connecter</button><span id="a-err" class="neg"></span></div></div>`;
        document.getElementById("a-login").onclick = async () => {
          API.setToken(document.getElementById("a-tok").value.trim());
          try { await API.get("/api/admin/check"); App.route(); } catch (e) { API.setToken(""); document.getElementById("a-err").textContent = e.message; }
        };
        return;
      }
      let conn, db, logs, rules;
      try {
        [conn, db, logs, rules] = await Promise.all([API.get("/api/admin/connector"), API.get("/api/admin/db"), API.get("/api/admin/logs?limit=100"), API.get("/api/rules")]);
      } catch (e) { API.setToken(""); throw e; }
      view.innerHTML = `<h1>Administration</h1>
        <div class="grid two">
          <div class="card"><h2>Connecteur</h2>
            <p>Type actif : <b>${fmt.esc(conn.config.type)}</b> — état : <b>${fmt.esc(conn.state.status)}</b></p>
            ${conn.state.last_error ? `<p class="neg" style="white-space:normal">${fmt.esc(conn.state.last_error)}</p>` : ""}
            <p class="muted">Insérés : ${conn.state.draws_inserted} · doublons : ${conn.state.duplicates} · rejetés : ${conn.state.invalid} · échecs consécutifs : ${conn.state.consecutive_failures}</p>
            <div class="form-row"><button id="a-poll">Interroger maintenant</button><button id="a-restart">Redémarrer</button>
              <button id="a-sim">Activer la simulation</button><button id="a-none">Désactiver</button></div>
            <details><summary>Configuration JSON (config/connector.json)</summary>
              <textarea id="a-cfg" style="min-height:300px">${fmt.esc(JSON.stringify(conn.config, null, 2))}</textarea>
              <div class="form-row"><button class="primary" id="a-save">Enregistrer et appliquer</button></div></details></div>
          <div class="card"><h2>Serveur et base de données</h2>
            <p>Moteur : <b>${db.engine}</b>${db.path ? ` — ${fmt.esc(db.path)}` : ""}</p>
            <p>Taille : ${db.size_bytes ? fmt.num(db.size_bytes / 1048576) + " Mo" : "—"} · tirages : ${db.draws.total} · cotes : ${db.odds_rows} · alertes : ${db.alerts}</p>
            <div class="form-row"><button id="a-backup">Sauvegarder maintenant</button><button class="danger" id="a-purge">Purger les tirages simulés</button></div>
            <h2 style="margin-top:16px">Import CSV</h2>
            <p class="muted">En-têtes acceptés : <code>game_id;drawn_at;n1;…;n7</code> ou <code>game_id;drawn_at;numbers</code> (numbers = 3-12-18-25-30-33-41).</p>
            <div class="form-row"><input type="file" id="a-file" accept=".csv,text/csv"><button id="a-import">Importer</button></div>
            <h2 style="margin-top:16px">Coller des résultats</h2>
            <p class="muted" style="white-space:normal">Ouvrez la page Résultats de MelBet (TV-Games → 7Bet) dans votre navigateur, sélectionnez le tableau, copiez (Ctrl+C) et collez ici. Les suites de 7 numéros, les dates et les n° de partie sont détectés automatiquement.</p>
            <textarea id="p-text" placeholder="Collez ici le texte copié depuis la page de résultats…" style="min-height:110px"></textarea>
            <div class="form-row" style="margin-top:8px"><button id="p-preview">Prévisualiser</button><button class="primary" id="p-send">Importer</button></div>
            <div id="p-res" class="muted" style="white-space:normal"></div>
            <h2 style="margin-top:16px">Saisie manuelle</h2>
            <div class="form-row"><input id="m-id" placeholder="ID partie (facultatif)" size="16"><input id="m-nums" placeholder="7 numéros : 3 12 18 25 30 33 41" size="30">
              <input id="m-date" type="datetime-local"><button id="m-add">Ajouter</button></div>
            <p id="a-res" class="muted"></p></div>
        </div>
        ${Pages._captureCard()}
        <div class="card"><h2>Règles du jeu et paramètres d'analyse (config/game_rules.json)</h2>
          <p class="muted">Recopiez ici la répartition officielle des couleurs et ajustez les seuils. Les couleurs doivent couvrir les 42 numéros sans doublon.</p>
          <textarea id="a-rules" style="min-height:260px">${fmt.esc(JSON.stringify(rules, null, 2))}</textarea>
          <div class="form-row"><button class="primary" id="a-rules-save">Enregistrer les règles</button></div></div>
        <div class="card table-wrap"><h2>Journaux récents</h2><table><thead><tr><th>Date</th><th>Niveau</th><th>Composant</th><th>Message</th></tr></thead><tbody>
          ${logs.items.map((l) => `<tr><td>${fmt.date(l.created_at)}</td><td class="${l.level === "ERROR" ? "neg" : l.level === "WARNING" ? "sev-warning" : ""}">${l.level}</td><td>${fmt.esc(l.component)}</td><td style="white-space:normal">${fmt.esc(l.message)}</td></tr>`).join("")}</tbody></table></div>
        <button id="a-logout">Se déconnecter</button>`;
      const res = (t) => document.getElementById("a-res").textContent = t;
      const act = (id, fn) => document.getElementById(id).onclick = async () => { try { await fn(); } catch (e) { App.toast(e.message); } };
      const applyCfg = async (cfg) => { await API.send("PUT", "/api/admin/connector", cfg); App.route(); };
      act("a-poll", async () => { const r = await API.send("POST", "/api/admin/connector/poll"); App.toast(JSON.stringify(r.data.report || r.data.error)); App.route(); });
      act("a-restart", async () => { await API.send("POST", "/api/admin/connector/restart"); App.route(); });
      act("a-sim", () => applyCfg({ ...conn.config, type: "simulation" }));
      act("a-none", () => applyCfg({ ...conn.config, type: "none" }));
      act("a-save", () => applyCfg(JSON.parse(document.getElementById("a-cfg").value)));
      act("a-backup", async () => { const r = await API.send("POST", "/api/admin/backup"); res("Sauvegarde : " + (r.data.backup || r.data.error)); });
      act("a-purge", async () => { if (!confirm("Supprimer tous les tirages simulés ?")) return; const r = await API.send("DELETE", "/api/admin/draws?source=simulation"); res(`${r.data.deleted} tirages supprimés`); });
      act("a-import", async () => {
        const f = document.getElementById("a-file").files[0]; if (!f) return res("Choisissez un fichier");
        const r = await API.send("POST", "/api/import/csv", await f.text(), "text/csv");
        res(`${r.data.rows} lignes : ${r.data.inserted} ajoutées, ${r.data.duplicates} doublons, ${r.data.invalid} rejetées` + (r.data.errors.length ? ` — ex. ligne ${r.data.errors[0].line} : ${r.data.errors[0].error}` : ""));
      });
      act("m-add", async () => {
        const dt = document.getElementById("m-date").value;
        const r = await API.send("POST", "/api/draws", { game_id: document.getElementById("m-id").value || null,
          numbers: document.getElementById("m-nums").value, drawn_at: dt ? new Date(dt).toISOString() : null });
        res(r.data.status === "inserted" ? `Ajouté : somme ${r.data.draw.total}` : r.data.status === "duplicate" ? "Déjà enregistré" : "Refusé : " + r.data.error);
      });
      Pages._bindPaste(act);
      act("a-rules-save", async () => { await API.send("PUT", "/api/admin/rules", JSON.parse(document.getElementById("a-rules").value)); App.toast("Règles enregistrées"); });
      act("a-logout", async () => { API.setToken(""); App.route(); });
    },
  },
  _bindPaste(act) {
    const show = (rows) => rows.length
      ? `<b>${rows.length} tirage(s) détecté(s)</b><br>` + rows.slice(0, 20).map((r) => `${fmt.esc(r.game_id || "—")} · ${fmt.esc(r.drawn_at || "date inconnue")} · ${r.numbers.join("-")}${r.total ? " (somme " + r.total + ")" : ""}`).join("<br>") + (rows.length > 20 ? "<br>…" : "")
      : "Aucune suite de 7 numéros (1 à 42) détectée dans ce texte.";
    act("p-preview", async () => { document.getElementById("p-res").innerHTML = show(LocalEngine.parsePasted(document.getElementById("p-text").value)); });
    act("p-send", async () => {
      const r = await API.send("POST", "/api/import/paste", document.getElementById("p-text").value, "text/plain");
      document.getElementById("p-res").innerHTML = `${r.data.inserted} ajouté(s), ${r.data.duplicates} doublon(s), ${r.data.invalid} rejeté(s)` +
        (r.data.errors.length ? ` — ${fmt.esc(r.data.errors[0].error)}` : "");
      if (r.data.inserted) document.getElementById("p-text").value = "";
    });
  },

  async _adminStatic(view) {
    const [st, rules, logs] = await Promise.all([API.get("/api/status"), API.get("/api/rules"), API.get("/api/admin/logs")]);
    view.innerHTML = `<h1>Administration</h1>
      <p class="subtitle">Version en ligne : les données restent dans ce navigateur (${st.draws.total} tirage(s)). Pensez à exporter une sauvegarde.</p>
      <div class="grid two">
        <div class="card"><h2>Ajouter des résultats</h2>
          <h2>Import CSV</h2>
          <p class="muted">En-têtes : <code>game_id;drawn_at;n1;…;n7</code> ou <code>game_id;drawn_at;numbers</code></p>
          <div class="form-row"><input type="file" id="a-file" accept=".csv,text/csv"><button id="a-import">Importer</button></div>
          ${`
            <h2 style="margin-top:16px">Coller des résultats</h2>
            <p class="muted" style="white-space:normal">Ouvrez la page Résultats de MelBet (TV-Games → 7Bet), sélectionnez le tableau, copiez (Ctrl+C) et collez ici. Les suites de 7 numéros, les dates et les n° de partie sont détectés automatiquement.</p>
            <textarea id="p-text" placeholder="Collez ici le texte copié depuis la page de résultats…" style="min-height:110px"></textarea>
            <div class="form-row" style="margin-top:8px"><button id="p-preview">Prévisualiser</button><button class="primary" id="p-send">Importer</button></div>
            <div id="p-res" class="muted" style="white-space:normal"></div>`}
          <h2 style="margin-top:16px">Saisie manuelle</h2>
          <div class="form-row"><input id="m-id" placeholder="ID partie (facultatif)" size="16"><input id="m-nums" placeholder="3 12 18 25 30 33 41" size="24">
            <input id="m-date" type="datetime-local"><button id="m-add">Ajouter</button></div>
          <p id="a-res" class="muted"></p></div>
        <div class="card"><h2>Données de ce navigateur</h2>
          <div class="form-row"><label>Simuler</label><input id="s-n" type="number" value="300" min="1" max="5000" style="width:90px"><button id="s-go">Générer des tirages simulés</button></div>
          <div class="form-row"><button id="b-exp">Exporter une sauvegarde (.json)</button><input type="file" id="b-file" accept=".json" hidden><button id="b-imp">Restaurer une sauvegarde</button></div>
          <div class="form-row"><button id="h-csv">Exporter les tirages (.csv)</button></div>
          <div class="form-row"><button class="danger" id="d-sim">Purger la simulation</button><button class="danger" id="d-all">Tout effacer</button></div>
          <h2 style="margin-top:16px">Collecte automatique MelBet</h2>
          <p class="muted" style="white-space:normal">Impossible depuis une page GitHub : un site statique ne peut ni tourner en continu ni interroger MelBet (navigateur bloqué par la politique CORS, et aucune API publique). La collecte automatique se fait avec la version serveur (install_windows.bat ou VPS) dès qu'un accès officiel est obtenu — voir docs/DEMANDE_ACCES_TVBET_MELBET.md.</p></div>
      </div>
      ${Pages._captureCard()}
      <div class="card"><h2>Règles du jeu (couleurs, seuils)</h2>
        <textarea id="a-rules" style="min-height:240px">${fmt.esc(JSON.stringify(rules, null, 2))}</textarea>
        <div class="form-row"><button class="primary" id="a-rules-save">Enregistrer les règles</button></div></div>
      <div class="card table-wrap"><h2>Journal</h2><table><tbody>${logs.items.slice(0, 50).map((l) => `<tr><td>${fmt.date(l.created_at)}</td><td>${fmt.esc(l.component)}</td><td style="white-space:normal">${fmt.esc(l.message)}</td></tr>`).join("") || `<tr><td class="muted">Vide</td></tr>`}</tbody></table></div>`;
    const res = (t) => (document.getElementById("a-res").textContent = t);
    const act = (id, fn) => (document.getElementById(id).onclick = async () => { try { await fn(); } catch (e) { App.toast(e.message); } });
    Pages._bindPaste(act);
    act("a-import", async () => { const f = document.getElementById("a-file").files[0]; if (!f) return res("Choisissez un fichier");
      const r = await API.send("POST", "/api/import/csv", await f.text(), "text/csv"); res(`${r.data.rows} lignes : ${r.data.inserted} ajoutées, ${r.data.duplicates} doublons, ${r.data.invalid} rejetées`); });
    act("m-add", async () => { const dt = document.getElementById("m-date").value;
      const r = await API.send("POST", "/api/draws", { game_id: document.getElementById("m-id").value || null, numbers: document.getElementById("m-nums").value, drawn_at: dt ? new Date(dt).toISOString() : null });
      res(r.data.status === "inserted" ? `Ajouté : somme ${r.data.draw.total}` : r.data.status === "duplicate" ? "Déjà enregistré" : "Refusé : " + r.data.error); });
    act("s-go", async () => { await API.send("POST", "/api/admin/simulate", { count: +document.getElementById("s-n").value }); App.route(); });
    act("b-exp", async () => API.download(`sept-sauvegarde-${new Date().toISOString().slice(0, 10)}.json`, JSON.stringify(await API.get("/api/admin/backup")), "application/json"));
    act("b-imp", async () => document.getElementById("b-file").click());
    document.getElementById("b-file").onchange = async (e) => { try { const r = await API.send("POST", "/api/admin/restore", JSON.parse(await e.target.files[0].text())); App.toast(`${r.data.draws} tirages restaurés`); App.route(); } catch (err) { App.toast(err.message); } };
    act("h-csv", async () => API.download("sept-intelligence-tirages.csv", LocalEngine.exportCSV()));
    act("d-sim", async () => { if (confirm("Supprimer les tirages simulés ?")) { await API.send("DELETE", "/api/admin/draws?source=simulation"); App.route(); } });
    act("d-all", async () => { if (confirm("Effacer TOUTES les données de ce navigateur ?")) { await API.send("DELETE", "/api/admin/draws?source=tout"); App.route(); } });
    act("a-rules-save", async () => { await API.send("PUT", "/api/admin/rules", JSON.parse(document.getElementById("a-rules").value)); App.toast("Règles enregistrées"); });
  },
};
