# SEPT INTELLIGENCE

Plateforme web d'analyse statistique et de suivi en direct du jeu **7Bet** (TVBET, proposé sur MelBet).
Elle collecte les tirages (7 boules parmi 42), les enregistre, calcule les **probabilités théoriques exactes** et compare les **fréquences observées** et les **cotes**, dans un tableau de bord temps réel accessible sur ordinateur et smartphone.

> ⚠️ **Avertissement.** Chaque tirage est aléatoire et indépendant. Les statistiques décrivent le passé et ne prédisent pas le prochain tirage. Aucune fonction de ce logiciel ne présente un résultat futur comme probable ou certain au-delà de sa probabilité mathématique. La marge du bookmaker rend l'espérance de gain négative à long terme. Jeu d'argent : jouez de façon responsable.

## État du projet — à lire en premier

| Module | État |
|---|---|
| Moteur probabiliste exact (sommes, seuils, pair/impair, numéros, couleurs) | ✅ Terminé et testé (dénombrement exact des 26 978 328 combinaisons) |
| Analyses statistiques (fenêtres 20, 50, 100, 500, 1000 et historique complet, seuils, numéros, khi-deux) | ✅ |
| Base de données (SQLite ou PostgreSQL), dédoublonnage, historisation | ✅ |
| Collecteur (interrogation, validation, reconnexion, alertes, horodatage) | ✅ |
| Analyse des cotes (probabilité implicite, marge, espérance) | ✅ |
| Tableau de bord web temps réel (WebSocket) + Administration | ✅ |
| Import CSV, saisie manuelle, collage de résultats, export CSV, simulation | ✅ |
| Version en ligne sans serveur (GitHub Pages) | ✅ |
| **Connexion en direct aux données 7Bet** | ⏳ **Bloquée par l'accès** : aucune API publique n'existe. Le connecteur est prêt et se configure sans code dès réception d'un accès officiel. Voir [docs/AUDIT_CONNECTEUR.md](docs/AUDIT_CONNECTEUR.md) |
| Répartition des couleurs | ✅ Configurée : bleu = pairs, noir = impairs (sources publiques, vérifiée par les probabilités publiées). À confirmer sur la page Règles du bookmaker (`colors_verified`) |

Aucune URL MelBet ou TVBET n'a été inventée. Le logiciel ne contourne aucune protection et n'utilise ni compte ni cookie MelBet.

## Mode simple : un bouton « Calculer et tirer »

C'est l'écran d'accueil. Un clic donne trois choses :

- **la somme attendue** et ses fourchettes exactes (50 %, 80 % et 95 % de chances), calculées sur les 26 978 328 combinaisons ;
- **le test, sur vos tirages précédents, de toutes les méthodes « à partir de l'historique »** (dernière somme, moyennes glissantes, tendance, rebond…), avec leur erreur réelle ;
- **un tirage de 7 numéros au hasard.**

Les tirages étant indépendants, aucune méthode ne prédit la somme exacte. Le tableau de test le montre sur vos propres données.

## Version en ligne (GitHub Pages)

**https://warma226.github.io/Seven-IA/**

Cette version tourne entièrement dans le navigateur, sans serveur. Elle fait les mêmes calculs et affiche les mêmes pages, mais :

- les données sont enregistrées **dans votre navigateur** (exportez une sauvegarde depuis Administration) ;
- **pas de collecte automatique** : un site GitHub ne peut pas interroger MelBet en continu. Ajoutez les résultats par import CSV, saisie manuelle ou **« Coller des résultats »** (copiez le tableau de la page Résultats de MelBet et collez-le : les tirages sont détectés automatiquement).

### Capture MelBet en 1 clic (favori « Capture SEPT »)

Dans **Administration**, faites glisser **Capture SEPT** et **Suivi SEPT** dans la barre de favoris. Ensuite :

1. ouvrez MelBet → *Résultats* → TV-Games → 7Bet ;
2. cliquez sur **Capture SEPT** : SEPT s'ouvre avec les tirages détectés, il reste à cliquer sur « Importer » ;
3. ou cliquez sur **Suivi SEPT** et cochez « Importer automatiquement » : la page MelBet est relue toutes les 60 s tant que l'onglet reste ouvert, et seuls les nouveaux tirages sont ajoutés.

Le favori lit uniquement le texte déjà affiché dans votre onglet. Il n'envoie aucune requête supplémentaire à MelBet, ne lit pas vos cookies et ne contourne aucune protection. Il fonctionne avec la version en ligne comme avec la version serveur.

La version serveur (ci-dessous) ajoute la collecte automatique, PostgreSQL, les alertes temps réel et l'accès depuis plusieurs appareils. Elle se met à jour à chaque `git push` sur `main` (workflow `.github/workflows/pages.yml`, qui lance aussi les tests).

## Installation sous Windows

1. Installez **Python 3.11 ou plus récent** depuis python.org, en cochant *Add python.exe to PATH*.
2. Téléchargez le dépôt (bouton *Code → Download ZIP*) et décompressez-le.
3. Double-cliquez sur **`install_windows.bat`**. Le script crée l'environnement, installe les dépendances, génère `.env` avec un jeton administrateur et lance les tests.
4. Double-cliquez sur **`start_windows.bat`**. Le navigateur s'ouvre sur http://127.0.0.1:8000.
5. Allez dans **Administration**, puis saisissez le jeton (`ADMIN_TOKEN` dans le fichier `.env`). Ensuite :
   - cliquez sur « Activer la simulation » pour voir le tableau de bord se remplir ;
   - ou importez un CSV d'historique, ou saisissez des tirages ;
   - puis configurez le connecteur dès que vous avez un accès officiel.

## Installation manuelle (Windows, Linux, macOS)

```bash
python -m venv .venv
# Windows : .venv\Scripts\activate    Linux/macOS : source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # puis choisir ADMIN_TOKEN
cp config/connector.example.json config/connector.json
python -m pytest -q             # vérifie les calculs
uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

La documentation interactive de l'API est disponible sur http://127.0.0.1:8000/docs.

## Déploiement sur un VPS Linux (Docker + HTTPS + PostgreSQL)

```bash
git clone https://github.com/Warma226/Seven-IA.git && cd Seven-IA
cp .env.example .env
# Dans .env : ADMIN_TOKEN, POSTGRES_PASSWORD, DOMAIN=mon-domaine.fr
cp config/connector.example.json config/connector.json
docker compose up -d --build
```

- **Caddy** obtient et renouvelle automatiquement le certificat HTTPS pour `DOMAIN` (le DNS doit pointer vers le VPS, ports 80 et 443 ouverts).
- **PostgreSQL** est sauvegardé chaque jour dans `data/backups/` (conservation 14 jours).
- Journaux : `docker compose logs -f app`. Les journaux applicatifs sont aussi consultables dans Administration.

## Architecture

```
backend/
  main.py                 API REST + WebSocket /ws + service du tableau de bord
  config.py               lecture de .env
  game/rules.py           règles du jeu (42 boules, 7 tirées, couleurs, seuils)
  probability/exact.py    distributions exactes (programmation dynamique, entiers exacts)
  analytics/stats.py      fréquences observées, fenêtres, z-scores, khi-deux
  odds/analysis.py        probabilité implicite, marge, espérance
  database/db.py          SQLite / PostgreSQL, dédoublonnage, alertes, journaux, sauvegarde
  connectors/             base, flux JSON autorisé, TVBET partenaire, MelBet officiel, simulation
  collectors/collector.py boucle de collecte, reconnexion, alertes
  services/               validation, ingestion (CSV/manuel), alertes, diffusion WebSocket
frontend/public/          tableau de bord (HTML/CSS/JS sans dépendance, graphiques canvas)
tests/                    47 tests : mathématiques, base, connecteurs, collecteur, API
docs/                     audit du connecteur, demande d'accès, configuration
```

**Pourquoi un frontend sans React ni Next.js ?** Le cahier des charges propose React ou Next.js. Un tableau de bord en HTML/JS natif, servi directement par le backend, n'a besoin ni de Node.js ni d'étape de compilation : l'installation Windows se résume à deux clics, et le tout fonctionne hors ligne. L'API est indépendante de l'interface : un frontend Next.js pourra la consommer plus tard sans changer le backend.

**FastAPI.** L'application utilise FastAPI quand il est installé (c'est le cas avec `requirements.txt`). Les mêmes routes fonctionnent aussi avec Starlette seul, ce qui permet de lancer les tests sans serveur.

## Principaux points d'API

| Méthode | Route | Description |
|---|---|---|
| GET | `/api/status` | État de la connexion, dernier tirage, compteurs |
| GET | `/api/draws?limit&offset&source&min_sum&max_sum&number&date_from&date_to` | Historique filtré |
| GET | `/api/draws/export.csv` | Export CSV |
| GET | `/api/analysis/{sums,thresholds,numbers,parity,colors}?window=100&scope=reel` | Analyses (`scope` = auto, reel, simulation ou tout) |
| GET | `/api/probability/summary`, `/sum-distribution`, `/custom?threshold=150.5` | Probabilités exactes |
| GET | `/api/odds/compare` | Cotes comparées à la théorie |
| GET | `/api/alerts` | Alertes |
| WS | `/ws` | Événements temps réel : `draw`, `status`, `alert` |
| POST | `/api/draws`, `/api/import/csv`, `/api/import/paste`, `/api/odds` | Saisie, import CSV, collage de résultats, cotes (admin) |
| GET/PUT/POST | `/api/admin/...` | Connecteur, règles, journaux, base, sauvegarde (admin) |

Les routes d'administration exigent l'en-tête `X-Admin-Token`.

## Quelques valeurs de référence (calcul exact)

| Événement | Probabilité |
|---|---|
| Somme > 150,5 ou < 150,5 | 50,00 % chacune |
| Somme < 125,5 (ou > 175,5) | 20,35 % |
| Somme < 100,5 (ou > 200,5) | 4,60 % |
| Somme < 75,5 (ou > 225,5) | 0,45 % |
| Somme < 50,5 (ou > 250,5) | 0,01 % |
| Un numéro donné sort | 16,67 % (7/42) |
| Plus de pairs que d'impairs | 50,00 % |

Somme : minimum 28, maximum 273, moyenne 150,5, écart-type 29,63.

## Tests

```bash
python -m pytest -q
```

Les tests vérifient notamment :

- le programme dynamique, comparé à une énumération exhaustive ;
- la symétrie de la distribution et la variance exacte `k(N−k)(N+1)/12` ;
- un contrôle Monte-Carlo ;
- le khi-deux corrigé pour un tirage sans remise, qui doit détecter des données biaisées ;
- le dédoublonnage, la reconnexion après panne et le refus des connecteurs sans autorisation ;
- le scénario complet de l'API.
