"""Minimal client for the Semantic Scholar API (Academic Graph).

Three calls only: bulk keyword search and, for a "seed" paper, the list of
papers that cite it and the list of papers it cites.
"""

from __future__ import annotations

import time

import requests

BASE = "https://api.semanticscholar.org/graph/v1"
FIELDS = (
    "title,abstract,authors,year,venue,externalIds,"
    "publicationTypes,publicationDate,url,citationCount"
)
RETRY = {429, 500, 502, 503, 504}


class S2Error(RuntimeError):
    """Error returned by the API, with a readable message."""


class S2Client:
    def __init__(self, api_key: str | None = None, session=None, pause: float = 1.1,
                 attempts: int = 6, sleep=time.sleep):
        self.api_key = api_key
        self.session = session or requests.Session()
        self.pause = pause  # 1 request per second with a personal key
        self.attempts = attempts
        self._sleep = sleep
        self._last = 0.0

    def _get(self, path: str, params: dict) -> dict:
        headers = {"x-api-key": self.api_key} if self.api_key else {}
        for attempt in range(self.attempts):
            wait = self.pause - (time.monotonic() - self._last)
            if wait > 0:
                self._sleep(wait)
            try:
                resp = self.session.get(BASE + path, params=params, headers=headers, timeout=60)
            except requests.RequestException as error:
                raise S2Error(f"could not connect to Semantic Scholar ({type(error).__name__})") from error
            self._last = time.monotonic()
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code in RETRY:
                self._sleep(min(60, self.pause * 2 ** (attempt + 1)))
                continue
            raise S2Error(f"Semantic Scholar answered {resp.status_code}: {resp.text[:200]}")
        raise S2Error(
            "Rate limit reached after several attempts. Without an API key the quota is "
            "shared between all users: request a free key and put it in the .env file "
            "(S2_API_KEY=...)."
        )

    def search(self, query: str, years: str | None = None, limit: int = 500) -> list[dict]:
        """Bulk search: keywords matched against the title and the abstract."""
        params = {"query": query, "fields": FIELDS}
        if years:
            params["year"] = years
        papers: list[dict] = []
        while len(papers) < limit:
            page = self._get("/paper/search/bulk", params)
            papers.extend(page.get("data") or [])
            token = page.get("token")
            if not token:
                break
            params["token"] = token
        return papers[:limit]

    def linked(self, paper_id: str, direction: str, limit: int = 500) -> list[dict]:
        """Papers linked to a seed. direction = 'citations' (papers citing it) or 'references'."""
        if direction not in ("citations", "references"):
            raise ValueError("direction must be 'citations' or 'references'")
        key = "citingPaper" if direction == "citations" else "citedPaper"
        papers: list[dict] = []
        offset = 0
        while len(papers) < limit:
            page = self._get(
                f"/paper/{paper_id}/{direction}",
                {"fields": FIELDS, "limit": min(1000, limit - len(papers)), "offset": offset},
            )
            batch = [row.get(key) for row in page.get("data") or []]
            papers.extend(p for p in batch if p and p.get("paperId"))
            if page.get("next") is None or not batch:
                break
            offset = page["next"]
        return papers[:limit]
