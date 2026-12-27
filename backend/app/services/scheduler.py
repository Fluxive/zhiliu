import asyncio
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from croniter import croniter
from zoneinfo import ZoneInfo
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db import SessionLocal
from app.models import Subscription, TaskRun
from app.services.hermes import HermesBriefing, HermesItem, HermesResult, HermesUnavailable
from app.core.crypto import SecretDecryptionError

from app.services.hermes_integration import HermesIntegrationService
from app.services.run_service import RunService, as_utc
from app.services.report_service import ReportService

_scheduler: AsyncIOScheduler | None = None
_last_queue_poll_at: datetime | None = None
_last_queue_poll_failed = False
_last_sweep_at: datetime | None = None
_last_sweep_lost_count = 0


def scheduler_snapshot(*, enabled: bool) -> dict[str, object]:
    """Return a non-sensitive runtime summary for operational diagnostics."""
    running = bool(_scheduler is not None and _scheduler.running)
    return {
        "enabled": enabled,
        "running": running,
        "job_count": len(_scheduler.get_jobs()) if running and _scheduler is not None else 0,
        "last_queue_poll_at": _last_queue_poll_at,
        "last_queue_poll_failed": _last_queue_poll_failed,
        "last_sweep_at": _last_sweep_at,
        "last_sweep_lost_count": _last_sweep_lost_count,
    }


def queue_subscription(db: Session, subscription_id: int) -> TaskRun:
    active = db.scalar(
        select(TaskRun).where(
            TaskRun.subscription_id == subscription_id,
            TaskRun.status.in_(("queued", "running")),
        )
    )
    if active is not None:
        return active
    task = TaskRun(subscription_id=subscription_id, status="queued")
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


class DemoHermesClient:
    def __init__(self, subscription: Subscription) -> None:
        self.subscription = subscription

    async def execute(self, _: str, heartbeat=None) -> HermesResult:
        if heartbeat is not None:
            await heartbeat()
        now = datetime.now(timezone.utc)
        title = f"{self.subscription.name}演示更新"
        return HermesResult(
            run_id=f"demo-{int(now.timestamp())}",
            briefing=HermesBriefing(
                title=f"{self.subscription.name}简报",
                kind=self.subscription.kind,
                content="当前为演示模式。配置Hermes API后，此处将展示真实检索和总结结果。",
                period_start=now,
                period_end=now,
            ),
            items=[
                HermesItem(
                    kind=self.subscription.kind,
                    title=title,
                    summary="这是用于验证任务调度、结果入库和页面刷新的演示情报。",
                    url=f"https://example.com/zhiliu-demo/{self.subscription.id}/{int(now.timestamp())}",
                    source="知流演示",
                    published_at=now,
                    keywords=["演示", self.subscription.kind],
                    reason="验证知流与Hermes的任务链路",
                    importance=0.6,
                )
            ],
            raw_output='{"mode":"demo"}',
        )

    async def execute_report(self, _: str, heartbeat=None):
        if heartbeat is not None:
            await heartbeat()
        from app.services.hermes import HermesReport

        now = datetime.now(timezone.utc)
        return HermesReport(
            run_id=f"demo-report-{int(now.timestamp())}",
            title="所选情报专题报告",
            kind=self.subscription.kind,
            content="当前为演示模式。报告依据所选情报整理。[1]",
            raw_output='{"mode":"demo-report"}',
        )


async def process_queued_tasks() -> None:
    global _last_queue_poll_at, _last_queue_poll_failed
    _last_queue_poll_at = datetime.now(timezone.utc)
    try:
        sweep_lost_tasks()
        with SessionLocal() as lookup_db:
            task_ids = list(
                lookup_db.scalars(
                    select(TaskRun.id).where(TaskRun.status == "queued").order_by(TaskRun.started_at).limit(3)
                ).all()
            )

        settings = get_settings()
        async def run_one(task_id: int) -> None:
            # Each task owns its session. The bounded gather keeps one slow Hermes
            # run from blocking every other subscription while preserving SQLite safety.
            with SessionLocal() as db:
                task = db.get(TaskRun, task_id)
                if task is None or task.status != "queued":
                    return
                claimed = db.execute(
                    update(TaskRun)
                    .where(TaskRun.id == task_id, TaskRun.status == "queued")
                    .values(status="running", stage="accepted", heartbeat_at=datetime.now(timezone.utc))
                )
                try:
                    db.commit()
                except Exception:
                    db.rollback()
                    raise
                if claimed.rowcount != 1:
                    return
                db.refresh(task)
                try:
                    client = HermesIntegrationService(db, settings).resolve_client(task.subscription, DemoHermesClient)
                except (HermesUnavailable, SecretDecryptionError) as exc:
                    task.status = "failed"
                    task.stage = "failed"
                    task.heartbeat_at = datetime.now(timezone.utc)
                    task.error_message = str(exc)[:2000]
                    task.finished_at = datetime.now(timezone.utc)
                    task.duration_ms = 0
                    try:
                        db.commit()
                    except Exception:
                        db.rollback()
                        raise
                    return
                if task.origin == "web-report":
                    await ReportService(db, client).execute_task(task.id)
                else:
                    await RunService(db, client, settings=settings).execute_task(task.id)

        await asyncio.gather(*(run_one(task_id) for task_id in task_ids))
    except Exception:
        _last_queue_poll_failed = True
        raise
    else:
        _last_queue_poll_failed = False


def sweep_lost_tasks() -> int:
    global _last_sweep_at, _last_sweep_lost_count
    settings = get_settings()
    stale_after = max(settings.hermes_timeout_seconds * 2, 600)
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=stale_after)
    with SessionLocal() as db:
        records = db.scalars(
            select(TaskRun).where(
                TaskRun.status == "running",
                or_(
                    TaskRun.heartbeat_at < cutoff,
                    (TaskRun.heartbeat_at.is_(None) & (TaskRun.started_at < cutoff)),
                ),
            )
        ).all()
        now = datetime.now(timezone.utc)
        for task in records:
            task.status = "failed"
            task.stage = "lost"
            task.error_message = "任务长时间未上报进度，可能已中断"
            task.finished_at = now
            task.duration_ms = max(0, int((now - task.started_at).total_seconds() * 1000))
        if records:
            db.commit()
        _last_sweep_at = now
        _last_sweep_lost_count = len(records)
        return _last_sweep_lost_count


def schedule_due(db: Session, sub: Subscription, now: datetime) -> None:
    due = sub.next_run_at
    due_utc = as_utc(due)
    if due_utc and due_utc > now:
        return
    try:
        local = now.astimezone(ZoneInfo("Asia/Shanghai"))
        following = croniter(sub.schedule, local).get_next(datetime).astimezone(timezone.utc)
    except ValueError:
        return
    # Advance the cursor and enqueue in one transaction, even across restarts.
    claimed = db.execute(update(Subscription).where(
        Subscription.id == sub.id, Subscription.enabled.is_(True),
        Subscription.schedule == sub.schedule, Subscription.next_run_at == due,
    ).values(next_run_at=following, updated_at=Subscription.updated_at)
      .execution_options(synchronize_session=False))
    if claimed.rowcount == 1 and due is not None:
        queue_subscription(db, sub.id)
    db.commit()


def recover_recent_failed_tasks(db: Session, now: datetime) -> int:
    """Queue one bounded recovery attempt for a recent scheduled failure."""
    cutoff = now - timedelta(days=2)
    enabled_ids = set(db.scalars(select(Subscription.id).where(Subscription.enabled.is_(True))).all())
    if not enabled_ids:
        return 0
    recovered = 0
    seen_subscriptions: set[int] = set()
    failed = db.scalars(
        select(TaskRun)
        .where(
            TaskRun.subscription_id.in_(enabled_ids),
            TaskRun.status == "failed",
            TaskRun.retry_of_id.is_(None),
            TaskRun.finished_at >= cutoff,
        )
        .order_by(TaskRun.id.desc())
    ).all()
    for original in failed:
        if original.subscription_id in seen_subscriptions:
            continue
        seen_subscriptions.add(original.subscription_id)
        newer = db.scalar(
            select(TaskRun.id).where(
                TaskRun.subscription_id == original.subscription_id,
                TaskRun.id > original.id,
            ).limit(1)
        )
        if newer is not None:
            continue
        already_recovered = db.scalar(
            select(TaskRun.id).where(TaskRun.retry_of_id == original.id).limit(1)
        )
        if already_recovered is not None:
            continue
        active = db.scalar(
            select(TaskRun.id).where(
                TaskRun.subscription_id == original.subscription_id,
                TaskRun.status.in_(("queued", "running")),
            ).limit(1)
        )
        if active is not None:
            continue
        db.add(TaskRun(
            subscription_id=original.subscription_id,
            retry_of_id=original.id,
            origin=original.origin,
            topic=original.topic,
            request_summary=original.request_summary,
            status="queued",
            stage="accepted",
        ))
        recovered += 1
    if recovered:
        db.commit()
    return recovered


def refresh_subscription_job(subscription_id: int | None = None) -> None:
    if _scheduler is None:
        return
    now = datetime.now(timezone.utc)
    query = select(Subscription).where(
        Subscription.enabled.is_(True),
        or_(Subscription.next_run_at.is_(None), Subscription.next_run_at <= now),
    )
    if subscription_id is not None:
        query = query.where(Subscription.id == subscription_id)
    with SessionLocal() as db:
        recover_recent_failed_tasks(db, now)
        for sub in db.scalars(query).all():
            schedule_due(db, sub, now)


def start_scheduler() -> AsyncIOScheduler:
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        return _scheduler
    _scheduler = AsyncIOScheduler(timezone="Asia/Shanghai")
    _scheduler.add_job(
        process_queued_tasks,
        "interval",
        seconds=5,
        id="queue-consumer",
        max_instances=1,
        coalesce=True,
    )
    _scheduler.add_job(
        refresh_subscription_job,
        "interval",
        seconds=15,
        id="subscription-refresh",
        max_instances=1,
        coalesce=True,
    )
    refresh_subscription_job()
    _scheduler.start()
    return _scheduler


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        _scheduler.shutdown(wait=False)
    _scheduler = None

