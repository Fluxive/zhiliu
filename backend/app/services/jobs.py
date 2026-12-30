"""Read-only, bounded search across public job boards. Never fetch a user-supplied URL."""

import asyncio
import json
import logging
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from html import unescape
from itertools import zip_longest
from typing import Any
from zoneinfo import ZoneInfo

import httpx

logger = logging.getLogger(__name__)

TENCENT = "https://careers.tencent.com/tencentcareer/api/post"
LIEPIN = "https://www.liepin.com"
BOARDS = {
    "liepin-infra": f"{LIEPIN}/zpfbsxlgcs5l9s/",
    "liepin-intern": f"{LIEPIN}/zprcsxsx1a1/",
    "liepin-ml": f"{LIEPIN}/zpjqxx/",
    "liepin-web": f"{LIEPIN}/zpqianduankaifa/",
    "liepin-java": f"{LIEPIN}/zpJava/",
    **{f"nowcoder-{profile}": f"https://www.nowcoder.com/jobs/hr/{profile}"
       for profile in ("21858", "91943", "102528", "116470", "55269")},
    "tencent": f"{TENCENT}/Query?keyword=&pageIndex=1&pageSize=2000&language=zh-cn",
    **{board: f"https://api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true"
       for board in ("baseten", "Modal", "cyvl")},
}
PLATFORMS = {"nowcoder": "牛客", "liepin": "猎聘", "tencent": "腾讯招聘", "ashby": "Ashby"}
TTL = 30 * 60
MAX_STALE = 6 * 3600
RETRY_AFTER = 5 * 60
LOCAL_TIME = ZoneInfo("Asia/Shanghai")

# Keep ambiguous words like "系统", "任务" and "Mod" out of general JD matching.
GAME_PLANNING = re.compile(
    r"(?:关卡|战斗|数值|玩法|任务|主|叙事|武器|氛围|NPC|系统|商业化)(?:策划|企划)"
    r"|(?:游戏|手游|端游|页游|棋牌|卡牌|开放世界|射击).*(?:策划|企划)"
    r"|(?:策划|企划).*(?:游戏|手游|端游|页游|棋牌|卡牌|开放世界|射击)", re.I,
)
GAME_CONTEXT = re.compile(
    r"游戏|手游|端游|页游|棋牌|卡牌|开放世界|大世界|射击|搜打撤|关卡|战斗|玩法|武器|NPC|王者荣耀|三角洲行动|"
    r"地下城与勇士|天美|和平精英|金铲铲之战|魔方工作室|UE[45]|UE微恐|Unreal Engine|PUBG|"
    r"(?<![a-z])(?:games?|gameplay|gaming)(?![a-z])", re.I,
)
GAME_ROLE = re.compile(
    r"策划|企划|开发|研发|工程|程序|主程|客户端|服务器|服务端|引擎|技术美术|动画|美术|原画|建模|渲染|图形|音频|测试|运维|架构"
    r"|\b(?:developer|engineer|designer|programmer)\b", re.I,
)
HARDWARE_ROLE = re.compile(
    r"硬件|嵌入式|电子工程|消费电子|电路|芯片(?:设计|验证|架构|研发|工程师)|FPGA|PCB|射频|结构工程师|\bhardware engineer", re.I,
)
SERVICE_ROLE = re.compile(
    r"售\s*后|客\s*服|客户服务|客户支持|客诉|热线专员|呼叫中心|(?:电话|接听|热线)坐席"
    r"|\b(?:after[- ]?sales?|customer (?:support|service|care)|call cent(?:er|re))\b", re.I,
)
INTERN_ROLE = re.compile(
    r"实习|实习生|应届|校招|校园招聘|intern(?:ship)?|graduate program|new grad|campus",
    re.I,
)
EXPERIENCE_REQUIRED = re.compile(
    r"(?:[1-9]|1\d)\s*(?:年|years?)|(?:1|2|3|4|5|6|7|8|9|10)\s*[-至到]\s*(?:2|3|4|5|6|7|8|9|1\d)\s*年|[一二三四五六七八九十]+年以上|[一二三四五六七八九十]+年",
    re.I,
)
FRONTEND_ROLE = re.compile(
    r"前端|前台开发|网页开发|Web开发|UI工程|前端架构|\bfront[- ]?end(?: engineer| developer)?\b",
    re.I,
)
# A person building a customer service bot is still an engineering candidate.
SOFTWARE_ROLE = re.compile(
    r"算法|研发|软件开发|后端|后台开发|前端|全栈|系统开发|平台开发|模型训练|机器学习|自然语言处理|NLP"
    r"|\b(?:software|machine learning|backend|frontend|full[- ]?stack) engineer", re.I,
)
INFRA_ROLE = re.compile(
    r"AI\s*(?:infra|基础设施)|推理(?:加速|优化|平台|部署|系统|引擎|服务)|训推|分布式(?:推理|训练|系统)|"
    r"机器学习系统|算子优化|KV\s*cache|CUDA|GPU\s*(?:kernel|计算|性能)|"
    r"\b(?:inference|training infrastructure|model performance|distributed systems)\b", re.I,
)
PUBLIC_RESEARCH_CONTEXT = re.compile(
    r"央企|国企|国资|军工|军队|军事科学院|中国科学院|中科院|研究所|研究院|科研院所|兵器|航天|航空|船舶|电子科技|航空工业|航天科技|航天科工|中国兵器|中国船舶|中电科|核工业|电科院",
    re.I,
)
ENGINEERING_ROLE = re.compile(
    r"开发|研发|算法|研究员|研究实习|工程师|架构师|科学家|技术负责人|训推优化|"
    r"\b(?:engineer(?:ing)?|developer|research(?:er)?|scientist|architect|SRE)\b", re.I,
)


def excluded_title(title: str) -> bool:
    """Match planning titles that can identify a game even without a JD."""
    return bool(GAME_PLANNING.search(title))


def excluded_job(job: "Job") -> bool:
    title = job.title
    if FRONTEND_ROLE.search(title):
        return True
    if SERVICE_ROLE.search(title) and not SOFTWARE_ROLE.search(title):
        return True
    if HARDWARE_ROLE.search(title) or GAME_CONTEXT.search(title) or excluded_title(title):
        return True
    if not GAME_ROLE.search(title):
        return False
    # Responsibilities identify the actual work. Optional experience alone does not.
    if re.search(r"《[^》]+》.*(?:策划|主程|开发|客户端|服务器|服务端)", title):
        return True
    return bool(GAME_CONTEXT.search(job.company) or GAME_CONTEXT.search(job.description[:1000]))


def employment_kind(job: "Job") -> str:
    context = " ".join((job.title, job.employment, job.experience, job.education)).casefold()
    return "intern" if INTERN_ROLE.search(context) else "fulltime"


def early_career_job(job: "Job") -> bool:
    """Exclude listings that explicitly require prior years of experience."""
    context = " ".join((job.title, job.experience, job.education, job.description[:1200], job.requirements[:1200]))
    return not bool(EXPERIENCE_REQUIRED.search(context))


def _role_priority(title: str) -> int:
    if ENGINEERING_ROLE.search(title) or SOFTWARE_ROLE.search(title):
        return 2 if INFRA_ROLE.search(title) else 1
    return 0


def _organization_priority(job: "Job") -> int:
    context = " ".join((job.title, job.company, job.description[:500])).casefold()
    return 2 if PUBLIC_RESEARCH_CONTEXT.search(context) else 0


def platform_for(name: str) -> str:
    key = name.partition("-")[0]
    return key if key in PLATFORMS else "ashby"


def _millis(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if number > 0 else None


# English boards use English role names even when the query is in Chinese.
TERMS = {
    "实习": ("intern", "internship"), "实习生": ("实习", "intern", "internship"),
    "推理": ("inference",), "算法": ("algorithm",), "人工智能": ("ai",),
    "机器学习": ("machine learning",), "大模型": ("llm", "large language model"),
    "前端": ("frontend", "front-end"), "后端": ("backend", "back-end"),
    "全职": ("fulltime", "full-time"), "远程": ("remote",),
    "央国企": ("央企", "国企", "国资", "军工", "研究所", "研究院", "科学院", "中科院"),
    "军工": ("军工", "兵器", "航天", "航空", "船舶", "电子科技", "研究所", "研究院"),
    "科研院所": ("科研院所", "研究所", "研究院", "科学院", "中科院", "军事科学院"),
}


def _matcher(term: str) -> re.Pattern:
    alternatives = [term, *TERMS.get(term, ())]
    # "AI" and "intern" should not match "maintain" and "internal".
    return re.compile("|".join(
        rf"(?<![a-z]){re.escape(word)}(?![a-z])" if word in {"ai", "intern", "internship", "ml"}
        else re.escape(word) for word in alternatives
    ))


def _text(value: Any, limit: int = 300) -> str:
    return value.strip()[:limit] if isinstance(value, str) else ""


def _match(pattern: str, html: str) -> str:
    found = re.search(pattern, html, flags=re.S)
    return unescape(found[1]).strip() if found else ""


def _date(value: Any) -> str:
    text = _text(value)
    try:
        if "年" in text:
            return datetime.strptime(text, "%Y年%m月%d日").date().isoformat()
        value = datetime.fromisoformat(text)
        return (value.astimezone(LOCAL_TIME) if value.tzinfo else value).isoformat()
    except ValueError:
        return ""


@dataclass(frozen=True)
class Job:
    source: str
    id: str
    url: str
    title: str
    company: str
    location: str
    salary: str = ""
    experience: str = ""
    education: str = ""
    employment: str = ""
    published: str = ""
    updated: str = ""
    description: str = ""
    requirements: str = ""

    @property
    def disclosed(self) -> bool:
        return bool(re.search(r"\d", self.salary)) and not re.search("面议|保密|未公开", self.salary)

    def card(self) -> dict:
        return {
            "source": self.source, "id": self.id, "url": self.url, "title": self.title,
            "company": self.company, "location": self.location, "salary": self.salary or None,
            "experience": self.experience, "education": self.education, "employmentType": self.employment,
            "publishedAt": self.published or None, "updatedAt": self.updated or None,
        }


def _excerpt(job: Job, terms: list[re.Pattern]) -> dict[str, str] | None:
    """Show the first matched JD term that is not already visible in the result."""
    if not terms:
        return None
    visible = " ".join((job.title, job.company, job.location, job.experience, job.education, job.employment)).casefold()
    text = " ".join(f"{job.requirements} {job.description}".split())
    for term in terms:
        if term.search(visible):
            continue
        match = re.search(term.pattern, text, re.I)
        if match:
            start, end = match.span()
            return {
                "before": ("…" if start > 36 else "") + text[max(0, start - 36):start],
                "term": match.group(),
                "after": text[end:end + 52] + ("…" if end + 52 < len(text) else ""),
            }
    return None


def parse_liepin(html: str) -> list[Job]:
    jobs = []
    for part in html.split('data-nick="job-detail-job-info"')[1:]:
        card = part[:6000]
        target = _match(r'^[^>]*\bhref="https://www\.liepin\.com/((?:job|a)/\d{4,20})\.shtml"', card)
        title = _match(r'<div\s+title="([^"]+)"\s+class="ellipsis-1"', card)
        if not target or not title:
            continue
        labels = re.findall(r'<span class="labels-tag"\s*>([^<]+)</span>', card)
        jobs.append(Job(
            "liepin", target.replace("/", "-"), f"{LIEPIN}/{target}.shtml", title,
            _match(r'class="company-name ellipsis-1"[^>]*>\s*([^<]+)<', card),
            _match(r'<span class="ellipsis-1"[^>]*>([^<]+)</span>', card),
            salary=_match(r'class="job-salary"[^>]*>([^<]+)<', card),
            experience=next((s.strip() for s in labels if re.search("年|经验|应届|在校", s)), ""),
            education=next((s.strip() for s in labels if re.search("学历|高中|专科|大专|本科|硕士|博士|中专", s)), ""),
        ))
    return jobs


def parse_nowcoder(html: str) -> list[Job]:
    # Only use data tied to visible job links. Internal min/max fields can be placeholders.
    _, marker, raw = html.partition("window.__INITIAL_STATE__=")
    if not marker:
        return []
    payload, _ = json.JSONDecoder().raw_decode(raw.lstrip())
    listings = {}
    for match in re.finditer(r'href="https://www\.nowcoder\.com/jobs/detail/(\d+)"', html):
        card = html[match.end():match.end() + 1800].split('href="', 1)[0]
        listings[match[1]] = (
            _match(r'class="salary[^"]*"[^>]*>([^<]*)<', card),
            _match(r'class="edu-info"[^>]*>([^<]*)<', card),
        )
    now_ms = time.time() * 1000
    jobs = []
    for group in payload["prefetchData"].values():
        rows = group.get("jobListData") or {}
        company = _text((group.get("companyDetail") or {}).get("companyName"))
        for row in (rows.get("dataR") or []) + (rows.get("dataL") or []):
            ident = str(row.get("id"))
            title = _text(row.get("jobName"))
            if not title or ident not in listings or str(row.get("status")) != "0":
                continue
            begin, end = _millis(row.get("deliverBegin")), _millis(row.get("deliverEnd"))
            if (end and end < now_ms) or (begin and begin > now_ms):
                continue
            salary, education = listings[ident]
            extra = row.get("parseExt") or {}
            updated = _millis(row.get("updateTime"))
            jobs.append(Job(
                "nowcoder", ident, f"https://www.nowcoder.com/jobs/detail/{ident}", title, company,
                _text(row.get("jobCity")), salary=salary, education=education,
                description=_text(extra.get("infos"), 20000), requirements=_text(extra.get("requirements"), 20000),
                updated=datetime.fromtimestamp(updated / 1000, LOCAL_TIME).isoformat()
                if updated and updated <= now_ms else "",
            ))
    return jobs


def parse_tencent(payload: dict) -> list[Job]:
    jobs = []
    for row in payload["Data"]["Posts"]:
        post = str(row.get("PostId", ""))
        title = _text(row.get("RecruitPostName"))
        if not title or not re.fullmatch(r"\d{1,24}", post) or not row.get("IsValid", True):
            continue
        jobs.append(Job(
            "tencent", post, f"https://careers.tencent.com/jobdesc.html?postId={post}",
            title, "腾讯", _text(row.get("LocationName")),
            experience=_text(row.get("RequireWorkYearsName")), updated=_date(row.get("LastUpdateTime")),
            description=_text(row.get("Responsibility"), 20000),
        ))
    return jobs


def _ashby_pay(row: dict) -> str:
    if row.get("shouldDisplayCompensationOnJobPostings") is not True:
        return ""
    compensation = row.get("compensation") or {}
    pay = _text(compensation.get("scrapeableCompensationSalarySummary"))
    if not pay:
        return ""
    units = {(c.get("currencyCode"), c.get("interval"))
             for c in compensation.get("summaryComponents") or [] if c.get("compensationType") == "Salary"}
    if len(units) == 1:
        currency, interval = units.pop()
        unit = {"1 YEAR": "年", "1 MONTH": "月", "1 HOUR": "小时"}.get(interval)
        if unit and currency:
            return f"{pay} {currency}/{unit}"
    return pay


def parse_ashby(board: str, payload: dict) -> list[Job]:
    jobs = []
    for row in payload["jobs"]:
        ident = _text(row.get("id"))
        url = _text(row.get("jobUrl"))
        title = _text(row.get("title"))
        if not row.get("isListed") or not title or not re.fullmatch(r"[\da-fA-F-]{36}", ident):
            continue
        if url.casefold() != f"https://jobs.ashbyhq.com/{board}/{ident}".casefold():
            continue
        jobs.append(Job(
            "ashby", ident, url, title, board.capitalize(), _text(row.get("location")) +
            (" · Remote" if row.get("workplaceType") == "Remote" and "remote" not in _text(row.get("location")).lower() else ""),
            salary=_ashby_pay(row), employment=_text(row.get("employmentType")),
            published=_date(row.get("publishedAt")), description=_text(row.get("descriptionPlain"), 40000),
        ))
    return jobs


@dataclass
class Board:
    jobs: list[Job]
    checked: float
    fetched: datetime | None
    failed: bool = False


async def _download(client: httpx.AsyncClient, url: str) -> httpx.Response:
    async with asyncio.timeout(15):
        async with client.stream("GET", url) as response:
            response.raise_for_status()
            body = bytearray()
            async for part in response.aiter_bytes():
                body.extend(part)
                if len(body) > 9_000_000:
                    raise ValueError("职位源响应过大")
            return httpx.Response(200, content=bytes(body))


class JobCatalog:
    def __init__(self) -> None:
        self.boards: dict[str, Board] = {}
        self.locks = {key: asyncio.Lock() for key in PLATFORMS}
        self.refresh_tasks: dict[str, asyncio.Task[None]] = {}
        self.details: dict[tuple[str, str], tuple[float, dict]] = {}
        self.detail_limit = asyncio.Semaphore(3)
        self.detail_locks = [asyncio.Lock() for _ in range(24)]

    def has_rows(self, source: str = "") -> bool:
        return any(
            job.source == source if source else True
            for board in self.boards.values()
            for job in board.jobs
        )

    def is_refreshing(self, source: str = "") -> bool:
        task = self.refresh_tasks.get(source)
        return bool(task and not task.done())

    def refresh_background(self, source: str = "") -> None:
        task = self.refresh_tasks.get(source)
        if task and not task.done():
            return
        task = asyncio.create_task(self.refresh(source))
        self.refresh_tasks[source] = task
        task.add_done_callback(lambda finished: self._finish_refresh(source, finished))

    def _finish_refresh(self, source: str, task: asyncio.Task[None]) -> None:
        self.refresh_tasks.pop(source, None)
        if not task.cancelled() and task.exception():
            logger.warning("Background job refresh failed (%s)", type(task.exception()).__name__)

    async def _load(self, client: httpx.AsyncClient, name: str, delay: float) -> None:
        previous = self.boards.get(name)
        if delay:
            await asyncio.sleep(delay)
        try:
            response = await _download(client, BOARDS[name])
            if name.startswith("liepin-"):
                jobs = parse_liepin(response.text)
            elif name.startswith("nowcoder-"):
                jobs = parse_nowcoder(response.text)
            elif name == "tencent":
                jobs = parse_tencent(response.json())
            else:
                jobs = parse_ashby(name, response.json())
            if not jobs:
                raise ValueError("未解析到岗位")
            self.boards[name] = Board(jobs, time.monotonic(), datetime.now(timezone.utc))
        except (httpx.HTTPError, TimeoutError, ValueError, TypeError, KeyError, AttributeError) as exc:
            logger.warning("Job board %s unavailable (%s)", name, type(exc).__name__)
            now = datetime.now(timezone.utc)
            if previous and previous.fetched and (now - previous.fetched).total_seconds() < MAX_STALE:
                self.boards[name] = Board(previous.jobs, time.monotonic(), previous.fetched, True)
            else:
                self.boards[name] = Board([], time.monotonic(), None, True)

    async def refresh(self, source: str = "") -> None:
        # A slow or rate-limited board must not hold up queries for another platform.
        if source:
            await self._refresh_platform(source)
        else:
            await asyncio.gather(*(self._refresh_platform(key) for key in PLATFORMS))

    async def _refresh_platform(self, source: str) -> None:
        async with self.locks[source]:
            expired = [
                name for name in BOARDS if platform_for(name) == source and (
                    (board := self.boards.get(name)) is None
                    or time.monotonic() - board.checked >= (RETRY_AFTER if board.failed else TTL)
                )
            ]
            if not expired:
                return
            async with httpx.AsyncClient(timeout=12) as client:
                await asyncio.gather(*(
                    self._load(client, name, index * 0.15) for index, name in enumerate(expired)
                ))
            self.details = {key: value for key, value in self.details.items() if key[0] != source}

    def rows(self) -> dict[tuple[str, str], Job]:
        return {(job.source, job.id): job for name in BOARDS if name in self.boards
                for job in self.boards[name].jobs}

    def search(self, q: str, location: str, source: str, paid: bool, offset: int, limit: int,
               employment: str = "all",
               *, title_only: bool = False) -> dict:
        terms = [_matcher(term) for term in dict.fromkeys(q.casefold().split())]
        city = location.strip().casefold()
        cities = (city, "remote") if city == "远程" else (city,)
        matches: dict[str, list[tuple[int, int, Job]]] = {key: [] for key in PLATFORMS}
        for job in self.rows().values():
            if (source and job.source != source) or (paid and not job.disclosed):
                continue
            if employment in {"intern", "fulltime"} and employment_kind(job) != employment:
                continue
            if not any(place in job.location.casefold() for place in cities) or excluded_job(job) or not early_career_job(job):
                continue
            title = job.title.casefold()
            title_hits = sum(bool(term.search(title)) for term in terms)
            score = title_hits * (len(terms) + 1)
            if title_hits < len(terms):
                if title_only:
                    continue
                company = job.company.casefold()
                remaining = [term for term in terms if not term.search(title)]
                score += sum(bool(term.search(company)) for term in remaining)
                body = " ".join((company, job.location, job.description, job.requirements,
                                 job.experience, job.education, job.employment)).casefold()
                if not all(term.search(body) for term in remaining):
                    continue
            if len(terms) > 1 and q.strip().casefold() in title:
                score += 1
            # Explicit matches outrank preferences. For equally relevant titles,
            # bring Infra and software roles ahead of unrelated openings.
            matches[job.source].append((score, _role_priority(title), _organization_priority(job), job))
        # Interleave sources within each relevance tier, newest source dates first.
        for group in matches.values():
            group.sort(key=lambda row: (row[0], row[2], row[1], row[3].published or row[3].updated), reverse=True)
        interleaved = (row for group in zip_longest(*matches.values()) for row in group if row is not None)
        # Keep each city's original listing accessible, but show other employers
        # before repeats of the same role at an equal relevance score.
        seen = set()
        ordered = []
        for score, priority, organization_priority, job in interleaved:
            key = (score, job.company.casefold() or job.id, job.title.casefold())
            ordered.append(((score, organization_priority, priority, key not in seen), job))
            seen.add(key)
        ordered.sort(key=lambda entry: entry[0], reverse=True)
        selected = [(platform_for(key), board) for key, board in self.boards.items()
                    if not source or platform_for(key) == source]
        fetched = [board.fetched for _, board in selected if board.fetched]
        failed = {platform for platform, board in selected if board.failed}
        return {
            "items": [{**job.card(), "matchExcerpt": _excerpt(job, terms)}
                      for _, job in ordered[offset:offset + limit]],
            "total": len(ordered),
            "fetchedAt": max(fetched).isoformat() if fetched else None,
            "partialSources": [PLATFORMS[s] for s in sorted(failed)],
        }

    async def detail(self, job: Job) -> dict:
        if job.source in {"ashby", "nowcoder"}:
            return {"description": job.description, "requirements": job.requirements, "updateLabel": ""}
        key = (job.source, job.id)
        async with self.detail_locks[hash(key) % len(self.detail_locks)]:
            cached = self.details.get(key)
            if cached and time.monotonic() < cached[0]:
                return cached[1]
            result = {"description": job.description, "requirements": "", "updateLabel": "", "partial": True}
            try:
                async with self.detail_limit, httpx.AsyncClient(timeout=7) as client:
                    if job.source == "tencent":
                        response = await _download(client, f"{TENCENT}/ByPostId?postId={job.id}&language=zh-cn")
                        data = response.json()["Data"]
                        if str(data["PostId"]) == job.id and data.get("IsValid", True):
                            result["description"] = _text(data.get("Responsibility"), 20000) or job.description
                            result["requirements"] = _text(data.get("Requirement"), 20000)
                            result["partial"] = not bool(result["requirements"])
                    else:
                        html = (await _download(client, job.url)).text
                        raw = _match(r'<dd\s+data-selector="job-intro-content"[^>]*>(.*?)</dd>', html)
                        desc = re.sub(r"<[^>]{1,300}>", "", re.sub(r"<br\s*/?>", "\n", raw, flags=re.I)).strip()
                        if desc:
                            result["description"] = desc[:20000]
                            result["updateLabel"] = _match(r'class="update-time"[^>]*>([^<]+)<', html)[:60]
                            result["partial"] = False
            except (httpx.HTTPError, TimeoutError, ValueError, TypeError, KeyError, AttributeError) as exc:
                logger.info("Job detail %s unavailable (%s)", job.source, type(exc).__name__)
            self.details[key] = (time.monotonic() + (RETRY_AFTER if result["partial"] else TTL), result)
            return result
