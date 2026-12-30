from datetime import datetime, timezone

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Briefing, HermesPublication, IntelligenceItem, ItemChange, PublicationItem, TaskRun
from app.services.hermes import HermesBriefing, HermesItem, HermesResult
from app.services.hermes import HermesUnavailable
from app.services.run_service import RunService, item_fingerprint
from app.services.trendradar import with_sources


class FakeHermesClient:
    async def execute(self, prompt: str) -> HermesResult:
        assert "检索" in prompt
        return HermesResult(
            run_id="run_demo",
            briefing=HermesBriefing(
                title="AI日报",
                kind="news",
                content="今日Agent工具调用引人关注[1]。",
                period_start=datetime(2026, 8, 1, tzinfo=timezone.utc),
                period_end=datetime(2026, 8, 2, tzinfo=timezone.utc),
            ),
            items=[
                HermesItem(
                    kind="news",
                    title="Agent框架发布新版本",
                    summary="工具调用可靠性提升。",
                    url="https://example.com/new-agent",
                    source="Example Research",
                    published_at=datetime(2026, 8, 1, tzinfo=timezone.utc),
                    keywords=["Agent"],
                    reason="值得持续跟踪",
                    importance=0.88,
                )
            ],
            raw_output="raw-json",
        )


@pytest.mark.asyncio
async def test_run_service_persists_result_and_completes_task(
    db_session: Session,
    subscription,
) -> None:
    task = TaskRun(subscription_id=subscription.id, status="queued")
    db_session.add(task)
    db_session.commit()

    await RunService(db_session, FakeHermesClient()).execute_task(task.id)
    db_session.refresh(task)

    assert task.status == "success"
    assert task.hermes_run_id == "run_demo"
    assert db_session.scalar(select(func.count()).select_from(IntelligenceItem)) == 1
    assert db_session.scalar(select(func.count()).select_from(Briefing)) == 1
    briefing = db_session.scalar(select(Briefing))
    assert briefing.citation_status == "valid"
    publication = db_session.scalar(select(HermesPublication))
    link = db_session.scalar(select(PublicationItem))
    assert publication.origin == "subscription-hermes"
    assert publication.trace_id == f"task-run:{task.id}"
    assert publication.hermes_run_id == "run_demo"
    assert publication.task_run_id == task.id
    assert publication.briefing_id is not None
    assert link.publication_id == publication.id
    assert link.was_inserted is True


@pytest.mark.asyncio
async def test_run_service_updates_source_content_without_overwriting_user_state(
    db_session: Session,
    subscription,
) -> None:
    existing = IntelligenceItem(
        subscription_id=subscription.id,
        kind="news",
        title="Agent框架发布新版本",
        summary="old",
        url="https://example.com/new-agent",
        source="Example Research",
        keywords_json="[]",
        reason="old",
        importance=0.5,
        fingerprint=item_fingerprint("Agent框架发布新版本", "https://example.com/new-agent"),
        is_saved=True,
    )
    task = TaskRun(subscription_id=subscription.id, status="queued")
    db_session.add_all([existing, task])
    db_session.commit()

    await RunService(db_session, FakeHermesClient()).execute_task(task.id)
    db_session.refresh(existing)

    assert db_session.scalar(select(func.count()).select_from(IntelligenceItem)) == 1
    assert existing.is_saved is True
    assert existing.summary == "工具调用可靠性提升。"
    publication = db_session.scalar(select(HermesPublication))
    link = db_session.scalar(select(PublicationItem))
    assert publication.item_count == 0
    assert publication.skipped_count == 1
    assert link.item_id == existing.id
    assert link.was_inserted is False


@pytest.mark.asyncio
async def test_run_service_reuses_merge_target_instead_of_audit_source(
    db_session: Session,
    subscription,
) -> None:
    source = IntelligenceItem(
        subscription_id=subscription.id,
        kind="news",
        title="Agent框架发布新版本",
        summary="旧记录",
        url="https://example.com/new-agent",
        source="Example Research",
        keywords_json="[]",
        fingerprint=item_fingerprint("Agent框架发布新版本", "https://example.com/new-agent"),
        is_invalid=True,
    )
    target = IntelligenceItem(
        subscription_id=subscription.id,
        kind="news",
        title="Agent框架正式版本",
        summary="保留记录",
        url="https://example.com/canonical-agent",
        source="Example Research",
        keywords_json="[]",
        fingerprint=item_fingerprint("Agent框架正式版本", "https://example.com/canonical-agent"),
    )
    db_session.add_all([source, target])
    db_session.flush()
    source.merged_into_id = target.id
    task = TaskRun(subscription_id=subscription.id, status="queued")
    db_session.add(task)
    db_session.commit()

    await RunService(db_session, FakeHermesClient()).execute_task(task.id)

    link = db_session.scalar(select(PublicationItem))
    assert link.item_id == target.id


class FlakyHermesClient:
    async def execute(self, prompt: str) -> HermesResult:
        raise HermesUnavailable("临时不可用")


class MissingBriefingCitationClient:
    async def execute(self, prompt: str) -> HermesResult:
        return HermesResult(
            run_id="run-missing-citation",
            briefing=HermesBriefing(title="缺少来源引用", kind="news", content="正文没有编号。"),
            items=[
                HermesItem(
                    kind="news", title="一条情报", summary="摘要", url="https://example.com/missing-citation",
                    source="Example", published_at=datetime(2026, 8, 2, tzinfo=timezone.utc),
                    keywords=["AI"], reason="相关", importance=0.8,
                ),
            ],
            raw_output="{}",
        )


@pytest.mark.asyncio
async def test_run_service_requeues_transient_failure_before_final_failure(db_session: Session, subscription) -> None:
    task = TaskRun(subscription_id=subscription.id, status="queued")
    db_session.add(task)
    db_session.commit()
    await RunService(db_session, FlakyHermesClient()).execute_task(task.id)
    db_session.refresh(task)
    assert task.status == "queued"
    assert task.retry_count == 1
    assert task.finished_at is None
    assert db_session.scalar(select(func.count()).select_from(ItemChange)) == 0


@pytest.mark.asyncio
async def test_run_service_rejects_briefing_without_source_citation(db_session: Session, subscription) -> None:
    task = TaskRun(subscription_id=subscription.id, status="queued")
    db_session.add(task)
    db_session.commit()

    await RunService(db_session, MissingBriefingCitationClient()).execute_task(task.id)
    db_session.refresh(task)

    assert task.status == "queued"
    assert "缺少来源引用" in task.error_message
    assert db_session.scalar(select(func.count()).select_from(Briefing)) == 0


class NaiveExistingItemHermesClient:
    async def execute(self, prompt: str) -> HermesResult:
        return HermesResult(
            run_id="run-naive-existing",
                briefing=HermesBriefing(title="每日简报", kind="news", content="内容[1]"),
            items=[
                HermesItem(
                    kind="news", title="新条目", summary="新内容", url="https://example.com/new",
                    source="Example", published_at=datetime(2026, 8, 2, tzinfo=timezone.utc),
                    keywords=["AI"], reason="相关", importance=0.8,
                ),
            ],
            raw_output="{}",
        )


@pytest.mark.asyncio
async def test_run_service_normalizes_sqlite_naive_published_dates(db_session: Session, subscription) -> None:
    existing = IntelligenceItem(
        subscription_id=subscription.id, kind="news", title="旧条目", summary="旧内容",
        url="https://example.com/old", source="Example", published_at=datetime(2026, 8, 1),
        keywords_json="[]", fingerprint=item_fingerprint("旧条目", "https://example.com/old"),
    )
    new_item = NaiveExistingItemHermesClient()
    task = TaskRun(subscription_id=subscription.id, status="queued")
    db_session.add_all([existing, task]); db_session.commit()
    await RunService(db_session, new_item).execute_task(task.id)
    db_session.refresh(task)
    assert task.status == "success"
    briefing = db_session.scalar(select(Briefing))
    assert briefing.period_start is not None and briefing.period_end is not None


class UnexpectedFailureHermesClient:
    async def execute(self, prompt: str) -> HermesResult:
        raise RuntimeError("temporary database race")


@pytest.mark.asyncio
async def test_run_service_requeues_unexpected_failure(db_session: Session, subscription) -> None:
    task = TaskRun(subscription_id=subscription.id, status="queued")
    db_session.add(task); db_session.commit()
    await RunService(db_session, UnexpectedFailureHermesClient()).execute_task(task.id)
    db_session.refresh(task)
    assert task.status == "queued"
    assert task.retry_count == 1


def test_trendradar_replaces_legacy_ten_item_cap(subscription) -> None:
    subscription.prompt = "每天最多整理10条，少于10条时允许减少。"
    prompt = with_sources(subscription, path="Z:/missing-trendradar.json")
    assert "最多整理30条" in prompt
    assert "少于30条" in prompt
    assert "最多整理10条" not in prompt

