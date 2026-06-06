"""
Ocean.io API service.
Given a seed domain, returns a list of similar company domains.
Docs: https://docs.ocean.io
"""

import requests
from typing import Optional

from config.settings import settings
from models.schemas import Company
from utils.logger import get_logger
from utils.retry import retry, RateLimitError, APIError
from utils.validators import normalize_domain, is_valid_domain, deduplicate

logger = get_logger("ocean")


class OceanService:
    """Wraps the Ocean.io lookalike companies API."""

    BASE_URL = settings.OCEAN_BASE_URL

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {settings.OCEAN_API_KEY}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        })

    @retry(exceptions=(requests.RequestException, RateLimitError, APIError))
    def _post(self, endpoint: str, payload: dict) -> dict:
        url = f"{self.BASE_URL}/{endpoint.lstrip('/')}"
        response = self.session.post(url, json=payload, timeout=30)

        if response.status_code == 429:
            raise RateLimitError(f"Ocean.io rate limit hit on {endpoint}")
        if response.status_code >= 400:
            raise APIError(
                f"Ocean.io {endpoint} returned {response.status_code}: {response.text}",
                status_code=response.status_code,
            )

        return response.json()

    def find_similar_companies(
        self,
        seed_domain: str,
        limit: Optional[int] = None,
    ) -> list[Company]:
        """
        Call Ocean.io to retrieve companies similar to `seed_domain`.

        Returns:
            List of Company objects (excluding the seed itself).
        """
        limit = limit or settings.MAX_SIMILAR_COMPANIES
        seed = normalize_domain(seed_domain)

        logger.info(f"Ocean.io → finding companies similar to '{seed}' (limit={limit})")

        try:
            # Ocean.io lookalike endpoint
            # POST /companies/lookalikes  { domain: str, limit: int }
            data = self._post("companies/lookalikes", {
                "domain": seed,
                "limit": limit,
            })
        except Exception as exc:
            logger.error(f"Ocean.io failed for '{seed}': {exc}")
            return []

        raw_companies: list = data.get("companies") or data.get("results") or []

        companies: list[Company] = []
        for item in raw_companies:
            # Ocean.io returns objects like { domain: "...", name: "..." }
            domain = item.get("domain") or item.get("website") or ""
            domain = normalize_domain(domain)

            if not domain or domain == seed:
                continue
            if not is_valid_domain(domain):
                logger.debug(f"Skipping invalid domain: '{domain}'")
                continue

            companies.append(Company(
                domain=domain,
                name=item.get("name") or item.get("company_name"),
            ))

        companies = deduplicate(companies, key=lambda c: c.domain)

        logger.info(f"Ocean.io → {len(companies)} similar companies found")
        return companies[:limit]
