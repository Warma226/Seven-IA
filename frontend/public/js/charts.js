/* Graphiques sur <canvas>, sans dépendance externe (fonctionne hors ligne). */
const Charts = (() => {
  const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();

  function setup(canvas) {
    const dpr = window.devicePixelRatio || 1;
    const w = canvas.clientWidth, h = canvas.clientHeight;
    canvas.width = w * dpr; canvas.height = h * dpr;
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    ctx.font = "11px Inter, Segoe UI, Arial"; ctx.lineJoin = "round"; ctx.lineCap = "round";
    return { ctx, w, h };
  }

  function axes(ctx, w, h, pad, yMin, yMax, yFmt) {
    ctx.strokeStyle = css("--line"); ctx.fillStyle = css("--muted"); ctx.lineWidth = 1;
    const ticks = 5;
    for (let i = 0; i <= ticks; i++) {
      const v = yMin + (yMax - yMin) * (i / ticks);
      const y = h - pad.b - (h - pad.t - pad.b) * (i / ticks);
      ctx.setLineDash(i ? [3, 4] : []); ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(w - pad.r, y); ctx.stroke(); ctx.setLineDash([]);
      ctx.textAlign = "right"; ctx.fillText(yFmt(v), pad.l - 6, y + 4);
    }
  }

  /* Courbe : series = [{values:[...], color, dashed}], labels optionnels */
  function line(canvas, series, opts = {}) {
    const { ctx, w, h } = setup(canvas);
    const pad = { l: 44, r: 12, t: 12, b: 24 };
    const all = series.flatMap((s) => s.values).filter((v) => v !== null && v !== undefined);
    if (!all.length) { ctx.fillStyle = css("--muted"); ctx.fillText("Aucune donnée", w / 2 - 30, h / 2); return; }
    let yMin = opts.yMin ?? Math.min(...all), yMax = opts.yMax ?? Math.max(...all);
    if (yMin === yMax) { yMin -= 1; yMax += 1; }
    axes(ctx, w, h, pad, yMin, yMax, opts.yFmt || ((v) => Math.round(v)));
    const n = Math.max(...series.map((s) => s.values.length));
    const X = (i) => pad.l + (n <= 1 ? 0 : (w - pad.l - pad.r) * (i / (n - 1)));
    const Y = (v) => h - pad.b - (h - pad.t - pad.b) * ((v - yMin) / (yMax - yMin));
    for (const s of series) {
      ctx.strokeStyle = s.color; ctx.lineWidth = s.width || 2; ctx.setLineDash(s.dashed ? [6, 4] : []);
      ctx.beginPath();
      s.values.forEach((v, i) => { if (v === null) return; i ? ctx.lineTo(X(i), Y(v)) : ctx.moveTo(X(i), Y(v)); });
      ctx.stroke(); ctx.setLineDash([]);
      if (s.points && n <= 120) { ctx.fillStyle = s.color; s.values.forEach((v, i) => { ctx.beginPath(); ctx.arc(X(i), Y(v), 2.5, 0, 7); ctx.fill(); }); }
    }
  }

  /* Barres groupées : groups = [{label, values:[a,b]}], colors = [c1,c2] */
  function bars(canvas, groups, colors, opts = {}) {
    const { ctx, w, h } = setup(canvas);
    const pad = { l: 44, r: 12, t: 12, b: 36 };
    const all = groups.flatMap((g) => g.values).filter((v) => v !== null && v !== undefined);
    if (!all.length) { ctx.fillStyle = css("--muted"); ctx.fillText("Aucune donnée", w / 2 - 30, h / 2); return; }
    const yMax = (opts.yMax ?? Math.max(...all)) || 1;
    axes(ctx, w, h, pad, 0, yMax, opts.yFmt || ((v) => (v * 100).toFixed(0) + "%"));
    const gw = (w - pad.l - pad.r) / groups.length;
    const k = groups[0].values.length;
    const bw = Math.max(2, (gw * 0.8) / k);
    groups.forEach((g, i) => {
      g.values.forEach((v, j) => {
        if (v === null || v === undefined) return;
        const x = pad.l + i * gw + gw * 0.1 + j * bw;
        const bh = (h - pad.t - pad.b) * (v / yMax);
        ctx.fillStyle = colors[j]; ctx.beginPath();
        if (ctx.roundRect && bh > 2) ctx.roundRect(x, h - pad.b - bh, bw - 2, bh, [Math.min(4, bw / 2), Math.min(4, bw / 2), 0, 0]); else ctx.rect(x, h - pad.b - bh, bw - 2, bh);
        ctx.fill();
      });
      const every = Math.ceil(groups.length / 14);
      if (i % every === 0) { ctx.fillStyle = css("--muted"); ctx.textAlign = "center"; ctx.fillText(g.label, pad.l + i * gw + gw / 2, h - pad.b + 14); }
    });
  }

  return { line, bars, css };
})();
