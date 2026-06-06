"""
Pipeline Orchestrator.
Coordinates the 4-stage cold outreach pipeline:
  Stage 1: Ocean.io  → Similar companies
  Stage 2: Prospeo   → Decision makers
  Stage 3: Eazyreach → Verified emails
  Stage 4: Brevo     → Send personalized emails

Each stage is guarded: failures are isolated, logged, and never crash
the outer pipeline.
"""

import sys
import time
from typing import Optional

from config.settings import settings
from models.schemas import PipelineResult, PipelineStatus
from services.ocean_service import OceanService
from services.prospeo_service import ProspeoService
from services.eazyreach_service import EazyreachService
from services.brevo_service import BrevoService
from utils.logger import get_logger
from utils.validators import normalize_domain, is_valid_domain

logger = get_logger("orchestrator")

# ANSI helpers for the CLI progress display
_BOLD = "\033[1m"
_GREEN = "\033[32m"
_CYAN = "\033[36m"
_YELLOW = "\033[33m"
_RESET = "\033[0m"
_CHECK = f"{_GREEN}✔{_RESET}"
_CROSS = f"\033[31m✘{_RESET}"
_ARROW = f"{_CYAN}→{_RESET}"


def _banner(text: str):
    line = "─" * (len(text) + 4)
    print(f"\n{_CYAN}{line}{_RESET}")
    print(f"{_CYAN}│{_RESET} {_BOLD}{text}{_RESET} {_CYAN}│{_RESET}")
    print(f"{_CYAN}{line}{_RESET}\n")


def _stage_header(n: int, title: str):
    print(f"\n{_BOLD}Stage {n}/4 — {title}{_RESET}")
    print("  " + "·" * 40)


def _ask_confirmation(summary: dict) -> bool:
    """Display the pre-send summary and ask the user to confirm."""
    print(f"\n{'═'*50}")
    print(f"{_BOLD}  📊  Pre-Send Summary{_RESET}")
    print(f"{'═'*50}")
    print(f"  Companies found  : {_BOLD}{summary['companies']}{_RESET}")
    print(f"  Decision makers  : {_BOLD}{summary['decision_makers']}{_RESET}")
    print(f"  Verified emails  : {_BOLD}{summary['emails']}{_RESET}")
    print(f"{'═'*50}\n")

    while True:
        try:
            answer = input(
                f"  {_YELLOW}Proceed with sending emails? (yes/no):{_RESET} "
            ).strip().lower()
        except (EOFError, KeyboardInterrupt):
            print("\nAborted.")
            return False

        if answer in ("yes", "y"):
            return True
        if answer in ("no", "n"):
            print("  Sending cancelled by user.")
            return False
        print("  Please type 'yes' or 'no'.")


class PipelineOrchestrator:
    """Runs the full automated cold outreach pipeline end-to-end."""

    def __init__(self):
        self.ocean = OceanService()
        self.prospeo = ProspeoService()
        self.eazyreach = EazyreachService()
        self.brevo = BrevoService()

    def run(
        self,
        seed_domain: str,
        max_companies: Optional[int] = None,
        max_per_company: Optional[int] = None,
        max_emails: Optional[int] = None,
        dry_run: bool = False,
        skip_confirm: bool = False,
    ) -> PipelineResult:
        """
        Execute the full pipeline for a given seed domain.

        Args:
            seed_domain     : Target company domain to seed the pipeline (e.g. 'zomato.com')
            max_companies   : Override for MAX_SIMILAR_COMPANIES
            max_per_company : Override for MAX_DECISION_MAKERS_PER_COMPANY
            max_emails      : Override for MAX_EMAILS_TO_SEND
            dry_run         : Build emails but don't actually send them
            skip_confirm    : Skip the interactive confirmation prompt

        Returns:
            PipelineResult containing all collected data and the final status.
        """
        start = time.time()

        # ── Pre-flight ─────────────────────────────────────────────────────────
        domain = normalize_domain(seed_domain)
        if not is_valid_domain(domain):
            logger.error(f"Invalid domain: '{seed_domain}'")
            print(f"\n{_CROSS}  Invalid domain: '{seed_domain}'. "
                  "Please provide a valid domain like 'zomato.com'.")
            sys.exit(1)

        _banner(f"Cold Outreach Pipeline  ·  {domain}")
        logger.info(f"Pipeline starting for '{domain}'")

        result = PipelineResult(input_domain=domain, status=PipelineStatus.RUNNING)

        # ── Stage 1: Find similar companies ────────────────────────────────────
        _stage_header(1, "Finding similar companies via Ocean.io")
        try:
            companies = self.ocean.find_similar_companies(
                seed_domain=domain,
                limit=max_companies or settings.MAX_SIMILAR_COMPANIES,
            )
            result.companies = companies
            if companies:
                print(f"  {_CHECK}  {len(companies)} companies found")
                for c in companies[:5]:
                    print(f"       {_ARROW} {c.domain}")
                if len(companies) > 5:
                    print(f"       … and {len(companies) - 5} more")
            else:
                print(f"  {_CROSS}  No similar companies found — pipeline halted.")
                result.status = PipelineStatus.FAILED
                result.errors.append("Ocean.io returned 0 companies")
                return result
        except Exception as exc:
            logger.error(f"Stage 1 critical error: {exc}")
            result.status = PipelineStatus.FAILED
            result.errors.append(f"Stage 1: {exc}")
            return result

        # ── Stage 2: Find decision makers ──────────────────────────────────────
        _stage_header(2, "Finding decision makers via Prospeo")
        try:
            makers = self.prospeo.find_decision_makers(
                companies=companies,
                max_per_company=max_per_company or settings.MAX_DECISION_MAKERS_PER_COMPANY,
            )
            result.decision_makers = makers
            if makers:
                print(f"  {_CHECK}  {len(makers)} decision makers found")
                for m in makers[:4]:
                    print(f"       {_ARROW} {m.name} — {m.title} @ {m.company_domain}")
                if len(makers) > 4:
                    print(f"       … and {len(makers) - 4} more")
            else:
                print(f"  {_CROSS}  No decision makers found — pipeline halted.")
                result.status = PipelineStatus.FAILED
                result.errors.append("Prospeo returned 0 decision makers")
                return result
        except Exception as exc:
            logger.error(f"Stage 2 critical error: {exc}")
            result.status = PipelineStatus.FAILED
            result.errors.append(f"Stage 2: {exc}")
            return result

        # ── Stage 3: Extract verified emails ───────────────────────────────────
        _stage_header(3, "Extracting verified emails via Eazyreach")
        try:
            enriched = self.eazyreach.enrich_emails(decision_makers=makers)
            if enriched:
                print(f"  {_CHECK}  {len(enriched)} verified emails extracted")
                for m in enriched[:4]:
                    print(f"       {_ARROW} {m.name} → {m.email}")
                if len(enriched) > 4:
                    print(f"       … and {len(enriched) - 4} more")
            else:
                print(f"  {_CROSS}  No verified emails found — pipeline halted.")
                result.status = PipelineStatus.FAILED
                result.errors.append("Eazyreach returned 0 verified emails")
                return result
        except Exception as exc:
            logger.error(f"Stage 3 critical error: {exc}")
            result.status = PipelineStatus.FAILED
            result.errors.append(f"Stage 3: {exc}")
            return result

        # Apply email limit
        cap = max_emails or settings.MAX_EMAILS_TO_SEND
        final_targets = enriched[:cap]

        # ── Safety checkpoint ──────────────────────────────────────────────────
        summary = {
            "companies": len(companies),
            "decision_makers": len(makers),
            "emails": len(final_targets),
        }

        if not skip_confirm:
            confirmed = _ask_confirmation(summary)
            if not confirmed:
                result.status = PipelineStatus.SKIPPED
                return result
        else:
            _ask_confirmation(summary)  # print summary even if skipping confirm
            print(f"  {_YELLOW}Auto-confirming (--yes flag){_RESET}")

        # ── Stage 4: Send emails ───────────────────────────────────────────────
        _stage_header(4, "Sending personalized emails via Brevo")
        try:
            sent, failed = self.brevo.send_batch(
                decision_makers=final_targets,
                limit=cap,
                dry_run=dry_run,
            )
            result.emails_sent = sent

            if dry_run:
                print(
                    f"  {_CHECK}  [DRY RUN] Would have sent {sent} emails "
                    f"({failed} would have failed)"
                )
            else:
                print(
                    f"  {_CHECK}  {sent} emails sent successfully"
                    + (f"  ({failed} failed)" if failed else "")
                )
        except Exception as exc:
            logger.error(f"Stage 4 critical error: {exc}")
            result.status = PipelineStatus.FAILED
            result.errors.append(f"Stage 4: {exc}")
            return result

        # ── Final summary ──────────────────────────────────────────────────────
        elapsed = time.time() - start
        result.status = PipelineStatus.SUCCESS

        print(f"\n{'═'*50}")
        print(f"{_BOLD}  {_GREEN}✔  Pipeline Complete{_RESET}  "
              f"({elapsed:.1f}s)")
        print(f"{'═'*50}")
        print(f"  Domain   : {domain}")
        print(f"  Companies: {len(companies)}")
        print(f"  Contacts : {len(makers)}")
        print(f"  Emailed  : {result.emails_sent}")
        if result.errors:
            print(f"  Warnings : {len(result.errors)}")
        print(f"{'═'*50}\n")

        logger.info(
            f"Pipeline complete for '{domain}' — "
            f"{result.emails_sent} emails sent in {elapsed:.1f}s"
        )
        return result
