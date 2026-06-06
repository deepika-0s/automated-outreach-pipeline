"""
Validation utilities for data entering and leaving each pipeline stage.
"""

import re
from typing import Optional

# RFC 5322-compliant email regex (simplified but robust)
_EMAIL_RE = re.compile(
    r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$"
)

# Basic domain validation
_DOMAIN_RE = re.compile(
    r"^(?:[a-zA-Z0-9](?:[a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,}$"
)

# LinkedIn URL pattern
_LINKEDIN_RE = re.compile(
    r"^https?://(www\.)?linkedin\.com/in/[a-zA-Z0-9\-_%]+/?$"
)


def is_valid_email(email: Optional[str]) -> bool:
    if not email or not isinstance(email, str):
        return False
    return bool(_EMAIL_RE.match(email.strip()))


def is_valid_domain(domain: Optional[str]) -> bool:
    if not domain or not isinstance(domain, str):
        return False
    d = domain.strip().lstrip("https://").lstrip("http://").lstrip("www.").split("/")[0]
    return bool(_DOMAIN_RE.match(d))


def normalize_domain(domain: str) -> str:
    """Strip protocol, www, trailing slashes and lowercase."""
    d = domain.strip().lower()
    for prefix in ("https://www.", "http://www.", "https://", "http://", "www."):
        if d.startswith(prefix):
            d = d[len(prefix):]
    return d.split("/")[0]


def is_valid_linkedin_url(url: Optional[str]) -> bool:
    if not url or not isinstance(url, str):
        return False
    return bool(_LINKEDIN_RE.match(url.strip()))


def deduplicate(items: list, key=None) -> list:
    """Return a list with duplicates removed, preserving insertion order."""
    seen = set()
    result = []
    for item in items:
        k = key(item) if key else item
        if k not in seen:
            seen.add(k)
            result.append(item)
    return result
