"""Client minimal pour l'API Semantic Scholar (Academic Graph).

Trois appels seulement : la recherche en masse par mots-clés, et, pour un
article « graine », la liste de ce qui le cite et de ce qu'il cite.
"""

from __future__ import annotations

import time

import requests

BASE = "https://api.semanticscholar.org/graph/v1"
CHAMPS = (
    "title,abstract,authors,year,venue,externalIds,"
    "publicationTypes,publicationDate,url,citationCount"
)
REESSAYER = {429, 500, 502, 503, 504}


class S2Error(RuntimeError):
    """Erreur renvoyée par l'API, avec un message lisible."""


class S2Client:
    def __init__(self, cle_api: str | None = None, session=None, pause: float = 1.1,
                 essais: int = 6, dormir=time.sleep):
        self.cle_api = cle_api
        self.session = session or requests.Session()
        self.pause = pause  # 1 requête par seconde avec une clé individuelle
        self.essais = essais
        self._dormir = dormir
        self._dernier = 0.0

    def _get(self, chemin: str, params: dict) -> dict:
        entetes = {"x-api-key": self.cle_api} if self.cle_api else {}
        for essai in range(self.essais):
            attente = self.pause - (time.monotonic() - self._dernier)
            if attente > 0:
                self._dormir(attente)
            try:
                rep = self.session.get(BASE + chemin, params=params, headers=entetes, timeout=60)
            except requests.RequestException as erreur:
                raise S2Error(f"connexion à Semantic Scholar impossible ({type(erreur).__name__})") from erreur
            self._dernier = time.monotonic()
            if rep.status_code == 200:
                return rep.json()
            if rep.status_code in REESSAYER:
                self._dormir(min(60, self.pause * 2 ** (essai + 1)))
                continue
            raise S2Error(f"Semantic Scholar a répondu {rep.status_code} : {rep.text[:200]}")
        raise S2Error(
            "Limite de débit atteinte après plusieurs essais. Sans clé d'API, le quota est "
            "partagé entre tous les utilisateurs : demander une clé gratuite et la placer "
            "dans le fichier .env (S2_API_KEY=...)."
        )

    def chercher(self, requete: str, annees: str | None = None, maximum: int = 500) -> list[dict]:
        """Recherche en masse : mots-clés cherchés dans le titre et le résumé."""
        params = {"query": requete, "fields": CHAMPS}
        if annees:
            params["year"] = annees
        articles: list[dict] = []
        while len(articles) < maximum:
            page = self._get("/paper/search/bulk", params)
            articles.extend(page.get("data") or [])
            jeton = page.get("token")
            if not jeton:
                break
            params["token"] = jeton
        return articles[:maximum]

    def lies(self, id_article: str, sens: str, maximum: int = 500) -> list[dict]:
        """Articles liés à une graine. sens = 'citations' (qui la cite) ou 'references'."""
        if sens not in ("citations", "references"):
            raise ValueError("sens doit valoir 'citations' ou 'references'")
        cle = "citingPaper" if sens == "citations" else "citedPaper"
        articles: list[dict] = []
        decalage = 0
        while len(articles) < maximum:
            page = self._get(
                f"/paper/{id_article}/{sens}",
                {"fields": CHAMPS, "limit": min(1000, maximum - len(articles)), "offset": decalage},
            )
            lot = [ligne.get(cle) for ligne in page.get("data") or []]
            articles.extend(a for a in lot if a and a.get("paperId"))
            if page.get("next") is None or not lot:
                break
            decalage = page["next"]
        return articles[:maximum]
