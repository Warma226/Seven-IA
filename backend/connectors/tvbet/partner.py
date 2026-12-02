"""Connecteur partenaire TVBET.

TVBET distribue ses jeux (dont 7Bet) aux opérateurs via une intégration API
réservée aux partenaires. Sa documentation n'est pas publique : ce module
n'invente donc AUCUN endpoint. Il impose seulement les éléments qu'un accès
partenaire comporte normalement (URL de base fournie, identifiant partenaire,
clé secrète) puis délègue la lecture au connecteur JSON générique, dont la
correspondance des champs se remplit à partir de la documentation reçue.

Voir docs/DEMANDE_ACCES_TVBET_MELBET.md pour la liste des informations à demander.
"""
from __future__ import annotations

from backend.connectors.base import ConnectorNotConfigured
from backend.connectors.json_feed import JSONFeedConnector


class TVBETPartnerConnector(JSONFeedConnector):
    name = "tvbet_partenaire"

    def __init__(self, config: dict, session=None):
        missing = [k for k in ("url", "headers") if not config.get(k)]
        if missing:
            raise ConnectorNotConfigured(
                "Connecteur TVBET : informations partenaires manquantes "
                f"({', '.join(missing)}). Elles ne sont délivrées que par TVBET dans le cadre d'un accord "
                "d'intégration — voir docs/DEMANDE_ACCES_TVBET_MELBET.md.")
        super().__init__(config, session=session)
