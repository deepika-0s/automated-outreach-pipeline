"""
Central configuration management.
All settings loaded from environment variables via .env file.
"""

import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass
class Settings:
    # === API Keys ===
    OCEAN_API_KEY: str = os.getenv("OCEAN_API_KEY", "")
    PROSPEO_API_KEY: str = os.getenv("PROSPEO_API_KEY", "")
    EAZYREACH_API_KEY: str = os.getenv("EAZYREACH_API_KEY", "")
    BREVO_API_KEY: str = os.getenv("BREVO_API_KEY", "")

    # === API Base URLs ===
    OCEAN_BASE_URL: str = os.getenv("OCEAN_BASE_URL", "https://api.ocean.io/v1")
    PROSPEO_BASE_URL: str = os.getenv("PROSPEO_BASE_URL", "https://api.prospeo.io/v1")
    EAZYREACH_BASE_URL: str = os.getenv("EAZYREACH_BASE_URL", "https://api.eazyreach.io/v1")
    BREVO_BASE_URL: str = os.getenv("BREVO_BASE_URL", "https://api.brevo.com/v3")

    # === Sender Identity ===
    SENDER_EMAIL: str = os.getenv("SENDER_EMAIL", "")
    SENDER_NAME: str = os.getenv("SENDER_NAME", "")

    # === Pipeline Limits ===
    MAX_SIMILAR_COMPANIES: int = int(os.getenv("MAX_SIMILAR_COMPANIES", "20"))
    MAX_DECISION_MAKERS_PER_COMPANY: int = int(os.getenv("MAX_DECISION_MAKERS_PER_COMPANY", "3"))
    MAX_EMAILS_TO_SEND: int = int(os.getenv("MAX_EMAILS_TO_SEND", "50"))

    # === Retry Config ===
    MAX_RETRIES: int = int(os.getenv("MAX_RETRIES", "3"))
    RETRY_BACKOFF_BASE: float = float(os.getenv("RETRY_BACKOFF_BASE", "2.0"))
    RETRY_BACKOFF_MAX: float = float(os.getenv("RETRY_BACKOFF_MAX", "60.0"))

    # === Logging ===
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    LOG_FILE: str = os.getenv("LOG_FILE", "pipeline.log")

    # === Concurrency ===
    MAX_WORKERS: int = int(os.getenv("MAX_WORKERS", "5"))

    def validate(self) -> list[str]:
        """Return list of missing required config keys."""
        errors = []
        required = [
            ("OCEAN_API_KEY", self.OCEAN_API_KEY),
            ("PROSPEO_API_KEY", self.PROSPEO_API_KEY),
            ("EAZYREACH_API_KEY", self.EAZYREACH_API_KEY),
            ("BREVO_API_KEY", self.BREVO_API_KEY),
            ("SENDER_EMAIL", self.SENDER_EMAIL),
            ("SENDER_NAME", self.SENDER_NAME),
        ]
        for name, val in required:
            if not val:
                errors.append(name)
        return errors


settings = Settings()
