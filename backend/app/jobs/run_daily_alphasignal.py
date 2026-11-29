"""One-shot AlphaSignal agent job entrypoint."""

from __future__ import annotations

import argparse
import logging
import sys
from urllib.parse import urlparse

from backend.app.core.config import get_settings
from backend.app.db.database import SessionLocal, init_db
from backend.app.services.alphasignal.agent import run_alphasignal_agent
from backend.app.services.tracing import langsmith_run_context

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)


def _database_path_for_log(database_url: str) -> str:
    """Return a log-safe database location (path only, no credentials)."""
    parsed = urlparse(database_url)
    if parsed.scheme.startswith("sqlite"):
        return parsed.path or database_url
    return f"{parsed.scheme}://{parsed.hostname or 'unknown'}{parsed.path or ''}"


def main(trigger: str = "cli") -> int:
    """Run one AlphaSignal agent cycle."""
    settings = get_settings()
    logger.info(
        "Starting AlphaSignal run (trigger=%s, database=%s)",
        trigger,
        _database_path_for_log(settings.database_url),
    )
    init_db()
    db = SessionLocal()
    try:
        with langsmith_run_context(settings, trigger=trigger):
            result = run_alphasignal_agent(db, trigger=trigger)
        logger.info(
            "Run finished: status=%s processed=%s failed=%s message=%s",
            result.status,
            result.processed_count,
            result.failed_count,
            result.message,
        )
        return 0 if result.status != "error" else 1
    except Exception:
        logger.exception("AlphaSignal agent run failed")
        return 1
    finally:
        db.close()


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run one AlphaSignal agent cycle.")
    parser.add_argument(
        "--trigger",
        default="cli",
        help="LangSmith trigger label (default: cli; use cronjob in Kubernetes)",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args()
    raise SystemExit(main(trigger=args.trigger))
