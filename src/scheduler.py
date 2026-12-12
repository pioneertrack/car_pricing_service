from __future__ import annotations

import logging
import time

import schedule

from src.config import load_settings
from src.monitor import run_once

logger = logging.getLogger(__name__)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = load_settings()
    minutes = max(5, settings.check_interval_minutes)
    logger.info("Starting CarBravo monitor every %s minutes", minutes)

    def job() -> None:
        try:
            run_once(settings)
        except Exception:
            logger.exception("Monitor run failed")

    job()
    schedule.every(minutes).minutes.do(job)
    while True:
        schedule.run_pending()
        time.sleep(15)


if __name__ == "__main__":
    main()
