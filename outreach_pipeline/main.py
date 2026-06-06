#!/usr/bin/env python3
"""
Cold Outreach Pipeline — Entry Point
Usage:
    python main.py <domain>                    # full interactive run
    python main.py <domain> --dry-run          # build emails, don't send
    python main.py <domain> --yes              # skip confirmation prompt
    python main.py <domain> --max-companies 10 --max-emails 20
    python main.py <domain> --dry-run --yes    # CI/testing mode
"""

import sys
import argparse

from config.settings import settings
from pipeline.orchestrator import PipelineOrchestrator
from utils.logger import get_logger

logger = get_logger("main")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="outreach",
        description="Automated cold outreach pipeline — one domain in, emails out.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py zomato.com
  python main.py stripe.com --max-companies 5 --max-emails 10 --dry-run
  python main.py airbnb.com --yes
        """,
    )
    parser.add_argument(
        "domain",
        help="Seed company domain (e.g. zomato.com)",
    )
    parser.add_argument(
        "--max-companies",
        type=int,
        default=None,
        metavar="N",
        help=f"Max similar companies to find (default: {settings.MAX_SIMILAR_COMPANIES})",
    )
    parser.add_argument(
        "--max-per-company",
        type=int,
        default=None,
        metavar="N",
        help=f"Max decision makers per company (default: {settings.MAX_DECISION_MAKERS_PER_COMPANY})",
    )
    parser.add_argument(
        "--max-emails",
        type=int,
        default=None,
        metavar="N",
        help=f"Max emails to send total (default: {settings.MAX_EMAILS_TO_SEND})",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Build emails but do NOT actually send them",
    )
    parser.add_argument(
        "--yes", "-y",
        action="store_true",
        dest="skip_confirm",
        help="Skip the interactive confirmation prompt (auto-approve sending)",
    )
    return parser.parse_args()


def check_config():
    """Warn about missing API keys before the pipeline starts."""
    missing = settings.validate()
    if missing:
        print("\n⚠  Missing required environment variables:")
        for key in missing:
            print(f"   • {key}")
        print(
            "\nPlease copy .env.example to .env and fill in your API keys.\n"
        )
        sys.exit(1)


def main():
    args = parse_args()
    check_config()

    orchestrator = PipelineOrchestrator()

    result = orchestrator.run(
        seed_domain=args.domain,
        max_companies=args.max_companies,
        max_per_company=args.max_per_company,
        max_emails=args.max_emails,
        dry_run=args.dry_run,
        skip_confirm=args.skip_confirm,
    )

    sys.exit(0 if result.status.value in ("success", "skipped") else 1)


if __name__ == "__main__":
    main()
