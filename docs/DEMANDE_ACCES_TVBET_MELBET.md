# Informations à demander à TVBET et à MelBet

## À qui s'adresser

- **TVBET** : par le formulaire de contact ou le service commercial de son site officiel (rubrique Partners / Contact). C'est la source primaire des résultats de 7Bet.
- **MelBet** : par le support ou le programme partenaires / affiliés. Il faut demander s'il existe un flux de résultats des jeux TV accessible aux partenaires.
- **Alternative** : un agrégateur de contenu de casino qui distribue déjà TVBET (plusieurs annoncent publiquement une intégration TVBET). Pertinent si vous exploitez vous-même une plateforme.

## Liste de questions (à copier dans la demande)

1. Existe-t-il une API ou un flux de **résultats** du jeu 7Bet accessible à un tiers (lecture seule, sans prise de paris) ? Si oui, à quelles conditions (contrat, tarif, statut requis) ?
2. **Protocole** : REST interrogé périodiquement, WebSocket, webhooks, fichier d'export ?
3. **URL de base** et **environnement de test** (sandbox).
4. **Authentification** : clé API, OAuth, liste blanche d'IP (indiquer l'IP du VPS), signature des requêtes ?
5. **Format d'une partie** : exemple JSON réel avec identifiant de partie, horodatage (et fuseau), les 7 numéros **dans l'ordre de sortie**, statut (en cours, terminée, annulée), somme.
6. **Couleurs** : répartition officielle des 42 boules par couleur.
7. **Cotes** : sont-elles disponibles dans le flux ? Avec quels identifiants de marché et de sélection ? Varient-elles d'une partie à l'autre ?
8. **Historique** : peut-on récupérer les parties passées (pagination, profondeur) pour initialiser la base ?
9. **Limites** : nombre de requêtes autorisé par minute, fréquence recommandée.
10. **Fréquence des parties** et horaires (fonctionnement 24 h/24 ?).
11. **Restrictions géographiques** applicables à l'accès au flux.
12. **Conditions d'utilisation** : un usage d'analyse statistique personnelle ou interne est-il autorisé ? Une rediffusion publique l'est-elle ?

## Une fois la réponse reçue

1. Mettre les secrets dans `.env` (par exemple `TVBET_API_KEY=...`), jamais dans le dépôt Git.
2. Dans `config/connector.json`, choisir le type `tvbet_partner` (ou `melbet_official`), renseigner `items_path` et `fields` à partir de l'exemple JSON fourni, puis passer `authorization_confirmed` à `true`.
3. Dans Administration, cliquer sur « Interroger maintenant » pour tester, puis vérifier les journaux.

---

## Messages prêts à envoyer

### 1. À TVBET (en anglais — source primaire des résultats 7Bet)

> **Objet :** Read-only results feed request – 7Bet (7/42)
>
> Hello,
>
> I am developing SEPT INTELLIGENCE, a statistics dashboard for the 7Bet game (7 balls out of 42) as offered on MelBet. The tool only reads results: it does not accept bets and does not redistribute your video stream.
>
> I would like to know whether TVBET offers a read-only results feed for 7Bet, and under which conditions. Specifically:
> 1. protocol (REST, WebSocket, webhooks), base URL and a sandbox;
> 2. authentication method (API key, IP whitelist — server IP: ____);
> 3. a sample JSON payload for a finished round (round ID, timestamp and timezone, the 7 numbers in drawing order, status, sum);
> 4. the official ball/colour mapping and the list of markets with their settlement rules;
> 5. whether odds are included, and how markets/selections are identified;
> 6. historical results access (pagination, depth), rate limits, and draw frequency;
> 7. permitted use (internal statistical analysis) and any geographic restrictions.
>
> If such access is only available through an operator or an aggregator, could you tell me which partner to contact?
>
> Thank you,
> ______ (name, company, country, e-mail, phone)

### 2. À MelBet (support ou MelBet Partners — en anglais ou en français)

> **Objet :** Accès aux résultats des TV-Games (7Bet) – flux en lecture seule
>
> Bonjour,
>
> Je développe un outil d'analyse statistique pour le jeu 7Bet (TV-Games, 7 numéros sur 42) proposé sur MelBet. L'outil ne fait que lire les résultats : il ne prend aucun pari et ne rediffuse rien publiquement.
>
> Pourriez-vous m'indiquer :
> 1. s'il existe un flux ou une API de résultats (lecture seule) accessible aux partenaires ou affiliés, et à quelles conditions ;
> 2. si la collecte automatisée de la page Résultats publique est autorisée, et à quelle fréquence ;
> 3. la répartition officielle des couleurs des 42 boules et la liste des marchés 7Bet.
>
> Si vous préférez, je peux passer par le programme MelBet Partners.
>
> Merci d'avance,
> ______ (nom, pays, e-mail)

**Conseil :** envoyez aussi le message de MelBet par le chat du support, depuis votre compte. Une réponse écrite qui autorise la collecte de la page Résultats suffit pour activer la collecte automatique de cette page dans la version serveur. Conservez cette réponse.
