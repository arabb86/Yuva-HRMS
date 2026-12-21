"""Background jobs.

Run once from a scheduler (cron, Cloud Scheduler):   python -m app.jobs
Or let the API run them itself every RUN_JOBS_EVERY_MINUTES (RUN_SCHEDULER=true, the default).
Each job is safe to run repeatedly and from more than one place at once.
"""

import logging
import threading

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.services.email import deliver
from app.services.leave import credit_everyone
from app.services.notifications import prune_old
from app.services.offboarding import complete_due_exits
from app.services.onboarding import process_cancelled_onboarding_retention, send_due_probation_reminders, send_due_reminders
from app.services.training import send_overdue_reminders_and_escalations

log = logging.getLogger("yuva.jobs")


def run_once() -> int:
    with SessionLocal() as db:
        exits = complete_due_exits(db)
    if exits:
        log.info("completed %s exit(s) whose last working day has passed", exits)
    with SessionLocal() as db:
        credit_everyone(db)  # leave credits, carry forward and lapses that have become due
    with SessionLocal() as db:
        pruned = prune_old(db)
    if pruned:
        log.info("pruned %s old notification(s)", pruned)
    with SessionLocal() as db:
        emails = send_due_reminders(db)
    for email in emails:
        deliver(email)
    if emails:
        log.info("sent %s onboarding reminder(s)", len(emails))
    with SessionLocal() as db:
        probation_emails = send_due_probation_reminders(db)
    for email in probation_emails:
        deliver(email)
    if probation_emails:
        log.info("sent %s probation reminder(s)", len(probation_emails))
    with SessionLocal() as db:
        warn_emails, purged = process_cancelled_onboarding_retention(db)
    for email in warn_emails:
        deliver(email)
    if warn_emails:
        log.info("sent %s cancelled-onboarding document purge warning(s)", len(warn_emails))
    if purged:
        log.info("purged documents for %s cancelled onboarding(s)", purged)
    with SessionLocal() as db:
        tr_emails = send_overdue_reminders_and_escalations(db)
    for email in tr_emails:
        deliver(email)
    return len(emails) + len(probation_emails) + len(warn_emails) + len(tr_emails)


def start_background_scheduler() -> threading.Event:
    stop = threading.Event()
    every = max(get_settings().run_jobs_every_minutes, 1) * 60

    def loop():
        delay = 10  # first run shortly after start-up, then on the interval
        while not stop.wait(delay):
            delay = every
            try:
                run_once()
            except Exception:  # noqa: BLE001 - a failed run must not stop future runs
                log.exception("background job run failed")

    threading.Thread(target=loop, name="yuva-jobs", daemon=True).start()
    return stop


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_once()
    print("Jobs finished.")
