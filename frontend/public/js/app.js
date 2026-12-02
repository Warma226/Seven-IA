/* Routage, connexion temps réel, rafraîchissement. */
const App = {
  ctx: { window: 100, scope: "auto" },
  current: null,
  refreshTimer: null,

  async route() {
    const page = (location.hash.replace("#/", "") || "tirer");
    const def = Pages[page] || Pages.tirer;
    document.body.classList.toggle("simple-mode", !!def.simple);
    App.current = page;
    document.querySelectorAll(".sidebar a").forEach((a) => a.classList.toggle("active", a.dataset.page === page));
    document.getElementById("toolbar").hidden = !def.toolbar;
    document.getElementById("sidebar").classList.remove("open");
    const view = document.getElementById("view");
    try {
      await def.render(view, App.ctx);
    } catch (e) {
      view.innerHTML = `<div class="card"><p class="neg">Erreur : ${fmt.esc(e.message)}</p></div>`;
    }
    App.updateSimBanner();
  },

  async updateSimBanner() {
    try {
      const st = await API.get("/api/status");
      const bySrc = st.draws.by_source || {};
      const real = (bySrc.live || 0) + (bySrc.import || 0) + (bySrc.manual || 0);
      const sim = st.collector.connector.source === "simulation" || (!real && bySrc.simulation);
      const scopeSim = App.ctx.scope === "simulation" || App.ctx.scope === "tout";
      document.getElementById("sim-banner").hidden = !(sim || (scopeSim && bySrc.simulation));
      App.setConn(st.collector.status);
    } catch (e) { /* ignore */ }
  },

  setConn(status) {
    const el = document.getElementById("conn");
    el.classList.remove("ok", "warn", "bad");
    const map = { "connecté": ["ok", "Source connectée"], "reconnexion": ["warn", "Reconnexion…"], "non_configuré": ["warn", "Source non configurée"],
      "accès_refusé": ["bad", "Accès refusé"], "arrêté": ["bad", "Collecteur arrêté"], "hors_ligne": ["bad", "Serveur injoignable"], "hors_ligne_statique": ["warn", "Version en ligne (sans serveur)"] };
    const [cls, label] = map[status] || ["warn", status];
    el.classList.add(cls);
    document.getElementById("conn-label").textContent = label;
  },

  async refreshBadge() {
    try {
      const d = await API.get("/api/alerts?open=1&limit=99");
      const b = document.getElementById("alert-badge");
      b.textContent = d.items.length; b.hidden = !d.items.length;
    } catch (e) { /* ignore */ }
  },

  toast(msg) {
    const t = document.getElementById("toast");
    t.textContent = msg; t.hidden = false;
    clearTimeout(App._toastTimer); App._toastTimer = setTimeout(() => (t.hidden = true), 5000);
  },

  onMessage(msg) {
    if (msg.type === "status" || msg.type === "hello") App.setConn(msg.collector.status);
    if (msg.type === "draw") {
      App.toast(`Nouveau tirage ${msg.draw.game_id} : ${msg.draw.numbers.join(" - ")} — somme ${msg.draw.total}`);
      if (["accueil", "sommes", "numeros", "pair-impair", "couleurs", "historique"].includes(App.current)) {
        clearTimeout(App.refreshTimer); App.refreshTimer = setTimeout(() => App.route(), 400);
      }
    }
    if (msg.type === "refresh") App.route();
    if (msg.type === "alert") { App.refreshBadge(); if (msg.alert.severity !== "info") App.toast(msg.alert.message); }
  },

  init() {
    document.getElementById("static-banner").hidden = !window.SEPT_STATIC;
    Capture.init();
    window.addEventListener("hashchange", App.route);
    document.getElementById("menu-btn").onclick = () => document.getElementById("sidebar").classList.toggle("open");
    document.getElementById("window-select").onchange = (e) => { App.ctx.window = +e.target.value; App.route(); };
    document.getElementById("scope-select").onchange = (e) => { App.ctx.scope = e.target.value; App.route(); };
    window.addEventListener("resize", () => { clearTimeout(App._rs); App._rs = setTimeout(App.route, 300); });
    API.connectWS(App.onMessage, (up) => { if (!up) App.setConn("hors_ligne"); });
    App.route();
    App.refreshBadge();
    setInterval(() => { if (App.current === "accueil") App.route(); }, 30000);
  },
};
document.addEventListener("DOMContentLoaded", App.init);
