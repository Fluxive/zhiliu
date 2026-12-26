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
# These role names are overwhelmingly game-production roles. Keep generic
# product planning available while removing the game-specific planning track.
EXCLUDED_TITLE = re.compile(
    r"(?:游戏|手游|端游|页游|棋牌|卡牌|开放世界|射击|玩法|关卡|战斗|数值|商业化|系统).{0,10}(?:策划|企划)"
    r"|(?:策划|企划).{0,10}(?:游戏|手游|端游|页游|棋牌|卡牌|开放世界|射击|玩法|关卡|战斗|数值|商业化|系统)"
    r"|(?:关卡|战斗|数值|玩法|商业化|系统|任务|主|叙事|武器|技术|氛围|NPC|项目)策划",
    re.I,
)
GAME_CONTEXT = re.compile(
    r"游戏|手游|端游|页游|棋牌|卡牌|开放世界|大世界|射击|搜打撤|动作|关卡|战斗|数值|玩法|商业化|系统|任务|叙事|武器|音乐|NPC|王者|荣耀|三角洲|地下城|天美|工作室|项目组|UE5|UGC|Mod",
    re.I,
)
GAME_DEVELOPMENT = re.compile(
    r"开发|研发|工程|程序|客户端|服务器|服务端|引擎|技术美术|TA|动画|美术|原画|建模|渲染|图形|音频|测试|运维|架构",
    re.I,
)
HARDWARE_ROLE = re.compile(
    r"硬件|嵌入式|电子|电路|芯片|FPGA|PCB|射频|通信硬件|硬件研发|硬件工程",
    re.I,
)


def excluded_title(title: str) -> bool:
    """Keep game-planning roles out of the general technical job radar."""
    return bool(EXCLUDED_TITLE.search(title.casefold()))


def excluded_job(job: "Job") -> bool:
    title = job.title.casefold()
    if HARDWARE_ROLE.search(title):
        return True
    if GAME_CONTEXT.search(title):
        return True
    if "策划" not in title and "企划" not in title:
        context = " ".join((job.title, job.company, job.description, job.requirements)).casefold()
        return bool(GAME_CONTEXT.search(context) and GAME_DEVELOPMENT.search(title))
    if excluded_title(title):
        return True
    context = " ".join((job.title, job.company, job.description, job.requirements)).casefold()
    return bool(GAME_CONTEXT.search(context))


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
        self.details: dict[tuple[str, str], tuple[float, dict]] = {}
        self.detail_limit = asyncio.Semaphore(3)
        self.detail_locks = [asyncio.Lock() for _ in range(24)]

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
                    self._load(client, name, index * 0.8) for index, name in enumerate(expired)
                ))
            self.details = {key: value for key, value in self.details.items() if key[0] != source}

    def rows(self) -> dict[tuple[str, str], Job]:
        return {(job.source, job.id): job for name in BOARDS if name in self.boards
                for job in self.boards[name].jobs}

    def search(self, q: str, location: str, source: str, paid: bool, offset: int, limit: int,
               *, title_only: bool = False) -> dict:
        terms = [_matcher(term) for term in dict.fromkeys(q.casefold().split())]
        city = location.strip().casefold()
        cities = (city, "remote") if city == "远程" else (city,)
        matches: dict[str, list[tuple[int, Job]]] = {key: [] for key in PLATFORMS}
        for job in self.rows().values():
            if excluded_job(job) or (source and job.source != source) or (paid and not job.disclosed) or not any(place in job.location.casefold() for place in cities):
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
            matches[job.source].append((score, job))
        # Keep sources visible and prefer each board's newest dated entries, never the retrieval time.
        for group in matches.values():
            group.sort(key=lambda pair: pair[1].published or pair[1].updated, reverse=True)
        ranked = [pair for group in zip_longest(*matches.values()) for pair in group if pair is not None]
        ranked.sort(key=lambda pair: pair[0], reverse=True)
        selected = [(platform_for(key), board) for key, board in self.boards.items()
                    if not source or platform_for(key) == source]
        fetched = [board.fetched for _, board in selected if board.fetched]
        failed = {platform for platform, board in selected if board.failed}
        return {
            "items": [{**job.card(), "matchExcerpt": _excerpt(job, terms)}
                      for _, job in ranked[offset:offset + limit]],
            "total": len(ranked),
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
