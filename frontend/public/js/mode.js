/* Mode de fonctionnement du tableau de bord.
 *  "server" : utilise l'API Python (installation Windows / VPS).
 *  "static" : moteur intégré au navigateur (GitHub Pages, sans serveur).
 *  "auto"   : "static" sur *.github.io ou en ouvrant le fichier localement, sinon "server". */
window.SEPT_MODE = window.SEPT_MODE || "auto";
window.SEPT_STATIC = window.SEPT_MODE === "static" ||
  (window.SEPT_MODE === "auto" && (location.hostname.endsWith("github.io") || location.protocol === "file:"));
