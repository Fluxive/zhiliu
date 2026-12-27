import { useQuery } from "@tanstack/react-query";
import { ArrowUpRight, BellPlus, ChevronDown, ChevronLeft, ChevronRight, MapPin, Search } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "wouter";

import { api } from "../api";
import "./Jobs.css";

const sources = { nowcoder: "牛客", liepin: "猎聘", tencent: "腾讯招聘", ashby: "Ashby" };
const pageSize = 20;
const employment: Record<string, string> = { FullTime: "全职", PartTime: "兼职", Intern: "实习", Contract: "合同工", Temporary: "临时" };
const portals = [
  ["BOSS 直聘", "https://www.zhipin.com/web/geek/job?query="],
  ["拉勾", "https://www.lagou.com/wn/jobs?kd="],
  ["猎聘全站", "https://www.liepin.com/zhaopin/?key="],
  ["实习僧", "https://www.shixiseng.com/interns?keyword="],
  ["LinkedIn", "https://www.linkedin.com/jobs/search/?keywords="],
  ["Indeed", "https://www.indeed.com/jobs?q="],
] as const;

interface Job {
  source: keyof typeof sources;
  id: string;
  title: string;
  url: string;
  company: string;
  location: string;
  experience: string;
  education: string;
  employmentType: string;
  salary: string | null;
  publishedAt: string | null;
  updatedAt: string | null;
  matchExcerpt?: { before: string; term: string; after: string } | null;
}

interface Page {
  items: Job[];
  total: number;
  fetchedAt: string | null;
  partialSources: string[];
}

interface Description {
  description: string;
  requirements: string;
  updateLabel: string;
  partial?: boolean;
}

function JobRow({ job }: { job: Job }) {
  const [open, setOpen] = useState(false);
  const details = useQuery({
    queryKey: ["job", job.source, job.id],
    queryFn: () => api.get<Description>(`/api/jobs/${job.source}/${job.id}`),
    enabled: open,
    staleTime: 300_000,
    retry: false,
  });
  const contentId = `jd-${job.source}-${job.id}`;
  const date = job.updatedAt || job.publishedAt;
  const metadata = [job.location, job.experience, job.education, employment[job.employmentType] || job.employmentType].filter(Boolean);
  return (
    <article className="vacancy">
      <div className="vacancy-head">
        <div>
          <p className="vacancy-origin">
            {job.company && <strong>{job.company}</strong>}
            <span>{sources[job.source]}</span>
            {date && <time dateTime={date}>{date.slice(0, 10)} {job.updatedAt ? "更新" : "发布"}</time>}
            {details.data?.updateLabel && <span>{details.data.updateLabel}</span>}
          </p>
          <h3><button type="button" aria-expanded={open} aria-controls={contentId} onClick={() => setOpen(!open)}>{job.title}</button></h3>
        </div>
        <span className={job.salary ? "vacancy-pay" : "vacancy-pay unknown"}>{job.salary || "薪资未披露"}</span>
      </div>
      {job.matchExcerpt && !open && <p className="vacancy-match">
        <span>JD</span> {job.matchExcerpt.before}<mark>{job.matchExcerpt.term}</mark>{job.matchExcerpt.after}
      </p>}
      <div className="vacancy-foot">
        <p>{metadata.join(" · ")}</p>
        <div>
          <button type="button" className="vacancy-toggle" aria-expanded={open} aria-controls={contentId} onClick={() => setOpen(!open)}>
            {open ? "收起 JD" : "查看 JD"}<ChevronDown size={15} />
          </button>
          <a href={job.url} target="_blank" rel="noopener noreferrer">原始职位<ArrowUpRight size={15} /></a>
        </div>
      </div>
      <div id={contentId} hidden={!open} className="vacancy-description">
        {open && details.isPending && <p role="status">正在读取岗位详情…</p>}
        {details.data?.description && <>
          <h4>{details.data.requirements ? "岗位职责" : "职位描述"}</h4>
          <p>{details.data.description}</p>
        </>}
        {details.data?.requirements && <><h4>任职要求</h4><p>{details.data.requirements}</p></>}
        {(details.isError || details.data?.partial || (details.data && !details.data.description && !details.data.requirements)) &&
          <p className="vacancy-warning">暂时无法获取完整 JD，请到<a href={job.url} target="_blank" rel="noopener noreferrer">原站查看</a>。</p>}
      </div>
    </article>
  );
}

export function Jobs() {
  const [params, setParams] = useSearchParams();
  const keyword = (params.get("q") ?? "").slice(0, 100);
  const location = (params.get("location") ?? "").slice(0, 60);
  const source = Object.hasOwn(sources, params.get("source") || "") ? params.get("source")! : "";
  const paid = params.get("paid") === "true";
  const employmentFilter = params.get("employment") === "intern" || params.get("employment") === "fulltime" ? params.get("employment") as "intern" | "fulltime" : "all";
  const titleOnly = params.get("titleOnly") === "true";
  const page = Math.max(1, Math.min(501, parseInt(params.get("page") || "1", 10) || 1));
  const [draft, setDraft] = useState(keyword);
  const [city, setCity] = useState(location);
  useEffect(() => { setDraft(keyword); setCity(location); }, [keyword, location]);

  const filters = new URLSearchParams({ q: keyword, location, source, paid: String(paid), employment: employmentFilter, offset: String((page - 1) * pageSize) });
  if (titleOnly) filters.set("titleOnly", "true");
  const results = useQuery({
    queryKey: ["jobs", filters.toString()],
    queryFn: () => api.get<Page>(`/api/jobs?${filters}`),
    staleTime: 120_000,
    retry: false,
  });
  const data = results.data;
  const totalPages = Math.max(1, Math.ceil((data?.total ?? 0) / pageSize));
  const externalQuery = encodeURIComponent([draft.trim(), city.trim()].filter(Boolean).join(" "));
  const preset = new URLSearchParams({ preset: "job-radar", q: draft.trim(), location: city.trim() });
  if (titleOnly) preset.set("titleOnly", "true");
  if (paid) preset.set("paid", "true");
  if (employmentFilter !== "all") preset.set("employment", employmentFilter);
  if (source) preset.set("platform", sources[source as keyof typeof sources]);

  function search(patch: Partial<{ q: string; location: string; paid: boolean; titleOnly: boolean; source: string; employment: "all" | "intern" | "fulltime"; page: number }> = {}) {
    const next = { q: draft.trim(), location: city.trim(), paid, titleOnly, source, employment: employmentFilter, page: 1, ...patch };
    const query = new URLSearchParams();
    if (next.q) query.set("q", next.q);
    if (next.location) query.set("location", next.location);
    if (next.titleOnly) query.set("titleOnly", "true");
    if (next.paid) query.set("paid", "true");
    if (next.employment !== "all") query.set("employment", next.employment);
    if (next.source) query.set("source", next.source);
    if (next.page > 1) query.set("page", String(next.page));
    setDraft(next.q);
    setCity(next.location);
    setParams(query);
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    search();
  }

  function changePage(number: number) {
    search({ page: number, q: keyword, location });
    window.scrollTo({ top: 0 });
  }

  function toggleEmployment(kind: "intern" | "fulltime") {
    if (employmentFilter === "all") {
      search({ employment: kind === "intern" ? "fulltime" : "intern" });
    } else if (employmentFilter === kind) {
      // Keep one category selected so the list never becomes ambiguous.
      return;
    } else {
      search({ employment: "all" });
    }
  }

  return (
    <section className="jobs-page">
      <div className="jobs-heading">
        <div className="jobs-heading-copy">
          <p className="jobs-eyebrow">公开岗位检索</p>
          <h2>找工作</h2>
          <p className="jobs-subtitle">从公开 JD 中筛选研究、算法和工程岗位</p>
        </div>
        <div>
          <Link href="/feed?kind=job&state=all">已收录岗位</Link>
          <Link href={`/settings?${preset}`}><BellPlus size={16} />订阅岗位</Link>
        </div>
      </div>
      <form className="jobs-search" onSubmit={submit} role="search" aria-label="岗位检索">
        <label><Search size={19} /><input type="search" aria-label="岗位、公司或技能" placeholder={titleOnly ? "职位名称" : "岗位、公司或技能"} maxLength={100} value={draft} onChange={e => setDraft(e.target.value)} /></label>
        <label><MapPin size={18} /><input type="search" aria-label="工作地点" placeholder="城市或远程" maxLength={60} value={city} onChange={e => setCity(e.target.value)} /></label>
        <button type="submit">搜索</button>
      </form>
      <div className="jobs-filters">
        <select aria-label="招聘平台" value={source} onChange={e => search({ source: e.target.value })}>
          <option value="">全部平台</option>
          {Object.entries(sources).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
        <label><input type="checkbox" checked={paid} onChange={e => search({ paid: e.target.checked })} />只看有薪资</label>
        <div className="employment-checks" role="group" aria-label="招聘类型">
          <label><input type="checkbox" checked={employmentFilter !== "intern"} onChange={() => toggleEmployment("fulltime")} />正式岗位</label>
          <label><input type="checkbox" checked={employmentFilter !== "fulltime"} onChange={() => toggleEmployment("intern")} />实习岗位</label>
        </div>
        <label><input type="checkbox" checked={titleOnly} onChange={e => search({ titleOnly: e.target.checked })} />只搜职位名</label>
        {(keyword || location || paid || titleOnly || source || draft || city) &&
          <button type="button" onClick={() => search({ q: "", location: "", paid: false, titleOnly: false, source: "", employment: "fulltime" })}>清空</button>}
      </div>
      <div className="jobs-portals">
        <span>去其他网站搜</span>
        {portals.map(([label, url]) => <a key={label} href={url + externalQuery} target="_blank" rel="noopener noreferrer">{label}<ArrowUpRight size={13} /></a>)}
      </div>
      {results.isPending && <div role="status" className="jobs-message">正在查询公开岗位…</div>}
      {results.isError && <div role="alert" className="jobs-message">岗位暂时加载失败。<button onClick={() => results.refetch()}>重试</button></div>}
      {data && <>
        <div className="jobs-count">
          <span aria-live="polite" className="jobs-count-result">{data.fetchedAt ? <><strong>{data.total.toLocaleString("zh-CN")}</strong> 个匹配岗位</> : "职位源暂时不可用"}</span>
          <details>
            <summary>查询范围</summary>
            <p>牛客的部分校招和实习岗位、猎聘的部分技术和实习岗位、腾讯招聘，以及 Ashby 上 Baseten、Modal、Cyvl 的公开岗位。支持用“央国企”“军工”“科研院所”等词检索公开 JD。{titleOnly ? "当前只匹配职位名称。" : "默认搜索职位、公司和已有的岗位描述，优先显示职位名匹配的结果。"}薪资沿用原站标注，是否仍在招聘请以原站为准。</p>
            <p>当前分类为{employmentFilter === "all" ? "实习与正式岗位" : employmentFilter === "intern" ? "实习岗位" : "正式岗位"}。匹配程度相同时，AI Infra、算法和软件研发岗位优先。已过滤售后服务、人工客服、游戏策划与开发、硬件工程和前端开发岗位。</p>
            {data.fetchedAt && <p>所选平台最近一次获取于 {new Date(data.fetchedAt).toLocaleString("zh-CN", { hour12: false })}，每 30 分钟按需刷新。</p>}
          </details>
        </div>
        {data.partialSources.length > 0 && <p className="vacancy-warning" role="status">{data.partialSources.join("、")} 部分数据未刷新，结果可能不全或来自缓存。</p>}
        {!data.items.length && data.fetchedAt && <div className="jobs-message">
          {page > 1 ? <button onClick={() => changePage(1)}>返回第一页</button> : "当前范围内没有匹配岗位。试试减少筛选条件，或去上方网站搜索。"}
        </div>}
        {data.items.map(job => <JobRow key={`${job.source}-${job.id}`} job={job} />)}
        {totalPages > 1 && <nav aria-label="岗位翻页" className="jobs-pager">
          <button disabled={page === 1} onClick={() => changePage(page - 1)} aria-label="上一页"><ChevronLeft size={19} /></button>
          <span>{page} / {totalPages}</span>
          <button disabled={page >= totalPages} onClick={() => changePage(page + 1)} aria-label="下一页"><ChevronRight size={19} /></button>
        </nav>}
      </>}
    </section>
  );
}
