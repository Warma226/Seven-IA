# Configuration

Toute la configuration tient dans trois fichiers : `.env`, `config/game_rules.json` et `config/connector.json`. Les deux derniers sont aussi modifiables depuis la page **Administration**.

## 1. `.env` — paramètres du serveur et secrets

| Variable | Rôle | Défaut |
|---|---|---|
| `DATABASE_URL` | `sqlite:///data/sept.db` ou `postgresql://user:mdp@hote:5432/base` | SQLite |
| `ADMIN_TOKEN` | Jeton exigé par la page Administration et les routes `/api/admin/*`, ainsi que pour l'import, la saisie et les cotes. Vide = administration désactivée | — |
| `HOST`, `PORT` | Adresse d'écoute (`start_windows.bat` utilise 127.0.0.1:8000) | 127.0.0.1 / 8000 |
| `RATE_LIMIT_PER_MINUTE` | Requêtes `/api` autorisées par IP et par minute | 240 |
| `AUTOSTART_COLLECTOR` | `0` pour ne pas lancer la collecte au démarrage | 1 |
| `CORS_ORIGINS` | Origines autorisées si le tableau de bord est servi ailleurs | — |
| `POSTGRES_PASSWORD`, `DOMAIN` | Utilisés par `docker-compose.yml` | — |
| Secrets du connecteur | Par exemple `TVBET_API_KEY`, référencés par `"env:TVBET_API_KEY"` | — |

Ne mettez **jamais** d'identifiant de compte MelBet ni de cookie dans ce fichier.

## 2. `config/game_rules.json` — règles du jeu et paramètres d'analyse

- `total_balls` / `drawn_balls` : 42 et 7.
- `colors` : `{ "nom_couleur": [numéros...] }`. Les couleurs doivent couvrir les 42 numéros, sans doublon : sinon l'enregistrement est refusé. **À recopier depuis les règles officielles.** Le format est illustré par `config/game_rules.colors.EXEMPLE.json`, qui est fictif.
- `colors_verified` : passez à `true` après vérification. Tant que la valeur est `false`, un bandeau d'avertissement s'affiche.
- `sum_thresholds.under` / `.over` : seuils « Moins de » et « Plus de » analysés (configurables).
- `color_sum_thresholds` : seuils pour la somme des numéros d'une couleur.
- `sum_histogram_bin_width` : largeur des intervalles de l'histogramme des sommes.
- `expected_draw_interval_seconds` : intervalle normal entre deux parties. Une alerte « flux muet » se déclenche après trois fois cet intervalle sans nouveau tirage.

## 3. `config/connector.json` — source des données

Créé à partir de `config/connector.example.json`. La clé `type` choisit la source :

| type | Usage |
|---|---|
| `none` | Aucune collecte automatique (import CSV et saisie seulement) |
| `simulation` | Tirages aléatoires étiquetés « simulation », pour les tests |
| `tvbet_partner` | Accès partenaire TVBET (documentation fournie par TVBET) |
| `melbet_official` | Accès officiel MelBet |
| `json_feed` | Tout autre flux JSON dont l'usage est autorisé |

Paramètres d'un flux (`tvbet_partner`, `melbet_official`, `json_feed`) :

```json
{
  "authorization_confirmed": true,
  "url": "env:TVBET_RESULTS_URL",
  "method": "GET",
  "headers": { "Authorization": "env:TVBET_API_KEY" },
  "params": {},
  "poll_interval_seconds": 10,
  "timeout_seconds": 10,
  "items_path": "data.games",
  "fields": {
    "game_id": "id",
    "drawn_at": "finished_at",
    "numbers": "result.balls",
    "total": "result.sum",
    "status": "state",
    "status_finished_values": ["finished"]
  },
  "odds": { "items_path": "data.odds", "market": "market", "selection": "name", "odd": "value", "game_id": "game" }
}
```

- Les chemins utilisent la notation pointée (`a.b.0.c`).
- `numbers` accepte une liste ou un texte (`"3-12-18-25-30-33-41"`).
- `drawn_at` accepte l'ISO 8601, un timestamp Unix (en secondes ou en millisecondes) ou le format `jj/mm/aaaa hh:mm`.
- Si `total` est fourni, la somme est contrôlée. Une incohérence déclenche une alerte « anomalie » et le tirage est rejeté.
- Les cotes sont facultatives. Les marchés reconnus pour le calcul théorique sont `total` (« Plus de X » / « Moins de X »), `pair_impair` et `numero`.

## 4. Import CSV

L'en-tête est obligatoire. Le séparateur `;` ou `,` est détecté automatiquement.

```
game_id;drawn_at;n1;n2;n3;n4;n5;n6;n7;total
123456;02/12/2026 13:05;3;12;18;25;30;33;41;162
```

ou

```
game_id;drawn_at;numbers
123456;2026-12-02T13:05:00Z;3-12-18-25-30-33-41
```

Les doublons (même `game_id`) sont ignorés, et les lignes invalides sont signalées avec leur numéro.

## 5. Sources des tirages

Chaque tirage garde son origine (`live`, `import`, `manual` ou `simulation`), affichée partout. Les analyses portent par défaut sur les données **réelles** (direct, import et saisie). La simulation n'est utilisée que s'il n'y a encore aucune donnée réelle, et un bandeau le signale alors.
