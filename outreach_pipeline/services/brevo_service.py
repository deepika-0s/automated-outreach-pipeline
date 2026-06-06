"""
Brevo (formerly Sendinblue) API service.
Sends personalized cold outreach emails via transactional email API.
Docs: https://developers.brevo.com/reference/sendtransacemail
"""

import requests
from typing import Optional

from config.settings import settings
from models.schemas import DecisionMaker, OutreachEmail
from utils.logger import get_logger
from utils.retry import retry, RateLimitError, APIError

logger = get_logger("brevo")


# ─────────────────────────────────────────────────────────────────────────────
# Email template
# ─────────────────────────────────────────────────────────────────────────────

def build_email(maker: DecisionMaker) -> OutreachEmail:
    """
    Build a fully personalized outreach email for a single decision maker.

    Template variables:
        {{name}}         - First name of the contact
        {{full_name}}    - Full name
        {{title}}        - Job title
        {{company}}      - Company display name (derived from domain)
    """
    company_name = maker.company_domain.split(".")[0].capitalize()
    first_name = maker.first_name

    subject = f"Quick idea for {company_name}"

    body = f"""Hi {first_name},

I came across {company_name} and was genuinely impressed by what you're building.

As {maker.title} at {company_name}, you're likely thinking about how to scale \
operations without a proportional increase in headcount. That's exactly where \
we come in.

We help companies like yours automate repetitive workflows so your team can focus \
on what actually moves the needle. A few of our clients have seen 40-60% time \
savings within the first 90 days.

I'd love to share a few specific ideas that could apply directly to {company_name}.

Would you be open to a 20-minute call this week?

Best regards,
{settings.SENDER_NAME}

---
This email was sent to {maker.email}. To unsubscribe, reply with "unsubscribe".
"""

    return OutreachEmail(
        to_email=maker.email,
        to_name=maker.name,
        subject=subject,
        body=body,
        company_domain=maker.company_domain,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Brevo service
# ─────────────────────────────────────────────────────────────────────────────

class BrevoService:
    """Wraps the Brevo transactional email API."""

    BASE_URL = settings.BREVO_BASE_URL

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "api-key": settings.BREVO_API_KEY,
            "Content-Type": "application/json",
            "Accept": "application/json",
        })

    @retry(exceptions=(requests.RequestException, RateLimitError, APIError))
    def _send(self, payload: dict) -> dict:
        url = f"{self.BASE_URL}/smtp/email"
        response = self.session.post(url, json=payload, timeout=30)

        if response.status_code == 429:
            raise RateLimitError("Brevo rate limit hit")
        if response.status_code >= 400:
            raise APIError(
                f"Brevo returned {response.status_code}: {response.text}",
                status_code=response.status_code,
            )

        return response.json()

    def send_email(self, email: OutreachEmail) -> bool:
        """
        Send a single transactional email via Brevo.

        Returns:
            True if sent successfully, False on any failure.
        """
        payload = {
            "sender": {
                "name": settings.SENDER_NAME,
                "email": settings.SENDER_EMAIL,
            },
            "to": [{"email": email.to_email, "name": email.to_name}],
            "subject": email.subject,
            "textContent": email.body,
        }

        try:
            result = self._send(payload)
            email.sent = True
            email.message_id = result.get("messageId", "")
            logger.info(
                f"Brevo → sent to {email.to_email} "
                f"(msgId={email.message_id})"
            )
            return True
        except Exception as exc:
            logger.error(f"Brevo → failed for {email.to_email}: {exc}")
            return False

    def send_batch(
        self,
        decision_makers: list[DecisionMaker],
        limit: Optional[int] = None,
        dry_run: bool = False,
    ) -> tuple[int, int]:
        """
        Build and send personalized emails to a list of decision makers.

        Args:
            decision_makers: Contacts with verified emails
            limit: Max number of emails to send (default from settings)
            dry_run: If True, build emails but do not actually send

        Returns:
            Tuple of (sent_count, failed_count)
        """
        cap = limit or settings.MAX_EMAILS_TO_SEND
        targets = decision_makers[:cap]

        logger.info(
            f"Brevo → {'[DRY RUN] ' if dry_run else ''}"
            f"sending {len(targets)} emails"
        )

        sent = 0
        failed = 0

        for maker in targets:
            if not maker.email:
                logger.warning(f"Skipping {maker.name}: no email")
                failed += 1
                continue

            email = build_email(maker)

            if dry_run:
                logger.info(
                    f"[DRY RUN] Would send → {email.to_email} | "
                    f"Subject: {email.subject}"
                )
                sent += 1
                continue

            if self.send_email(email):
                sent += 1
            else:
                failed += 1

        logger.info(
            f"Brevo → batch complete: {sent} sent, {failed} failed"
        )
        return sent, failed
