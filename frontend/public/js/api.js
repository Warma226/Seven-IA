/* Accès à l'API et au WebSocket. */
const API = {
  token() { return sessionStorage.getItem("sept_admin_token") || ""; },
  setToken(t) { if (t) sessionStorage.setItem("sept_admin_token", t); else sessionStorage.removeItem("sept_admin_token"); },

  async get(path) {
    if (window.SEPT_STATIC) return API._local("GET", path);
    const r = await fetch(path, { headers: { "X-Admin-Token": API.token() } });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.error || `HTTP ${r.status}`);
    return data;
  },
  async send(method, path, body, contentType = "application/json") {
    if (window.SEPT_STATIC) return API._localSend(method, path, body);
    const r = await fetch(path, {
      method,
      headers: { "Content-Type": contentType, "X-Admin-Token": API.token() },
      body: body === undefined ? undefined : (contentType === "application/json" ? JSON.stringify(body) : body),
    });
    const data = await r.json().catch(() => ({}));
    if (!r.ok && r.status !== 409 && r.status !== 422) throw new Error(data.error || `HTTP ${r.status}`);
    return { status: r.status, data };
  },

  _local(method, path, body) {
    const r = LocalEngine.handle(method, path, body);
    if (r.status >= 400 && r.status !== 409 && r.status !== 422) throw new Error(r.data.error || `Erreur ${r.status}`);
    return method === "GET" ? r.data : r;
  },
  async _localSend(method, path, body) { return API._local(method, path, body); },
  download(filename, text, type = "text/csv;charset=utf-8") {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([text], { type })); a.download = filename; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  },

  connectWS(onMessage, onState) {
    if (window.SEPT_STATIC) { onState(true); return; }
    const proto = location.protocol === "https:" ? "wss" : "ws";
    let ws, retry = 1000, pingTimer;
    const open = () => {
      ws = new WebSocket(`${proto}://${location.host}/ws`);
      ws.onopen = () => { retry = 1000; onState(true); pingTimer = setInterval(() => { try { ws.send("ping"); } catch (e) {} }, 25000); };
      ws.onmessage = (ev) => { try { onMessage(JSON.parse(ev.data)); } catch (e) { console.error(e); } };
      ws.onclose = () => { clearInterval(pingTimer); onState(false); setTimeout(open, retry); retry = Math.min(retry * 2, 30000); };
      ws.onerror = () => ws.close();
    };
    open();
  },
};

const fmt = {
  pct(x, d = 1) { return x === null || x === undefined ? "—" : (x * 100).toFixed(d).replace(".", ",") + " %"; },
  num(x, d = 2) { return x === null || x === undefined ? "—" : Number(x).toLocaleString("fr-FR", { maximumFractionDigits: d }); },
  gap(x) {
    if (x === null || x === undefined) return "—";
    const s = (x * 100).toFixed(2).replace(".", ",");
    return `<span class="${x > 0 ? "pos" : x < 0 ? "neg" : ""}">${x > 0 ? "+" : ""}${s} pts</span>`;
  },
  z(x) { return x === null || x === undefined ? "—" : `<span class="${Math.abs(x) >= 3 ? "neg" : Math.abs(x) >= 2 ? "sev-warning" : ""}">${x.toFixed(2).replace(".", ",")}</span>`; },
  date(iso) { if (!iso) return "—"; const d = new Date(iso); return d.toLocaleString("fr-FR"); },
  ago(iso) {
    if (!iso) return "jamais";
    const s = Math.round((Date.now() - new Date(iso).getTime()) / 1000);
    if (s < 60) return `il y a ${s} s`; if (s < 3600) return `il y a ${Math.round(s / 60)} min`;
    if (s < 86400) return `il y a ${Math.round(s / 3600)} h`; return `il y a ${Math.round(s / 86400)} j`;
  },
  esc(s) { return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); },
};
const SOURCE_LABEL = { live: "Direct", import: "Import", manual: "Saisie", simulation: "Simulation" };
const tag = (src) => `<span class="tag ${src}">${SOURCE_LABEL[src] || src}</span>`;
const balls = (nums, sm = false) => `<div class="draw-balls">${nums.map((n) => `<span class="nball ${sm ? "sm" : ""}">${n}</span>`).join("")}</div>`;
