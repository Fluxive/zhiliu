import asyncio
import json
import time
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import select, text

from app.api import jobs as jobs_api
from app.mcp_server.schemas import PublishPayload
from app.mcp_server.service import PublicationService, publication_hash
from app.models import IntelligenceItem, TaskRun
from app.services import jobs
from app.services.hermes import HermesClient
from app.services.jobs import Board, Job, JobCatalog, early_career_job, excluded_job, excluded_title
from app.services.preferences import PreferenceService
from app.services.report_service import build_report_prompt
from app.services.run_service import RunService

from app.services.jobs import parse_ashby, parse_liepin, parse_nowcoder, parse_tencent


def test_parse_liepin_preserves_public_salary_and_jd_card_fields() -> None:
    html = '''data-nick="job-detail-job-info" target="_blank" href="https://www.liepin.com/job/1985760369.shtml">
    <div class="job-title-box"><div title="AI Infra工程师" class="ellipsis-1">AI Infra工程师</div>
    <div class="job-dq-box"><span class="ellipsis-1">北京</span></div></div>
    <span class="job-salary">20-40k·14薪</span>
    <div class="job-labels-box"><span class="labels-tag">3-5年</span><span class="labels-tag">硕士</span></div>
    <span class="company-name ellipsis-1">泛界</span>'''
    item = parse_liepin(html)[0]
    assert item.salary == "20-40k·14薪"
    assert item.experience == "3-5年"
    assert item.education == "硕士"
    assert item.url.endswith("/job/1985760369.shtml")


def test_parse_tencent_uses_update_as_update_and_no_publish_date() -> None:
    payload = {"Data": {"Posts": [{
        "PostId": "123456789", "RecruitPostName": "推理工程师", "LocationName": "深圳",
        "RequireWorkYearsName": "三年以上工作经验", "LastUpdateTime": "2026年12月26日",
        "IsValid": True, "Responsibility": "推理服务",
    }]}}
    item = parse_tencent(payload)[0]
    assert item.updated == "2026-12-26"
    assert not item.published


def test_early_career_filter_excludes_experience_years() -> None:
    assert early_career_job(Job(source="x", id="1", url="https://example.com", title="算法工程师", company="x", location="北京", experience="应届"))
    assert early_career_job(Job(source="x", id="2", url="https://example.com", title="机器学习实习生", company="x", location="北京", experience="实习"))
    assert not early_career_job(Job(source="x", id="3", url="https://example.com", title="算法工程师", company="x", location="北京", experience="3-5年"))
    assert not early_career_job(Job(source="x", id="4", url="https://example.com", title="后端工程师", company="x", location="北京", experience="5年以上"))
    assert early_career_job(Job(source="x", id="5", url="https://example.com", title="算法工程师", company="x", location="北京", description="项目已运行5年"))


def test_parse_nowcoder_filters_closed_and_keeps_original_salary() -> None:
    html = '''<a href="https://www.nowcoder.com/jobs/detail/42" class="title">AI实习</a>
    <div class="salary">200-250元/天</div><div class="edu-info">本科</div>
    <script>window.__INITIAL_STATE__={"prefetchData":{"x":{"companyDetail":{"companyName":"脉脉"},
    "jobListData":{"dataR":[{"id":42,"status":0,"jobName":"AI实习","jobCity":"上海",
    "deliverBegin":0,"deliverEnd":9999999999999,"updateTime":0,
    "parseExt":{"infos":"职责","requirements":"要求"}}],"dataL":[]}}}}</script>'''
    item = parse_nowcoder(html)[0]
    assert item.salary == "200-250元/天"
    assert item.requirements == "要求"


    assert parse_nowcoder(html.replace('"status":0', '"status":2')) == []
    assert parse_nowcoder(html.replace("9999999999999", "1000")) == []
    assert parse_nowcoder(html.replace('detail/42', 'detail/43')) == []
    assert not parse_nowcoder(html.replace("200-250元/天", "薪资面议"))[0].disclosed


def test_ashby_only_displays_public_salary_and_trusted_job_links() -> None:
    ident = "a1020b6e-3e53-4462-b16e-75a1f1efa157"
    row = {
        "title": "Inference Intern", "jobUrl": f"https://jobs.ashbyhq.com/Modal/{ident}", "id": ident,
        "isListed": True, "publishedAt": "2026-01-01T20:01:00Z", "location": "Remote",
        "shouldDisplayCompensationOnJobPostings": True,
        "compensation": {"scrapeableCompensationSalarySummary": "$40 - $50", "summaryComponents": [
            {"compensationType": "Salary", "interval": "1 HOUR", "currencyCode": "USD"},
        ]},
    }
    def parse(**changes):
        return parse_ashby("Modal", {"jobs": [{**row, **changes}]})
    job = parse()[0]
    assert job.salary == "$40 - $50 USD/小时"
    assert job.published.startswith("2026-01-02T04:01:00+08:00")
    assert not parse(shouldDisplayCompensationOnJobPostings=False)[0].salary
    assert not parse(isListed=False)
    assert not parse(jobUrl="https://example.org/other")


def test_search_uses_only_selected_boards_and_shows_why_a_jd_matched(monkeypatch, client):
    catalog = JobCatalog()
    monkeypatch.setattr(jobs_api, "catalog", catalog)
    monkeypatch.setattr(jobs, "BOARDS", {"nowcoder-1": "", "liepin-ml": "", "baseten": ""})
    now = datetime.now(timezone.utc)
    rows = [
        Job("nowcoder", "42", "https://www.nowcoder.com/jobs/detail/42", "算法实习生", "公司", "西安",
            salary="300元/天", requirements="熟悉 CUDA 与 GPU 编程", updated="2026-12-25"),
        Job("nowcoder", "43", "https://www.nowcoder.com/jobs/detail/43", "GPU 实习生", "公司", "西安",
            salary="面议", updated="2026-11-09"),
    ]
    catalog.boards = {
        "nowcoder-1": Board(rows, time.monotonic(), now - timedelta(minutes=1)),
        "liepin-ml": Board([], time.monotonic(), None, True),
        "baseten": Board([Job("ashby", "a", "https://example.org", "GPU Intern", "Baseten", "Remote")],
                         time.monotonic(), now),
    }
    query = {"q": "GPU", "location": "西安", "source": "nowcoder"}
    result = client.get("/api/jobs", params=query).json()
    assert result["partialSources"] == []
    assert result["fetchedAt"] == (now - timedelta(minutes=1)).isoformat()
    assert [item["id"] for item in result["items"]] == ["43", "42"]
    assert result["items"][0]["matchExcerpt"] is None
    assert result["items"][1]["matchExcerpt"]["term"] == "GPU"
    assert "requirements" not in result["items"][1]
    assert client.get("/api/jobs", params={**query, "paid": True}).json()["items"][0]["id"] == "42"
    strict = client.get("/api/jobs", params={**query, "titleOnly": True, "paid": True}).json()
    assert strict["total"] == 0
    assert client.get("/api/jobs/nowcoder/42").json()["requirements"] == "熟悉 CUDA 与 GPU 编程"
    assert client.get("/api/jobs/nowcoder/999").status_code == 404
    assert client.get("/api/jobs", params={"source": "unknown"}).status_code == 422
    assert client.get("/api/jobs", params={"source": "liepin"}).json()["fetchedAt"] is None
    all_sources = client.get("/api/jobs", params={"q": "实习 GPU", "limit": 1, "offset": 1}).json()
    assert all_sources["total"] == 3 and len(all_sources["items"]) == 1
    assert all_sources["partialSources"] == ["猎聘"]
    assert all_sources["fetchedAt"] == now.isoformat()


@pytest.mark.asyncio
async def test_cached_job_results_refresh_in_background(monkeypatch):
    catalog = JobCatalog()
    monkeypatch.setattr(jobs, "BOARDS", {"tencent": "public-list"})
    catalog.boards = {
        "tencent": Board([Job("tencent", "1", "https://example.org/1", "推理工程师", "示例", "北京")], time.monotonic(), datetime.now(timezone.utc))
    }
    calls = 0

    async def refresh(source=""):
        nonlocal calls
        calls += 1

    monkeypatch.setattr(catalog, "refresh", refresh)
    catalog.refresh_background("tencent")
    catalog.refresh_background("tencent")
    await asyncio.sleep(0)
    assert calls == 1
    assert catalog.has_rows("tencent")


@pytest.mark.asyncio
async def test_cold_job_search_returns_while_refresh_runs(monkeypatch, client):
    catalog = JobCatalog()
    monkeypatch.setattr(jobs_api, "catalog", catalog)
    monkeypatch.setattr(jobs, "BOARDS", {"tencent": "public-list"})
    started = asyncio.Event()
    release = asyncio.Event()

    async def refresh(source=""):
        started.set()
        await release.wait()

    monkeypatch.setattr(catalog, "refresh", refresh)
    response = client.get("/api/jobs", params={"location": "北京"})
    assert response.status_code == 200
    assert response.json()["refreshing"] is True
    await started.wait()
    release.set()


def test_general_job_radar_excludes_game_planning_roles(monkeypatch, client):
    assert excluded_title("游戏策划")
    assert excluded_title("手游系统策划")
    assert excluded_title("资深数值策划")
    assert excluded_title("关卡策划")
    assert excluded_title("任务策划")
    assert excluded_title("武器策划")
    assert not excluded_title("游戏引擎开发工程师")
    assert not excluded_title("产品策划经理")
    assert excluded_job(Job("tencent", "game", "https://example.org/game", "经济安全策划", "某游戏工作室", "上海"))
    assert excluded_job(Job("tencent", "server", "https://example.org/server", "游戏服务器开发工程师", "某公司", "上海"))
    assert excluded_job(Job("tencent", "client", "https://example.org/client", "手游客户端开发", "某公司", "上海"))
    assert excluded_job(Job("tencent", "hardware", "https://example.org/hardware", "硬件工程师", "某公司", "上海"))
    assert excluded_job(Job("tencent", "fpga", "https://example.org/fpga", "FPGA 硬件研发", "某公司", "上海"))
    assert excluded_job(Job("tencent", "frontend", "https://example.org/frontend", "前端开发工程师", "某公司", "上海"))
    assert excluded_job(Job("ashby", "frontend-en", "https://example.org/frontend-en", "Frontend Engineer", "某公司", "上海"))
    assert not excluded_job(Job("tencent", "engine", "https://example.org/engine", "图形引擎开发工程师", "某科技公司", "上海"))
    assert not excluded_job(Job("tencent", "product", "https://example.org/product", "产品策划经理", "某科技公司", "上海"))
    catalog = JobCatalog()
    monkeypatch.setattr(jobs_api, "catalog", catalog)
    monkeypatch.setattr(jobs, "BOARDS", {"tencent": ""})
    now = datetime.now(timezone.utc)
    catalog.boards = {"tencent": Board([
        Job("tencent", "plan", "https://example.org/plan", "游戏策划", "示例", "上海"),
        Job("tencent", "infra", "https://example.org/infra", "AI Infra 工程师", "示例", "上海"),
    ], time.monotonic(), now)}
    result = client.get("/api/jobs", params={"q": "", "location": "上海"}).json()
    assert [item["id"] for item in result["items"]] == ["infra"]


@pytest.mark.parametrize("title", [
    "售后实习生", "售 后 实习生", "售后技术支持工程师", "电商客服专员", "客户服务代表", "客诉处理专员",
    "After-Sales Intern", "Customer Support Specialist", "Customer Service Representative",
    "《怪物猎人：旅人》-服务器开发工程师", "UE微恐轻动作项目-资深系统策划", "Game Backend Developer",
])
def test_exclude_service_roles_even_when_jd_mentions_ai(title):
    job = Job("nowcoder", "1", "https://example.org/1", title, "示例", "深圳", description="AI 产品的退货登记")
    assert excluded_job(job)


@pytest.mark.parametrize("title", [
    "分布式推理系统工程师", "AI Infra后端开发实习生", "智能客服算法实习生", "客服部研发负责人",
    "AI Agent 开发实习生（智能体系统与服务端方向）", "Software Engineer - Model Performance Systems",
    "World Model Research Intern", "软件开发工程师", "智能客服平台开发工程师",
])
def test_keep_technical_roles_with_ambiguous_terms(title):
    job = Job("ashby", "1", "https://example.org/1", title, "Modal", "深圳",
              description="设计售后任务队列和客服系统，优化 Model 并行度", requirements="有游戏开发经验加分")
    assert not excluded_job(job)


def test_job_priority_and_filtering_apply_before_pagination(monkeypatch, client):
    catalog = JobCatalog()
    monkeypatch.setattr(jobs_api, "catalog", catalog)
    monkeypatch.setattr(jobs, "BOARDS", {"nowcoder-1": ""})
    rows = [
        Job("nowcoder", str(i), f"https://example.org/{i}", title, company, city, salary="200-210元/天")
        for i, (title, company, city) in enumerate([
            ("售后实习生", "思必驰", "深圳"),
            ("招聘实习生", "A", "深圳"),
            ("算法实习生", "B", "深圳"),
            ("AI Infra后端开发实习生", "C", "北京"),
            ("AI Infra后端开发实习生", "C", "西安"),
            ("分布式训练工程师", "D", "深圳"),
        ])
    ]
    catalog.boards = {"nowcoder-1": Board(rows, time.monotonic(), datetime.now(timezone.utc))}

    def search(**params):
        return client.get("/api/jobs", params={"paid": True, **params}).json()

    first = search(limit=2)
    assert first["total"] == 5
    assert [row["id"] for row in first["items"]] == ["3", "5"]
    assert [row["id"] for row in search(offset=2)["items"]] == ["4", "2", "1"]
    assert search(q="售后实习生", titleOnly=True)["total"] == 0
    assert search(q="实习", location="深圳")["total"] == 2
    assert search(location="西安")["items"][0]["id"] == "4"
    assert search(q="招聘")["items"][0]["id"] == "1"


def test_public_research_terms_expand_and_prioritize_organizations(monkeypatch, client):
    catalog = JobCatalog()
    monkeypatch.setattr(jobs_api, "catalog", catalog)
    monkeypatch.setattr(jobs, "BOARDS", {"nowcoder-1": ""})
    rows = [
        Job("nowcoder", "a", "https://example.org/a", "算法工程师", "某民营公司", "北京", description="机器学习"),
        Job("nowcoder", "b", "https://example.org/b", "算法工程师", "中国科学院某研究所", "北京", description="机器学习"),
        Job("nowcoder", "c", "https://example.org/c", "软件研发工程师", "某航天研究院", "北京", description="AI平台"),
    ]
    catalog.boards = {"nowcoder-1": Board(rows, time.monotonic(), datetime.now(timezone.utc))}
    result = client.get("/api/jobs", params={"q": "央国企"}).json()
    assert result["total"] == 2
    assert [item["id"] for item in result["items"]] == ["b", "c"]


def test_employment_filter_separates_internships_and_fulltime(monkeypatch, client):
    catalog = JobCatalog()
    monkeypatch.setattr(jobs_api, "catalog", catalog)
    monkeypatch.setattr(jobs, "BOARDS", {"nowcoder-1": ""})
    rows = [
        Job("nowcoder", "intern", "https://example.org/intern", "AI 实习生", "A", "深圳"),
        Job("nowcoder", "campus", "https://example.org/campus", "算法工程师-27届秋招", "B", "深圳", experience="应届"),
        Job("nowcoder", "full", "https://example.org/full", "AI Infra 工程师", "C", "深圳", employment="全职"),
    ]
    catalog.boards = {"nowcoder-1": Board(rows, time.monotonic(), datetime.now(timezone.utc))}
    assert {row["id"] for row in client.get("/api/jobs", params={"employment": "intern"}).json()["items"]} == {"intern", "campus"}
    assert [row["id"] for row in client.get("/api/jobs", params={"employment": "fulltime"}).json()["items"]] == ["full"]
    assert client.get("/api/jobs", params={"employment": "invalid"}).status_code == 422


@pytest.mark.asyncio
async def test_catalog_deduplicates_refresh_and_expires_stale_rows(monkeypatch):
    # The test never uses the host proxy configuration or makes a network request.
    monkeypatch.setenv("NO_PROXY", "*")
    catalog = JobCatalog()
    monkeypatch.setattr(jobs, "BOARDS", {"tencent": "public-list", "liepin-ml": "unused"})
    calls = []

    async def load(client, url):
        calls.append(url)
        if len(calls) > 1:
            raise httpx.ReadTimeout("offline")
        return httpx.Response(200, json={"Data": {"Posts": [{
            "PostId": "2081234567890123456", "RecruitPostName": "推理", "LocationName": "北京",
            "Responsibility": "部署", "IsValid": True,
        }]}})

    monkeypatch.setattr(jobs, "_download", load)
    await asyncio.gather(catalog.refresh("tencent"), catalog.refresh("tencent"))
    assert calls == ["public-list"]
    job = next(iter(catalog.rows().values()))
    assert job.id == "2081234567890123456"
    assert job.card()["publishedAt"] is None
    partial = await catalog.detail(job)
    assert partial["partial"] and partial["description"] == "部署"
    assert await catalog.detail(job) == partial and len(calls) == 2
    catalog.boards["tencent"].checked -= jobs.TTL + 1
    await catalog.refresh("tencent")
    assert catalog.boards["tencent"].failed and catalog.rows()
    catalog.boards["tencent"].checked -= jobs.RETRY_AFTER + 1
    catalog.boards["tencent"].fetched -= timedelta(seconds=jobs.MAX_STALE + 1)
    await catalog.refresh("tencent")
    assert catalog.boards["tencent"].failed and not catalog.rows()
    assert "unused" not in calls


@pytest.mark.asyncio
async def test_job_subscription_updates_and_withdraws_salary_without_losing_saved_state(client, db_session, subscription):
    subscription.kind = "job"
    values = [
        {"company": "示例研发", "salary": "20-30K·14薪", "requirements": "掌握 Triton", "skills": ["CUDA", "CUDA"]},
        {"salary": "25-35K·14薪"},
        {},
        {"salary": None},
    ]

    class Stub:
        async def execute(self, prompt):
            raw = json.dumps({
                    "briefing": {"kind": "job", "title": "岗位", "content": "招聘进展[1]"},
                "items": [{"title": "工程师", "summary": "推理加速", "kind": "job", "source": "官网",
                           "url": "https://example.org/jobs/42", "publishedAt": None,
                           "reason": "技术匹配", "importance": 0.8, "keywords": ["算法"], "jobDetails": values.pop(0)}],
            })
            return HermesClient._parse_result("test", raw)

    for step, pay in enumerate(["20-30K·14薪", "25-35K·14薪", "25-35K·14薪", None]):
        task = TaskRun(subscription_id=subscription.id, status="queued")
        db_session.add(task)
        db_session.commit()
        await RunService(db_session, Stub()).execute_task(task.id)
        assert task.status == "success", task.error_message
        item = db_session.scalars(select(IntelligenceItem)).one()
        details = client.get(f"/api/items/{item.id}").json()["jobDetails"]
        assert details.get("salary") == pay
        assert details["company"] == "示例研发" and details["skills"] == ["CUDA"]
        assert "掌握 Triton" in build_report_prompt([item], "")
        if step == 0:
            item.is_saved = True
            db_session.commit()
        else:
            assert item.is_saved
    assert client.get("/api/items", params={"kind": "job", "q": "Triton"}).json()["total"] == 1
    assert client.get("/api/search", params={"q": "Triton", "kind": "job"}).json()["itemTotal"] == 1


def test_mcp_job_recovery_keeps_public_details(client, db_session):
    PreferenceService(db_session).save(scope="source", effect="avoid", value="Example", kind="job")
    details = {"company": "示例", "salary": "200元/天", "employmentType": "实习", "education": "本科"}
    payload = PublishPayload.model_validate({
        "idempotencyKey": "job-restore-test", "traceId": "trace-job-restore", "topic": "实习",
        "kind": "job", "requestSummary": "招聘信息",
        "items": [{"title": "AI 实习", "summary": "算法", "url": "https://example.org/jobs/1",
                   "source": "Example", "importance": 0.8, "jobDetails": details}],
    })
    assert PublicationService(db_session).publish(payload).filtered_count == 1
    record = client.get("/api/quality", params={"action": "filtered"}).json()["items"][0]
    restored = client.post(f"/api/quality/{record['id']}/restore").json()
    assert client.get(f"/api/items/{restored['itemId']}").json()["jobDetails"] == details


def test_global_search_adds_only_new_job_matches_with_fts(client, db_session, seeded_item):
    seeded_item.kind = "job"
    seeded_item.job_details_json = json.dumps({"requirements": "Triton", "company": "Example"})
    db_session.commit()
    db_session.execute(text("CREATE VIRTUAL TABLE intelligence_items_fts USING fts5(title)"))
    db_session.execute(text("CREATE VIRTUAL TABLE briefings_fts USING fts5(title)"))
    db_session.execute(text("INSERT INTO intelligence_items_fts(rowid,title) VALUES (:id,'Example')"),
                       {"id": seeded_item.id})
    from app.services.search import SearchService
    search = SearchService(db_session)
    for term in ("Triton", "Example"):
        found = search._search_fts(term, f'"{term}"', kind=None, limit=10, days=None)
        assert found.item_total == 1
        assert [row.result_id for row in found.items] == [seeded_item.id]
    assert client.get("/api/items", params={"kind": "job", "q": "company"}).json()["total"] == 0
    assert client.get("/api/search", params={"q": "Triton", "kind": "paper"}).json()["itemTotal"] == 0


def test_job_publication_hash_distinguishes_missing_and_withdrawn_salary():
    def fingerprint(details):
        return publication_hash(PublishPayload.model_validate({
            "idempotencyKey": "job-explicit-null", "traceId": "trace-job-null", "topic": "实习",
            "kind": "job", "requestSummary": "招聘信息",
            "items": [{"title": "AI 实习", "summary": "算法", "url": "https://example.org/jobs/1",
                       "source": "Example", "importance": 0.8, "jobDetails": details}],
        }))
    assert fingerprint({}) != fingerprint({"salary": None})
