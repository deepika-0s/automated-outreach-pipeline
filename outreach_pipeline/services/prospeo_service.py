"""
Prospeo API service.
Given a list of company domains, returns C-level / VP-level decision makers
with their LinkedIn profile URLs.
Docs: https://prospeo.io/api
"""

import requests
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Optional

from config.settings import settings
from models.schemas import Company, DecisionMaker
from utils.logger import get_logger
from utils.retry import retry, RateLimitError, APIError
from utils.validators import is_valid_linkedin_url, deduplicate

logger = get_logger("prospeo")

# Titles we consider "decision makers"
DECISION_MAKER_TITLES = {
    "ceo", "cto", "coo", "cfo", "cmo", "cpo", "ciso",
    "vp", "vice president", "svp", "evp",
    "founder", "co-founder", "president",
    "director", "head of", "general manager", "managing director",
}


def _is_decision_maker(title: str) -> bool:
    t = title.lower()
    return any(kw in t for kw in DECISION_MAKER_TITLES)


class ProspeoService:
    """Wraps the Prospeo company-search API."""

    BASE_URL = settings.PROSPEO_BASE_URL

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "X-KEY": settings.PROSPEO_API_KEY,
            "Content-Type": "application/json",
        })

    @retry(exceptions=(requests.RequestException, RateLimitError, APIError))
    def _post(self, endpoint: str, payload: dict) -> dict:
        url = f"{self.BASE_URL}/{endpoint.lstrip('/')}"
        response = self.session.post(url, json=payload, timeout=30)

        if response.status_code == 429:
            raise RateLimitError(f"Prospeo rate limit hit on {endpoint}")
        if response.status_code >= 400:
            raise APIError(
                f"Prospeo {endpoint} returned {response.status_code}: {response.text}",
                status_code=response.status_code,
            )

        return response.json()

    def _find_for_company(
        self,
        company: Company,
        max_contacts: int,
    ) -> list[DecisionMaker]:
        """Fetch decision makers for a single company domain."""
        logger.debug(f"Prospeo → querying '{company.domain}'")

        try:
            # Prospeo company search endpoint
            # POST /company-search  { domain: str, limit: int }
            data = self._post("company-search", {
                "domain": company.domain,
                "limit": max_contacts * 3,  # over-fetch, then filter by title
            })
        except Exception as exc:
            logger.warning(f"Prospeo failed for '{company.domain}': {exc}")
            return []

        contacts_raw: list = data.get("response") or data.get("contacts") or []

        decision_makers: list[DecisionMaker] = []
        for contact in contacts_raw:
            title: str = contact.get("job_title") or contact.get("title") or ""
            if not _is_decision_maker(title):
                continue

            linkedin: str = (
                contact.get("linkedin_url")
                or contact.get("linkedin")
                or ""
            )
            if not is_valid_linkedin_url(linkedin):
                logger.debug(f"Skipping contact with invalid LinkedIn URL: '{linkedin}'")
                continue

            name: str = (
                contact.get("full_name")
                or f"{contact.get('first_name', '')} {contact.get('last_name', '')}".strip()
                or "Unknown"
            )

            decision_makers.append(DecisionMaker(
                name=name,
                title=title,
                linkedin_url=linkedin,
                company_domain=company.domain,
            ))

            if len(decision_makers) >= max_contacts:
                break

        logger.debug(
            f"Prospeo → {len(decision_makers)} decision makers for '{company.domain}'"
        )
        return decision_makers

    def find_decision_makers(
        self,
        companies: list[Company],
        max_per_company: Optional[int] = None,
    ) -> list[DecisionMaker]:
        """
        Find decision makers for all companies in parallel.

        Returns:
            Flat list of DecisionMaker objects, globally deduplicated by LinkedIn URL.
        """
        max_per = max_per_company or settings.MAX_DECISION_MAKERS_PER_COMPANY
        logger.info(
            f"Prospeo → searching {len(companies)} companies "
            f"(up to {max_per} contacts each, {settings.MAX_WORKERS} threads)"
        )

        all_makers: list[DecisionMaker] = []

        with ThreadPoolExecutor(max_workers=settings.MAX_WORKERS) as pool:
            futures = {
                pool.submit(self._find_for_company, company, max_per): company
                for company in companies
            }
            for future in as_completed(futures):
                company = futures[future]
                try:
                    makers = future.result()
                    all_makers.extend(makers)
                except Exception as exc:
                    logger.error(
                        f"Prospeo thread error for '{company.domain}': {exc}"
                    )

        # Global dedup by LinkedIn URL
        all_makers = deduplicate(all_makers, key=lambda m: m.linkedin_url.lower())

        logger.info(f"Prospeo → {len(all_makers)} unique decision makers found total")
        return all_makers
