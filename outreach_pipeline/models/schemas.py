"""
Data schemas for the outreach pipeline.
All structured data flowing between stages is defined here.
"""

from dataclasses import dataclass, field
from typing import Optional
from enum import Enum


class PipelineStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class Company:
    domain: str
    name: Optional[str] = None

    def __hash__(self):
        return hash(self.domain.lower().strip())

    def __eq__(self, other):
        if isinstance(other, Company):
            return self.domain.lower().strip() == other.domain.lower().strip()
        return False

    def display_name(self) -> str:
        if self.name:
            return self.name
        parts = self.domain.split(".")
        return parts[0].capitalize() if parts else self.domain


@dataclass
class DecisionMaker:
    name: str
    title: str
    linkedin_url: str
    company_domain: str
    email: Optional[str] = None

    def __hash__(self):
        return hash(self.linkedin_url.lower().strip())

    def __eq__(self, other):
        if isinstance(other, DecisionMaker):
            return self.linkedin_url.lower().strip() == other.linkedin_url.lower().strip()
        return False

    @property
    def first_name(self) -> str:
        return self.name.split()[0] if self.name else "there"


@dataclass
class OutreachEmail:
    to_email: str
    to_name: str
    subject: str
    body: str
    company_domain: str
    sent: bool = False
    message_id: Optional[str] = None


@dataclass
class PipelineResult:
    input_domain: str
    companies: list = field(default_factory=list)
    decision_makers: list = field(default_factory=list)
    emails_sent: int = 0
    errors: list = field(default_factory=list)
    status: PipelineStatus = PipelineStatus.PENDING
