"""
Eazyreach API service.
Given a list of LinkedIn profile URLs, returns verified work email addresses.
Docs: https://eazyreach.io/api
"""

import requests
from concurrent.futures import ThreadPoolExecutor, as_completed

from config.settings import settings
from models.schemas import DecisionMaker
from utils.logger import get_logger
from utils.retry import retry, RateLimitError, APIError
from utils.validators import is_valid_email

logger = get_logger("eazyreach")


class EazyreachService:
    """Wraps the Eazyreach LinkedIn-to-email lookup API."""

    BASE_URL = settings.EAZYREACH_BASE_URL

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {settings.EAZYREACH_API_KEY}",
            "Content-Type": "application/json",
        })

    @retry(exceptions=(requests.RequestException, RateLimitError, APIError))
    def _post(self, endpoint: str, payload: dict) -> dict:
        url = f"{self.BASE_URL}/{endpoint.lstrip('/')}"
        response = self.session.post(url, json=payload, timeout=30)

        if response.status_code == 429:
            raise RateLimitError(f"Eazyreach rate limit hit on {endpoint}")
        if response.status_code >= 400:
            raise APIError(
                f"Eazyreach {endpoint} returned {response.status_code}: {response.text}",
                status_code=response.status_code,
            )

        return response.json()

    def _lookup_email(self, maker: DecisionMaker) -> DecisionMaker:
        """
        Look up the verified work email for one decision maker.
        Updates the maker in-place; returns the maker regardless.
        """
        logger.debug(f"Eazyreach → looking up '{maker.linkedin_url}'")

        try:
            # POST /find-email  { linkedin_url: str }
            data = self._post("find-email", {
                "linkedin_url": maker.linkedin_url,
            })
        except Exception as exc:
            logger.warning(
                f"Eazyreach failed for '{maker.linkedin_url}': {exc}"
            )
            return maker

        email = (
            data.get("email")
            or data.get("work_email")
            or data.get("verified_email")
            or ""
        )

        if is_valid_email(email):
            maker.email = email.lower().strip()
            logger.debug(
                f"Eazyreach → found email for {maker.name}: {maker.email}"
            )
        else:
            logger.debug(
                f"Eazyreach → no valid email for {maker.name} "
                f"(raw='{email}')"
            )

        return maker

    def enrich_emails(
        self,
        decision_makers: list[DecisionMaker],
    ) -> list[DecisionMaker]:
        """
        Enrich all decision makers with verified email addresses in parallel.

        Returns:
            The same list with `.email` populated where found.
            Makers without a valid email are retained in the list but flagged.
        """
        logger.info(
            f"Eazyreach → enriching {len(decision_makers)} contacts "
            f"({settings.MAX_WORKERS} threads)"
        )

        enriched: list[DecisionMaker] = []
        skipped = 0

        with ThreadPoolExecutor(max_workers=settings.MAX_WORKERS) as pool:
            futures = {
                pool.submit(self._lookup_email, maker): maker
                for maker in decision_makers
            }
            for future in as_completed(futures):
                try:
                    maker = future.result()
                    if maker.email:
                        enriched.append(maker)
                    else:
                        skipped += 1
                except Exception as exc:
                    logger.error(f"Eazyreach thread error: {exc}")
                    skipped += 1

        logger.info(
            f"Eazyreach → {len(enriched)} emails found, {skipped} skipped"
        )
        return enriched
