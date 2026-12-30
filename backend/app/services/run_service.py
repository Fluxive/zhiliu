import hashlib
import inspect
import json
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit, urlunsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.schemas import job_fields
from app.models import Briefing, HermesPublication, IntelligenceItem, ItemChange, PublicationItem, TaskRun
from app.services.change_detection import ChangeInput, apply_snapshot, content_snapshot, incoming_snapshot, meaningful_change, record_automatic_revision, record_change
from app.services.citations import validate_citations
from app.services.hermes import HermesClient, HermesInvalidOutput, HermesTimeout, HermesUnavailable
from app.core.config import Settings, get_settings
from app.services.hermes_notify import prepare_notification
from app.services.trendradar import with_sources
from app.services.quality import record_quality_decisions
from app.services.topics import link_item_topics
from app.services.personalization import recalculate


def normalize_url(value: str) -> str:
    parsed = urlsplit(value.strip())
    if parsed.scheme.casefold() not in {"http", "https"} or not parsed.hostname:
        raise ValueError("来源链接必须是有效的HTTP(S)地址")
    if parsed.username or parsed.password:
        raise ValueError("来源链接不能包含账号信息")
    path = parsed.path.rstrip("/") or "/"
    return urlunsplit((parsed.scheme.lower(), parsed.netloc.lower(), path, parsed.query, ""))


def item_fingerprint(title: str, url: str) -> str:
    normalized_title = " ".join(title.casefold().split())
    normalized_url = normalize_url(url).rstrip("/")
    return hashlib.sha256(f"{normalized_title}\n{normalized_url}".encode()).hexdigest()


def as_utc(value: datetime | None) -> datetime | None:
    """Normalize SQLite's timezone-stripped datetimes before comparisons."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def canonical_item(db: Session, item: IntelligenceItem) -> IntelligenceItem:
    """Follow a soft-merge chain so every future citation reaches the retained item."""
    seen = {item.id}
    current = item
    while current.merged_into_id is not None:
        if current.merged_into_id in seen:
            raise RuntimeError("情报合并关系存在循环")
        seen.add(current.merged_into_id)
        target = db.get(IntelligenceItem, current.merged_into_id)
        if target is None:
            raise RuntimeError("情报合并目标不存在")
        current = target
    return current


class RunService:
    def __init__(self, db: Session, hermes_client: HermesClient, *, settings: Settings | None = None) -> None:
        self.db = db
        self.hermes_client = hermes_client
        self.settings = settings or get_settings()

    async def execute_task(self, task_id: int) -> None:
        task = self.db.get(TaskRun, task_id)
        if task is None:
            raise ValueError(f"TaskRun {task_id} does not exist")

        task.status = "running"
        task.stage = "searching"
        task.heartbeat_at = datetime.now(timezone.utc)
        task.origin = "subscription-hermes"
        task.topic = task.topic or task.subscription.name
        task.request_summary = task.request_summary or task.subscription.prompt[:1000]
        task.error_message = None
        task.notification_error = None
        task.notification_sent_at = None
        task.notification_status = "not_requested"
        task.hermes_run_id = None
        self.db.commit()
        started = time.perf_counter()

        retrying = False
        try:
            async def heartbeat() -> None:
                task.heartbeat_at = datetime.now(timezone.utc)
                self.db.commit()

            prompt = with_sources(task.subscription)
            if "heartbeat" in inspect.signature(self.hermes_client.execute).parameters:
                result = await self.hermes_client.execute(prompt, heartbeat=heartbeat)
            else:
                result = await self.hermes_client.execute(prompt)
            task.hermes_run_id = result.run_id
            task.raw_output = result.raw_output
            task.stage = "publishing"
            self.db.commit()

            resolved_items: list[tuple[IntelligenceItem, bool]] = []
            change_events: list[ItemChange] = []
            seen_item_ids: set[int] = set()
            short_copy = {}
            for item in result.items:
                # A model may invent a publication date or return a future date
                # when the source did not expose one. Such dates must not define
                # the report window or appear as confirmed chronology.
                if item.published_at is not None:
                    published_at = item.published_at
                    if published_at.tzinfo is None:
                        published_at = published_at.replace(tzinfo=timezone.utc)
                    if published_at > datetime.now(timezone.utc) + timedelta(days=1):
                        item.published_at = None
                fingerprint = item_fingerprint(item.title, item.url)
                existing = self.db.scalar(
                    select(IntelligenceItem).where(IntelligenceItem.fingerprint == fingerprint)
                )
                normalized_url = normalize_url(item.url)
                short_copy[normalized_url] = (getattr(item, "wechat_headline", None), getattr(item, "wechat_takeaway", None))
                if existing is None:
                    existing = self.db.scalar(select(IntelligenceItem).where(IntelligenceItem.url == normalized_url, IntelligenceItem.merged_into_id.is_(None)).order_by(IntelligenceItem.id.desc()))
                if existing is not None:
                    matched = existing
                    existing = canonical_item(self.db, existing)
                    before = content_snapshot(existing)
                    after = incoming_snapshot(item, kind=item.kind, url=normalized_url, previous=before)
                    changed = meaningful_change(before, after)
                    if changed:
                        apply_snapshot(existing, after, fingerprint if matched.id == existing.id else existing.fingerprint)
                        record_automatic_revision(self.db, existing, before, after)
                        link_item_topics(self.db, existing)
                    change_events.append(record_change(self.db, existing, ChangeInput("important_update" if changed else "duplicate_message", existing.id, "同一来源内容发生变化" if changed else "本轮结果与已有情报一致", (normalized_url,)), idempotency_key=f"task:{task.id}:item:{len(change_events)}", task_run_id=task.id, before=before, after=after))
                    if existing.id not in seen_item_ids:
                        resolved_items.append((existing, False))
                        seen_item_ids.add(existing.id)
                    continue
                record = IntelligenceItem(
                    subscription_id=task.subscription_id,
                    kind=item.kind,
                    title=item.title,
                    summary=item.summary,
                    url=normalize_url(item.url),
                    source=item.source,
                    published_at=item.published_at,
                    keywords_json=json.dumps(item.keywords, ensure_ascii=False),
                    job_details_json=json.dumps(job_fields(item, item.kind), ensure_ascii=False),
                    reason=item.reason,
                    importance=max(0, min(item.importance, 1)),
                    fingerprint=fingerprint,
                )
                self.db.add(record)
                self.db.flush()
                link_item_topics(self.db, record)
                change_events.append(record_change(self.db, record, ChangeInput("first_appearance", None, "首次收录该来源", (record.url,)), idempotency_key=f"task:{task.id}:item:{len(change_events)}", task_run_id=task.id))
                resolved_items.append((record, True))
                seen_item_ids.add(record.id)

            # SQLite returns DateTime(timezone=True) values without tzinfo. A
            # Hermes response may contain an aware datetime, so normalize both
            # sides before min/max to keep one failed run from blocking a day.
            published_dates = [as_utc(item.published_at) for item, _ in resolved_items if item.published_at]
            briefing = Briefing(
                subscription_id=task.subscription_id,
                title=result.briefing.title,
                kind=result.briefing.kind,
                content=result.briefing.content,
                item_count=len(resolved_items),
                # Never trust a model-generated coverage window. Derive it from
                # the timestamps attached to the persisted source items.
                period_start=min(published_dates) if published_dates else None,
                period_end=max(published_dates) if published_dates else None,
            )
            try:
                citation_status, citation_warnings = validate_citations(result.briefing.content, len(resolved_items))
            except ValueError as exc:
                raise HermesInvalidOutput(str(exc)) from exc
            if citation_warnings:
                raise HermesInvalidOutput("订阅简报缺少来源引用，拒绝入库：" + "、".join(citation_warnings))
            briefing.citation_status = citation_status
            briefing.citation_warnings_json = json.dumps(citation_warnings, ensure_ascii=False)
            self.db.add(briefing)
            self.db.flush()

            inserted = sum(was_inserted for _, was_inserted in resolved_items)
            trace_id = f"task-run:{task.id}"
            publication = HermesPublication(
                idempotency_key=trace_id,
                payload_hash=hashlib.sha256(trace_id.encode()).hexdigest(),
                subscription_id=task.subscription_id,
                briefing_id=briefing.id,
                trace_id=trace_id,
                hermes_run_id=result.run_id,
                task_run_id=task.id,
                item_count=inserted,
                skipped_count=len(resolved_items) - inserted,
                topic=task.subscription.name,
                request_summary=task.subscription.prompt[:1000],
                origin="subscription-hermes",
            )
            self.db.add(publication)
            self.db.flush()
            for event in change_events:
                event.publication_id = publication.id
            self.db.add_all(
                PublicationItem(
                    publication_id=publication.id,
                    item_id=item.id,
                    ordinal=ordinal,
                    was_inserted=was_inserted,
                )
                for ordinal, (item, was_inserted) in enumerate(resolved_items)
            )
            record_quality_decisions(self.db, publication, result.items, resolved_items)
            recalculate(self.db, [item.id for item, _ in resolved_items])
            task.subscription.last_run_at = datetime.now(timezone.utc)
            task.status = "success"
            task.stage = "completed"
            task.heartbeat_at = datetime.now(timezone.utc)
            task.result_summary = (
                f"新增{inserted}条情报，更新{sum(event.change_type == 'important_update' for event in change_events)}条，复用{sum(event.change_type == 'duplicate_message' for event in change_events)}条，"
                f"生成报告《{briefing.title}》"
            )
            prepare_notification(task, briefing, [item for item, _ in resolved_items], self.settings, short_copy)
        except (HermesUnavailable, HermesTimeout, HermesInvalidOutput) as exc:
            self.db.rollback()
            task = self.db.get(TaskRun, task_id)
            if task is None:
                raise
            if task.retry_count < 2:
                task.retry_count += 1
                task.status = "queued"
                task.stage = "accepted"
                task.heartbeat_at = None
                task.error_message = f"第{task.retry_count}次尝试失败，将自动重试：{str(exc)[:1800]}"
                task.finished_at = None
                task.duration_ms = None
                task.notification_status = "not_requested"
                retrying = True
            else:
                task.status = "failed"
                task.stage = "failed"
                task.heartbeat_at = datetime.now(timezone.utc)
                task.error_message = str(exc)[:2000]
                task.notification_status = "not_requested"
        except Exception as exc:
            self.db.rollback()
            task = self.db.get(TaskRun, task_id)
            if task is None:
                raise
            # Treat unexpected persistence/normalization failures like other
            # transient task failures. Two bounded retries prevent a bad
            # payload from consuming the queue forever while recovering from
            # SQLite and timezone edge cases automatically.
            if task.retry_count < 2:
                task.retry_count += 1
                task.status = "queued"
                task.stage = "accepted"
                task.heartbeat_at = None
                task.error_message = f"第{task.retry_count}次尝试失败，将自动重试：{str(exc)[:1800]}"
                task.finished_at = None
                task.duration_ms = None
                task.notification_status = "not_requested"
                retrying = True
            else:
                task.status = "failed"
                task.stage = "failed"
                task.heartbeat_at = datetime.now(timezone.utc)
                task.error_message = str(exc)[:2000]
                task.notification_status = "not_requested"
        finally:
            if not retrying:
                task.finished_at = datetime.now(timezone.utc)
                task.duration_ms = int((time.perf_counter() - started) * 1000)
            self.db.commit()
