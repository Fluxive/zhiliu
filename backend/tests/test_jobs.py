from datetime import datetime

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

