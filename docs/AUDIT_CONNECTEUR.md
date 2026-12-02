# Audit technique — accès aux données 7Bet (MelBet / TVBET)

*Phase 1 du cahier des charges. État au 2 décembre 2026.*

## 1. Ce qu'est 7Bet

- Jeu de loterie en direct produit par **TVBET**, un studio B2B qui fournit ses jeux télévisés aux bookmakers (dont MelBet) par intégration API.
- Un tirage : **7 boules parmi 42**, sans remise. Des parties sont organisées en continu (intervalle à confirmer sur l'interface ; il est réglable dans `expected_draw_interval_seconds`).
- MelBet affiche le jeu dans une fenêtre fournie par TVBET (vidéo et prise de paris). Les résultats et les cotes viennent donc de l'infrastructure de TVBET, pas de MelBet.

**Non vérifié, à confirmer sur la page « Règles » du jeu :**

- la répartition exacte des **couleurs** (nombre de couleurs, numéros associés à chacune) ;
- la liste complète des marchés et leurs règles de règlement (par exemple le traitement d'une partie annulée).

Le logiciel n'invente pas ces informations : l'analyse des couleurs reste désactivée tant que la répartition n'a pas été recopiée (voir `CONFIGURATION.md`).

## 2. Sources possibles, par ordre de préférence

| # | Source | Statut | Ce qui manque |
|---|--------|--------|---------------|
| 1 | **API partenaire TVBET** (résultats, éventuellement cotes) | Elle existe pour les opérateurs, mais sa documentation n'est pas publique | Un accord avec TVBET (ou par un agrégateur) et une clé API |
| 2 | **API / flux officiel MelBet** | Aucune API publique de résultats connue pour les jeux TV | Un accès partenaire ou affilié, à demander à MelBet |
| 3 | **Page de résultats publique** (historique publié par l'opérateur ou TVBET) | À vérifier : certains opérateurs publient l'historique des parties | L'autorisation explicite de collecte (CGU, robots.txt), sinon une autorisation écrite |
| 4 | **Reconnaissance visuelle de la vidéo** | Possible en théorie | L'autorisation d'exploiter le flux vidéo. C'est fragile (changements d'habillage, qualité) et lourd (OCR/vision en continu). Non implémentée |
| — | **Saisie manuelle / import CSV** | **Opérationnel dès maintenant** | — |

### Constats complémentaires (2 décembre 2026)

- MelBet dispose d'une rubrique **Résultats** publique sur son site, consultable sans pari. Le règlement de MelBet contient aussi une section « TV-Games ». C'est la source la plus directe, mais son exploitation automatisée n'est pas autorisée par écrit : on la consulte à la main et on colle son contenu dans l'outil (fonction « Coller des résultats »).
- Le programme **MelBet Partners** (affiliation) fournit des statistiques de trafic, pas de flux de résultats. Un comparatif d'outils d'affiliation indique d'ailleurs qu'il ne propose pas d'API de reporting.
- Il existe des « scrapers » tiers non officiels des cotes MelBet. Ils décodent le flux interne du site : nous ne les utilisons pas, pour les raisons données ci-dessous.

### Capture depuis le navigateur de l'utilisateur (favori « Capture SEPT »)

C'est la meilleure solution disponible sans accord officiel. Le favori, exécuté par l'utilisateur sur la page Résultats de MelBet qu'il consulte, lit le texte affiché et le transmet à SEPT (`window.postMessage`, vers l'origine de SEPT uniquement). SEPT détecte les tirages (`parse_pasted`), les dédoublonne et les enregistre avec la source « Import ».

- Le mode **suivi** relit l'onglet toutes les 60 s **sans le recharger** : aucune requête n'est faite vers MelBet en dehors de ce que la page fait d'elle-même.
- L'import automatique n'est accepté que si le message vient d'un domaine contenant « melbet ». Sinon, SEPT demande une confirmation.
- Limite : le cadre vidéo de TVBET (autre domaine) n'est pas lisible par le favori. Il faut utiliser la page Résultats.

### Autres plateformes qui diffusent 7Bet (2 décembre 2026)

- 7Bet est produit par TVBET et distribué à plus de 100 opérateurs, dont 1xBet, MelBet, 22Bet, Parimatch et Pin-Up. **Les tirages sont les mêmes partout** : changer de bookmaker ne donne pas de nouvelle source.
- Tous ces opérateurs intègrent le même cadre TVBET. Aucun ne publie d'API de résultats ouverte. Le favori « Capture SEPT » fonctionne sur la page Résultats de n'importe lequel d'entre eux ; l'import automatique accepte leurs domaines.
- **TVBET propose des flux (« Feeds ») pour 15 jeux, avec cotes dynamiques**, réservés aux bookmakers et casinos partenaires. C'est la seule vraie source de données sans vidéo. Contact : sales@tvbet.tv. Formats et conditions sur demande.
- TVBET a une page de démonstration publique (tvbet.tv/demo). Si les résultats précédents y apparaissent en texte, le favori « Capture SEPT » peut les lire depuis cet onglet ; s'ils sont dessinés dans la vidéo, ce n'est pas exploitable.

### Règles confirmées

- Un tirage toutes les 3 minutes, 21 boules bleues et 21 noires (tvbet.tv).
- Bleues = numéros pairs, noires = impairs (wizardofodds.com). Les probabilités publiées sur ce site (somme bleue > 73,5 = 52,9 %, etc.) sont retrouvées exactement par le moteur (test `test_official_color_markets_match_published_values`).

## 3. Obstacles identifiés

1. **Pas d'API publique.** Ni MelBet ni TVBET ne publient de documentation ouverte. Toute URL que l'on « trouverait » en inspectant le site serait un endpoint interne non documenté.
2. **Endpoints internes du site.** On peut observer, dans les outils de développement du navigateur, les requêtes que le cadre TVBET envoie. Les exploiter sans accord, c'est :
   - en général interdit par les CGU de l'opérateur (risque de fermeture du compte, de saisie des gains) ;
   - instable : les adresses, jetons et formats changent sans préavis ;
   - souvent protégé (jetons de session courts, signatures, anti-bot, géoblocage). Le cahier des charges exclut à juste titre tout contournement.
3. **Cookies et compte personnel.** Les réutiliser exposerait le compte de l'utilisateur. Le projet ne les enregistre jamais.
4. **Géoblocage.** MelBet n'est pas accessible ou pas autorisé dans tous les pays. Un VPS hébergé ailleurs peut se voir refuser l'accès : cela se vérifie au moment de l'accord.
5. **Couleurs et marchés.** Ils doivent provenir des règles officielles. Sans elles, les probabilités par couleur seraient fausses.

## 4. Ce qui est livré pour lever ces obstacles

- `backend/connectors/json_feed.py` : un connecteur HTTP générique et **configurable sans code**. Il prend l'URL, les en-têtes (secrets lus dans `.env`), le chemin vers la liste des parties et la correspondance des champs (identifiant, date, numéros, somme, statut, cotes). Dès que la documentation d'un flux autorisé est reçue, on remplit `config/connector.json` et la collecte en direct démarre, sans développement supplémentaire. Le cas le plus courant (un flux JSON interrogé périodiquement) est ainsi couvert.
- `backend/connectors/tvbet/partner.py` et `backend/connectors/melbet/official.py` : des points d'entrée qui refusent de démarrer sans accès officiel et qui expliquent pourquoi.
- Le garde-fou `authorization_confirmed` : le connecteur reste inactif tant que l'administrateur n'a pas attesté que l'accès est autorisé.
- Le collecteur gère l'interrogation périodique, la validation, le dédoublonnage, la reconnexion avec backoff exponentiel, l'alerte « flux interrompu » ou « flux muet » et l'horodatage de la dernière réception. Un code 401, 403 ou 429 est traité comme un refus : le collecteur ralentit et ne force pas.
- En attendant le direct : l'import CSV, la saisie manuelle, le **collage de résultats** (copier la page Résultats de MelBet et la coller : les tirages sont détectés automatiquement) et une **simulation** clairement étiquetée.

## 5. Si la source fournie est un WebSocket ou un push

Le connecteur JSON couvre l'interrogation périodique. Si TVBET fournit un flux WebSocket ou des webhooks, il faut ajouter une classe dérivée de `BaseConnector` (environ 80 lignes) une fois la documentation en main. Le collecteur, la base et le tableau de bord n'ont pas à changer.

## 6. Recommandation

1. Envoyer les demandes d'accès décrites dans `DEMANDE_ACCES_TVBET_MELBET.md`, en priorité à TVBET, qui est la source primaire.
2. En parallèle, alimenter l'historique par import CSV ou saisie, afin que les analyses aient des données réelles dès le départ.
3. Recopier la répartition des couleurs depuis les règles officielles.
