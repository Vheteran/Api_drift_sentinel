from __future__ import annotations

import logging
import os

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy.orm import Session

from .db import SessionLocal
from . import models
from .pipeline import process_endpoint_check

logger = logging.getLogger(__name__)


def poll_all_endpoints() -> None:
    """Run the shared check pipeline for every active monitored endpoint."""
    db: Session = SessionLocal()
    try:
        endpoints = (
            db.query(models.MonitoredEndpoint)
            .filter(models.MonitoredEndpoint.is_active.is_(True))
            .all()
        )
        for ep in endpoints:
            try:
                process_endpoint_check(db, ep)
            except Exception:
                logger.exception("Scheduled check failed for endpoint %s", ep.id)
    finally:
        db.close()


def start_scheduler() -> None:
    interval_min = int(os.getenv("MONITOR_INTERVAL_MINUTES", "60"))
    scheduler = BackgroundScheduler()
    scheduler.add_job(poll_all_endpoints, "interval", minutes=interval_min)
    scheduler.start()
    logger.info("Scheduler started; interval=%s minute(s)", interval_min)
