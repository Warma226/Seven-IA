"""Connecteur MelBet (accès officiel uniquement).

À la date de rédaction, MelBet ne publie pas d'API publique de résultats pour
ses jeux TV. Ce connecteur est donc un point d'entrée prêt à recevoir un accès
officiel (API partenaire / affilié / flux de résultats autorisé). Il refuse de
démarrer sans URL et sans confirmation d'autorisation.

Ce qui est volontairement NON implémenté :
* réutilisation des cookies ou du compte personnel MelBet de l'utilisateur ;
* interception des requêtes internes du site (endpoints non documentés) ;
* contournement d'anti-bot, de CAPTCHA, de géoblocage ou de limitation.
Ces approches violent généralement les conditions d'utilisation et peuvent
entraîner la fermeture du compte ; elles cassent aussi au moindre changement du site.
"""
from __future__ import annotations

from backend.connectors.base import ConnectorNotConfigured
from backend.connectors.json_feed import JSONFeedConnector


class MelBetOfficialConnector(JSONFeedConnector):
    name = "melbet_officiel"

    def __init__(self, config: dict, session=None):
        if not config.get("url"):
            raise ConnectorNotConfigured(
                "Connecteur MelBet : aucune URL officielle fournie. MelBet ne publie pas d'API publique "
                "pour 7Bet ; demandez un accès (voir docs/DEMANDE_ACCES_TVBET_MELBET.md).")
        super().__init__(config, session=session)
