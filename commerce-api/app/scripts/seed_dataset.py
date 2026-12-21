"""CLI entry point for idempotent Twiggy Genie dataset seeding.

Usage:
    python -m app.scripts.seed_dataset
    python -m app.scripts.seed_dataset --path ../data/raw/twiggy_genie_v1 --format auto --strict
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.database.session import get_session_factory
from app.services.dataset_importer import import_dataset


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description="Idempotently validate and seed Twiggy Genie restaurants and dishes."
    )
    parser.add_argument(
        "--path",
        type=Path,
        default=settings.dataset_path,
        help="Path to the extracted dataset directory containing restaurants/dishes JSON or CSV.",
    )
    parser.add_argument(
        "--format",
        choices=("auto", "json", "csv"),
        default="auto",
        help="Dataset format to import. 'auto' prefers JSON when both exist.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Abort transaction if any record fails validation.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    configure_logging(settings.log_level)
    args = parse_args(argv)

    session = get_session_factory()()
    try:
        report = import_dataset(
            session,
            args.path,
            source_format=args.format,
            strict=args.strict,
            commit=True,
        )
    except Exception as exc:
        session.rollback()
        print(json.dumps({"status": "failed", "error": str(exc)}, indent=2), file=sys.stderr)
        return 1
    finally:
        session.close()

    print(json.dumps(report.to_dict(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
