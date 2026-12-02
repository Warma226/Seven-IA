/* Capture depuis la page de résultats MelBet ouverte par l'utilisateur (favori « Capture SEPT »).
 *
 * Fonctionnement : le favori lit le texte DÉJÀ AFFICHÉ dans l'onglet MelBet (aucune requête
 * supplémentaire vers MelBet, aucun cookie lu ou stocké, aucune protection contournée) et
 * l'envoie à SEPT par window.postMessage. SEPT détecte les tirages et les importe.
 * Mode « suivi » : relit la page toutes les 60 s tant que l'onglet reste ouvert et n'envoie
 * que si le contenu a changé (utile si la page se met à jour d'elle-même). */
const Capture = {
  target() { return location.origin + location.pathname + "#/capture"; },

  bookmarklet(follow) {
    const T = JSON.stringify(this.target());
    const src = `(function(){var T=${T},O=new URL(T).origin,F=${follow ? 1 : 0};
function g(){var t=document.body?document.body.innerText:"";document.querySelectorAll("iframe").forEach(function(f){try{t+="\\n"+f.contentDocument.body.innerText}catch(e){}});return t}
var w=window.__septW||null,l="";
function s(){var t=g();if(F&&t===window.__septL)return;window.__septL=t;if(!w||w.closed){w=window.__septW=window.open(T,"sept-capture")}
var m={type:"sept-capture",text:t,source_url:location.href,at:Date.now()},n=0;clearInterval(window.__septI);
window.__septI=setInterval(function(){try{w.postMessage(m,O)}catch(e){}if(++n>25)clearInterval(window.__septI)},400)}
if(!window.__septA){window.__septA=1;window.addEventListener("message",function(e){if(e.origin===O&&e.data&&e.data.type==="sept-ack")clearInterval(window.__septI)})}
s();if(F){clearInterval(window.__septF);window.__septF=setInterval(s,60000);var b=document.getElementById("sept-badge")||document.body.appendChild(document.createElement("div"));
b.id="sept-badge";b.textContent="SEPT : suivi actif (relecture toutes les 60 s)";b.style.cssText="position:fixed;z-index:2147483647;bottom:12px;left:12px;background:#ee7a43;color:#fff;padding:8px 12px;border-radius:999px;font:600 13px Arial;box-shadow:0 6px 16px rgba(0,0,0,.25);cursor:pointer";
b.title="Cliquer pour arrêter le suivi";b.onclick=function(){clearInterval(window.__septF);b.remove()}}})();`;
    return "javascript:" + encodeURIComponent(src.replace(/\n/g, ""));
  },

  autoEnabled() { try { return localStorage.getItem("sept_auto_capture") === "1"; } catch (e) { return false; } },
  setAuto(v) { try { localStorage.setItem("sept_auto_capture", v ? "1" : "0"); } catch (e) {} },
  /* Domaines d'opérateurs connus qui diffusent les jeux TVBET (mêmes tirages partout). */
  OPERATORS: /(melbet|1xbet|1x-bet|22bet|betwinner|paripesa|megapari|linebet|betandyou|888starz|parimatch|pin-?up|helabet|tvbet)/i,
  isMelbet(origin) { try { return Capture.OPERATORS.test(new URL(origin).hostname); } catch (e) { return false; } },

  pending: null,
  _seen: new Set(),

  async importText(text) {
    const r = await API.send("POST", "/api/import/paste", text, "text/plain");
    return r.data;
  },

  init() {
    window.addEventListener("message", async (e) => {
      const d = e.data;
      if (!d || d.type !== "sept-capture" || typeof d.text !== "string") return;
      try { e.source && e.source.postMessage({ type: "sept-ack" }, e.origin); } catch (err) {}
      if (Capture._seen.has(d.at)) return;
      Capture._seen.add(d.at);
      Capture.pending = { text: d.text.slice(0, 2_000_000), source_url: String(d.source_url || ""), origin: e.origin, at: d.at };
      if (Capture.autoEnabled() && Capture.isMelbet(e.origin)) {
        try {
          const rep = await Capture.importText(Capture.pending.text);
          App.toast(`Capture MelBet : ${rep.inserted} nouveau(x) tirage(s), ${rep.duplicates} déjà connu(s)`);
          Capture.pending.result = rep;
          if (App.current === "capture" || rep.inserted) App.route();
        } catch (err) { App.toast("Capture : " + err.message); location.hash = "#/capture"; }
      } else {
        if (location.hash === "#/capture") App.route(); else location.hash = "#/capture";
      }
    });
  },
};

Pages.capture = {
  toolbar: false,
  async render(view) {
    const p = Capture.pending;
    const rows = p ? LocalEngine.parsePasted(p.text) : [];
    const needToken = !window.SEPT_STATIC && !API.token();
    view.innerHTML = `<h1>Capture MelBet</h1>
      <p class="subtitle">Résultats reçus depuis l'onglet MelBet ouvert dans votre navigateur (favori « Capture SEPT »).</p>
      ${!p ? `<div class="card"><p>Aucune capture reçue pour l'instant.</p><p class="muted">Installez le favori depuis <a href="#/admin">Administration</a>, ouvrez la page Résultats de MelBet (TV-Games → 7Bet), puis cliquez sur le favori.</p></div>` : `
      <div class="card">
        <p>Source : <b>${fmt.esc(p.source_url || p.origin)}</b> ${Capture.isMelbet(p.origin) ? tag("live").replace("Direct", "Bookmaker TVBET") : `<span class="tag">autre site</span>`}</p>
        <p><b>${rows.length} tirage(s) détecté(s)</b>${p.result ? ` — déjà importé : ${p.result.inserted} ajouté(s), ${p.result.duplicates} doublon(s)` : ""}</p>
        <div class="table-wrap"><table><thead><tr><th>Partie</th><th>Date</th><th>Numéros</th><th class="num">Somme</th></tr></thead><tbody>
          ${rows.slice(0, 200).map((r) => `<tr><td>${fmt.esc(r.game_id || "—")}</td><td>${fmt.esc(r.drawn_at || "—")}</td><td>${r.numbers.join(" · ")}</td><td class="num">${r.numbers.reduce((a, b) => a + b, 0)}</td></tr>`).join("") || `<tr><td colspan="4" class="muted">Aucune suite de 7 numéros (1 à 42) trouvée dans la page. Ouvrez bien la page Résultats de 7Bet avant de cliquer sur le favori.</td></tr>`}
        </tbody></table></div>
        ${needToken ? `<div class="form-row" style="margin-top:12px"><label>Jeton administrateur</label><input type="password" id="c-tok" size="30"></div>` : ""}
        <div class="form-row" style="margin-top:12px">
          <button class="primary" id="c-import" ${rows.length ? "" : "disabled"}>Importer ${rows.length} tirage(s)</button>
          <label><input type="checkbox" id="c-auto" ${Capture.autoEnabled() ? "checked" : ""}> Importer automatiquement les prochaines captures venant d'un bookmaker diffusant TVBET (MelBet, 1xBet, 22Bet…)</label>
        </div>
        <p id="c-res" class="muted"></p></div>`}
      <div class="card"><h2>Comment ça marche</h2>
        <p class="muted" style="white-space:normal">Le favori lit uniquement le texte déjà affiché dans votre onglet MelBet et le transmet à cette page. Il n'envoie aucune requête supplémentaire à MelBet, ne lit ni ne stocke vos cookies et ne contourne aucune protection. Le contenu des fenêtres vidéo/jeu fournies par un autre domaine (cadre TVBET) n'est pas lisible : utilisez la page Résultats. Vérifiez que les conditions d'utilisation de MelBet vous conviennent avant d'activer le suivi.</p></div>`;
    const imp = document.getElementById("c-import");
    if (imp) imp.onclick = async () => {
      try {
        const t = document.getElementById("c-tok"); if (t && t.value) API.setToken(t.value.trim());
        const rep = await Capture.importText(p.text); p.result = rep;
        document.getElementById("c-res").textContent = `${rep.inserted} ajouté(s), ${rep.duplicates} doublon(s), ${rep.invalid} rejeté(s)`;
        App.refreshBadge();
      } catch (e) { document.getElementById("c-res").textContent = e.message; }
    };
    const auto = document.getElementById("c-auto");
    if (auto) auto.onchange = () => Capture.setAuto(auto.checked);
  },
};

Pages._captureCard = () => `
  <div class="card"><h2>Capture MelBet en 1 clic</h2>
    <p style="white-space:normal">Faites glisser ces boutons dans votre <b>barre de favoris</b> (Ctrl+Maj+B pour l'afficher) :</p>
    <div class="form-row">
      <a class="pill" style="margin:0" href="${Capture.bookmarklet(false)}" onclick="event.preventDefault();App.toast('Faites glisser ce bouton dans la barre de favoris')"><span class="spark">✦</span>Capture SEPT</a>
      <a class="pill" style="margin:0" href="${Capture.bookmarklet(true)}" onclick="event.preventDefault();App.toast('Faites glisser ce bouton dans la barre de favoris')"><span class="spark">✦</span>Suivi SEPT</a>
    </div>
    <ol class="muted" style="white-space:normal;line-height:1.6">
      <li>Ouvrez la page <b>Résultats</b> → TV-Games → <b>7Bet</b> de MelBet <i>ou de tout autre bookmaker qui diffuse TVBET</i> (1xBet, 22Bet, Betwinner…) : ce sont les mêmes tirages partout.</li>
      <li>Cliquez sur <b>Capture SEPT</b> : SEPT s'ouvre avec les tirages détectés, il reste à cliquer sur « Importer ».</li>
      <li><b>Suivi SEPT</b> relit la page toutes les 60 s tant que l'onglet reste ouvert (sans la recharger) et cochez « Importer automatiquement » dans SEPT.</li>
    </ol></div>`;
