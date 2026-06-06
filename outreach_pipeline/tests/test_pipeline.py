"""
Unit tests for the outreach pipeline.
All external API calls are mocked — no real network requests made.
Run: python -m pytest tests/ -v
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest
from unittest.mock import patch, MagicMock

from models.schemas import Company, DecisionMaker, PipelineStatus
from utils.validators import (
    is_valid_email, is_valid_domain, is_valid_linkedin_url,
    normalize_domain, deduplicate,
)


# ─────────────────────────────────────────────────────────────────────────────
# Validator tests
# ─────────────────────────────────────────────────────────────────────────────

class TestValidators:
    def test_valid_emails(self):
        assert is_valid_email("user@example.com") is True
        assert is_valid_email("first.last+tag@company.co.uk") is True

    def test_invalid_emails(self):
        assert is_valid_email("") is False
        assert is_valid_email(None) is False
        assert is_valid_email("no-at-sign") is False
        assert is_valid_email("missing@tld") is False

    def test_valid_domains(self):
        assert is_valid_domain("zomato.com") is True
        assert is_valid_domain("sub.example.co.uk") is True

    def test_invalid_domains(self):
        assert is_valid_domain("") is False
        assert is_valid_domain("not a domain") is False
        assert is_valid_domain("http://") is False

    def test_normalize_domain(self):
        assert normalize_domain("https://www.zomato.com/") == "zomato.com"
        assert normalize_domain("http://example.com/path") == "example.com"
        assert normalize_domain("www.stripe.com") == "stripe.com"

    def test_valid_linkedin_urls(self):
        assert is_valid_linkedin_url("https://www.linkedin.com/in/johndoe") is True
        assert is_valid_linkedin_url("https://linkedin.com/in/jane-doe-123") is True

    def test_invalid_linkedin_urls(self):
        assert is_valid_linkedin_url("") is False
        assert is_valid_linkedin_url("https://twitter.com/user") is False
        assert is_valid_linkedin_url("linkedin.com/johndoe") is False

    def test_deduplicate_companies(self):
        companies = [
            Company("a.com"), Company("b.com"), Company("a.com"), Company("c.com"),
        ]
        result = deduplicate(companies, key=lambda c: c.domain)
        assert len(result) == 3
        assert [c.domain for c in result] == ["a.com", "b.com", "c.com"]

    def test_deduplicate_makers(self):
        makers = [
            DecisionMaker("Alice", "CEO", "https://linkedin.com/in/alice", "a.com"),
            DecisionMaker("Alice2", "CTO", "https://linkedin.com/in/alice", "a.com"),  # same URL
            DecisionMaker("Bob", "VP", "https://linkedin.com/in/bob", "b.com"),
        ]
        result = deduplicate(makers, key=lambda m: m.linkedin_url)
        assert len(result) == 2


# ─────────────────────────────────────────────────────────────────────────────
# Model tests
# ─────────────────────────────────────────────────────────────────────────────

class TestModels:
    def test_company_display_name(self):
        c = Company("zomato.com", name="Zomato Ltd")
        assert c.display_name() == "Zomato Ltd"

        c2 = Company("swiggy.com")
        assert c2.display_name() == "Swiggy"

    def test_decision_maker_first_name(self):
        m = DecisionMaker("John Doe", "CEO", "https://linkedin.com/in/jd", "x.com")
        assert m.first_name == "John"

    def test_company_equality(self):
        assert Company("Zomato.COM") == Company("zomato.com")

    def test_maker_equality(self):
        m1 = DecisionMaker("A", "CEO", "https://linkedin.com/in/a", "x.com")
        m2 = DecisionMaker("B", "CTO", "https://linkedin.com/in/a", "y.com")
        assert m1 == m2  # same LinkedIn URL → same person


# ─────────────────────────────────────────────────────────────────────────────
# Ocean service tests (mocked)
# ─────────────────────────────────────────────────────────────────────────────

MOCK_OCEAN_RESPONSE = {
    "companies": [
        {"domain": "swiggy.com", "name": "Swiggy"},
        {"domain": "dunzo.com", "name": "Dunzo"},
        {"domain": "invalid domain!", "name": "Bad"},  # should be filtered
        {"domain": "zomato.com", "name": "Zomato"},    # seed — should be excluded
    ]
}


class TestOceanService:
    @patch("services.ocean_service.requests.Session")
    def test_find_similar_companies(self, mock_session_cls):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = MOCK_OCEAN_RESPONSE

        mock_session = MagicMock()
        mock_session.post.return_value = mock_resp
        mock_session_cls.return_value = mock_session

        from services.ocean_service import OceanService
        service = OceanService()
        result = service.find_similar_companies("zomato.com", limit=10)

        assert len(result) == 2  # bad domain and seed filtered out
        domains = [c.domain for c in result]
        assert "swiggy.com" in domains
        assert "dunzo.com" in domains
        assert "zomato.com" not in domains

    @patch("services.ocean_service.requests.Session")
    def test_api_failure_returns_empty(self, mock_session_cls):
        mock_session = MagicMock()
        mock_session.post.side_effect = Exception("Connection error")
        mock_session_cls.return_value = mock_session

        from services.ocean_service import OceanService
        service = OceanService()
        result = service.find_similar_companies("zomato.com")
        assert result == []


# ─────────────────────────────────────────────────────────────────────────────
# Prospeo service tests (mocked)
# ─────────────────────────────────────────────────────────────────────────────

MOCK_PROSPEO_RESPONSE = {
    "response": [
        {
            "full_name": "Alice Smith",
            "job_title": "CEO",
            "linkedin_url": "https://linkedin.com/in/alice-smith",
        },
        {
            "full_name": "Bob Jones",
            "job_title": "Marketing Intern",  # not a decision maker
            "linkedin_url": "https://linkedin.com/in/bob-jones",
        },
        {
            "full_name": "Carol Lee",
            "job_title": "VP Engineering",
            "linkedin_url": "not-a-valid-linkedin-url",  # invalid URL
        },
        {
            "full_name": "Dan Park",
            "job_title": "CTO",
            "linkedin_url": "https://linkedin.com/in/dan-park",
        },
    ]
}


class TestProspeoService:
    @patch("services.prospeo_service.requests.Session")
    def test_find_decision_makers(self, mock_session_cls):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = MOCK_PROSPEO_RESPONSE

        mock_session = MagicMock()
        mock_session.post.return_value = mock_resp
        mock_session_cls.return_value = mock_session

        from services.prospeo_service import ProspeoService
        service = ProspeoService()
        companies = [Company("swiggy.com")]
        result = service.find_decision_makers(companies, max_per_company=5)

        assert len(result) == 2  # only CEO and CTO pass (intern filtered, invalid URL filtered)
        names = [m.name for m in result]
        assert "Alice Smith" in names
        assert "Dan Park" in names


# ─────────────────────────────────────────────────────────────────────────────
# Eazyreach service tests (mocked)
# ─────────────────────────────────────────────────────────────────────────────

class TestEazyreachService:
    @patch("services.eazyreach_service.requests.Session")
    def test_enrich_emails(self, mock_session_cls):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"email": "alice@swiggy.com"}

        mock_session = MagicMock()
        mock_session.post.return_value = mock_resp
        mock_session_cls.return_value = mock_session

        from services.eazyreach_service import EazyreachService
        service = EazyreachService()
        maker = DecisionMaker(
            name="Alice Smith",
            title="CEO",
            linkedin_url="https://linkedin.com/in/alice-smith",
            company_domain="swiggy.com",
        )
        result = service.enrich_emails([maker])

        assert len(result) == 1
        assert result[0].email == "alice@swiggy.com"

    @patch("services.eazyreach_service.requests.Session")
    def test_invalid_email_excluded(self, mock_session_cls):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"email": "not-an-email"}

        mock_session = MagicMock()
        mock_session.post.return_value = mock_resp
        mock_session_cls.return_value = mock_session

        from services.eazyreach_service import EazyreachService
        service = EazyreachService()
        maker = DecisionMaker(
            name="Bob", title="CTO",
            linkedin_url="https://linkedin.com/in/bob",
            company_domain="swiggy.com",
        )
        result = service.enrich_emails([maker])
        assert len(result) == 0  # invalid email → excluded


# ─────────────────────────────────────────────────────────────────────────────
# Brevo service tests (mocked)
# ─────────────────────────────────────────────────────────────────────────────

class TestBrevoService:
    @patch("services.brevo_service.requests.Session")
    def test_send_email(self, mock_session_cls):
        mock_resp = MagicMock()
        mock_resp.status_code = 201
        mock_resp.json.return_value = {"messageId": "test-msg-123"}

        mock_session = MagicMock()
        mock_session.post.return_value = mock_resp
        mock_session_cls.return_value = mock_session

        from services.brevo_service import BrevoService, OutreachEmail
        service = BrevoService()
        email = OutreachEmail(
            to_email="ceo@swiggy.com",
            to_name="Alice Smith",
            subject="Quick idea for Swiggy",
            body="Hi Alice, ...",
            company_domain="swiggy.com",
        )
        result = service.send_email(email)
        assert result is True
        assert email.sent is True
        assert email.message_id == "test-msg-123"

    def test_dry_run_does_not_call_api(self):
        """dry_run=True should produce sent=N without any HTTP calls."""
        from services.brevo_service import BrevoService
        service = BrevoService()
        maker = DecisionMaker(
            name="Alice Smith",
            title="CEO",
            linkedin_url="https://linkedin.com/in/alice-smith",
            company_domain="swiggy.com",
            email="ceo@swiggy.com",
        )

        # No mock needed — if any HTTP is attempted, it'll fail (no credentials)
        # We just verify the counts are correct
        with patch.object(service, "send_email") as mock_send:
            sent, failed = service.send_batch([maker], dry_run=True)
            mock_send.assert_not_called()
            assert sent == 1
            assert failed == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
