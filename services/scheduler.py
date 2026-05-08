"""Background scheduler for automated test runs (APScheduler)."""
from __future__ import annotations
import logging
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

_scheduler = None
_app = None


def init_scheduler(app):
    global _scheduler, _app
    _app = app
    try:
        from apscheduler.schedulers.background import BackgroundScheduler
        _scheduler = BackgroundScheduler(timezone="UTC")
        _scheduler.start()
        with app.app_context():
            _reload_all_jobs()
        logger.info("Scheduler avviato — %d job caricati", len(_scheduler.get_jobs()))
    except ImportError:
        logger.warning("APScheduler non installato — run programmati non disponibili")
    except Exception as e:
        logger.error("Errore avvio scheduler: %s", e)


def _reload_all_jobs():
    if _scheduler is None:
        return
    for job in list(_scheduler.get_jobs()):
        if job.id.startswith("sched_"):
            job.remove()
    import database as db
    schedules = list(db.get_schedules_col().find({"enabled": True}))
    for s in schedules:
        _register_job(s)


def _register_job(doc):
    if _scheduler is None:
        return
    from apscheduler.triggers.cron import CronTrigger
    sid = str(doc["_id"])
    cron = doc.get("cron", {})
    try:
        trigger = CronTrigger(
            hour=cron.get("hour", 0),
            minute=cron.get("minute", 0),
            day_of_week=cron.get("day_of_week") or "*",
            timezone="UTC",
        )
        _scheduler.add_job(
            _fire_run,
            trigger=trigger,
            id=f"sched_{sid}",
            args=[sid],
            replace_existing=True,
            misfire_grace_time=3600,
        )
    except Exception as e:
        logger.error("Registrazione job %s fallita: %s", sid, e)


def _fire_run(schedule_id: str):
    """Eseguito da APScheduler in un thread background."""
    if _app is None:
        return
    with _app.app_context():
        import database as db
        from bson import ObjectId
        from modules.batch_runner import start_run

        doc = db.get_schedules_col().find_one({"_id": ObjectId(schedule_id)})
        if not doc or not doc.get("enabled"):
            return

        template = db.get_run_templates_col().find_one(
            {"_id": ObjectId(doc["template_id"])}
        ) if doc.get("template_id") else None

        if not template:
            logger.error("Template non trovato per schedule %s", schedule_id)
            return

        now = datetime.now(timezone.utc)
        run_name = (doc.get("run_name_template") or "Scheduled {date}").replace(
            "{date}", now.strftime("%Y-%m-%d %H:%M")
        )
        config = {"targets": template.get("targets", [])}
        if template.get("override_credentials_role"):
            config["override_credentials_role"] = template["override_credentials_role"]

        try:
            run_id = start_run(str(doc["suite_id"]), run_name, config)
            db.get_schedules_col().update_one(
                {"_id": doc["_id"]},
                {"$set": {"last_run_at": now, "last_run_id": run_id}}
            )
            logger.info("Run programmato avviato: %s (schedule %s)", run_id, schedule_id)
        except Exception as e:
            logger.error("Run programmato fallito per schedule %s: %s", schedule_id, e)


def reload_schedule(schedule_id: str):
    """Ricarica un singolo job dopo create/update/delete."""
    if _scheduler is None:
        return
    import database as db
    from bson import ObjectId

    job_id = f"sched_{schedule_id}"
    try:
        _scheduler.remove_job(job_id)
    except Exception:
        pass

    doc = db.get_schedules_col().find_one({"_id": ObjectId(schedule_id)})
    if doc and doc.get("enabled"):
        _register_job(doc)


def get_next_run_time(schedule_id: str) -> str | None:
    if _scheduler is None:
        return None
    job = _scheduler.get_job(f"sched_{schedule_id}")
    if job and job.next_run_time:
        return job.next_run_time.isoformat()
    return None
