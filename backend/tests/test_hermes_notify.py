from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.db import Base
from app.models import Subscription, TaskRun
from app.services.hermes_notify import acknowledge_notification, claim_notification, prepare_notification


def test_short_digest_keeps_each_conclusion_with_its_source():
    from app.models import Briefing, IntelligenceItem
    task = TaskRun(subscription=Subscription(name="前沿研究", notify_wechat=True))
    report = Briefing(id=707, title="日报", content="统计范围" * 500)
    items = [IntelligenceItem(title="Long title" * 20, summary="完整一句。其他细节。",
                              source="arXiv", url=f"https://example.org/{i}") for i in range(4)]
    prepare_notification(task, report, items, Settings(app_env="test", public_base_url="https://example.org"),
                         {items[0].url: ("推理加速", "测试结果仅适用于单卡。")})
    msg = task.notification_message
    assert "推理加速\n测试结果仅适用于单卡。\n发布日期未知  arXiv\nhttps://example.org/0" in msg
    assert "统计范围" not in msg and "Long title" not in msg
    assert "/3" not in msg and msg.endswith("/reports/707")


def test_notification_outbox_claim_and_acknowledge() -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        subscription = Subscription(
            name="AI热点", kind="news", keywords_json="[]", schedule="0 8 * * *",
            prompt="检索AI", enabled=True, notify_wechat=True,
        )
        db.add(subscription)
        db.flush()
        task = TaskRun(
            subscription_id=subscription.id, status="success", origin="subscription-hermes",
            notification_status="pending", notification_message="简报内容",
        )
        db.add(task)
        db.commit()

        settings = Settings(app_env="test", _env_file=None, weixin_push_enabled=True)
        claimed = claim_notification(db, settings)
        assert claimed and claimed["message"] == "简报内容"
        from datetime import datetime, timezone
        assert acknowledge_notification(db, task.id, claimed["token"], "session_not_ready")
        assert claim_notification(db, settings) is None
        updated = datetime.now(timezone.utc).timestamp()
        retry = claim_notification(db, settings, updated)
        assert retry and retry["token"] != claimed["token"]
        assert acknowledge_notification(db, task.id, retry["token"], "session_not_ready")
        assert claim_notification(db, settings, updated) is None
        claimed = claim_notification(db, settings, datetime.now(timezone.utc).timestamp())
        assert acknowledge_notification(db, claimed["taskId"], claimed["token"], "sent") is True
        db.refresh(task)
        assert task.notification_status == "sent"
        assert claim_notification(db, settings) is None
