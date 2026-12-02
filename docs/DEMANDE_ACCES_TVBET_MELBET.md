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
