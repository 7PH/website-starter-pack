# ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

"""
Scheduled backup tasks using APScheduler for cron-style scheduling.
"""

import os

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from ..controllers.backups import BACKUP_DIR, backups_writable, run_backup
from ..helpers.logging import get_logger
from ..schemas.backup import BackupTag

logger = get_logger(__name__)

scheduler = AsyncIOScheduler()


def scheduled_backup():
    """Run scheduled database backup."""
    try:
        logger.info("Starting scheduled backup")
        backup = run_backup(tag=BackupTag.automatic)
        logger.info(f"Scheduled backup completed: {backup.filename}")
    except Exception:
        logger.exception("Scheduled backup failed")


def register_backup_tasks(app):
    from . import CORE_LOCK_ID_BACKUP, DAILY_BACKUP_HOUR
    from ._scheduler import register_cron_task

    # Docker creates a missing bind-mounted dir as root, and the backend doesn't run as root.
    if not backups_writable():
        logger.error(
            "Backups dir %s is not writable by uid %s: every backup will fail. Fix it on the host: chown it to the app user.",
            BACKUP_DIR,
            os.getuid(),
        )

    register_cron_task(
        app,
        scheduler,
        job_func=scheduled_backup,
        cron=CronTrigger(hour=DAILY_BACKUP_HOUR, minute=0),
        job_id="daily_backup",
        log_name="Backup",
        cluster_lock_id=CORE_LOCK_ID_BACKUP,
    )
