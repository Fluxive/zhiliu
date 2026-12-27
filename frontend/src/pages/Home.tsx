// Adapted from mui/material-ui templates/blog/components/MainContent.tsx (MIT, /mui-license.txt)
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowUpRight, Bookmark, ChevronDown } from "lucide-react";
import { useState, useEffect } from "react";
import { Link, useSearchParams } from "wouter";
import { api } from "../api";
import { reportPreview } from "../reportFormat";
import type { Briefing, IntelligenceItem } from "../types";

type StoryItem = Pick<IntelligenceItem, "id" | "kind" | "source" | "publishedAt" | "createdAt" |
  "title" | "summary" | "url" | "sourceUnavailable" | "isSaved">;
type Edition = {items: StoryItem[]; latestBriefing: Pick<Briefing, "id" | "title" | "content" | "createdAt"> | null};
type Overview = Edition & {channels: Record<string, StoryItem[]>};

const filters = [["", "全部"], ["kind=paper", "科研论文", "paper"], ["kind=news", "产业动态", "news"], ["q=AI%20Infra", "AI Infra", "infra"], ["models", "模型动态", "models"]];
const overviewChannels = [
  { key: "paper", label: "科研论文", tone: "violet", query: "paper", href: "/feed?state=all&kind=paper" },
  { key: "news", label: "产业动态", tone: "amber", query: "news", href: "/feed?state=all&kind=news" },
  { key: "models", label: "模型动态", tone: "blue", query: "models", href: "/feed?state=all&q=模型" },
  { key: "infra", label: "AI Infra", tone: "green", query: "infra", href: "/feed?state=all&q=AI%20Infra" },
] as const;
const date = (s: string) => new Date(/[Zz]|[+-]\d\d:\d\d$/.test(s) ? s : s+"Z").toLocaleDateString("zh-CN",{timeZone:"Asia/Shanghai",month:"long",day:"numeric"});
const beijingDateKey = () => new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Shanghai", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
const coverTone = (key: string) => [...key].reduce((total, char) => total + char.charCodeAt(0), 0) % 5;
const compactHeading = (value: string) => {
  const text = value.replace(/[*_`]/g, "").replace(/[（(][^）)]*[）)]/g, "").replace(/\s+/g, " ").trim();
  const [label, body] = text.split(/：|:/, 2);
  if (!body) return text.split(/[，,；;]/)[0].trim();
  const concise = body.split(/[，,；;]/)[0].trim()
    .replace(/^整体差\s*/, "落后 ")
    .replace(/落后前沿约?\s*/, "落后约 ")
    .replace(/的严重漏洞$/, "漏洞")
    .replace(/可提权到宿主机 root/, "可提权至 root");
  return `${label.trim()}：${concise}`;
};
const briefingHeadlines = (brief: Pick<Briefing, "title" | "content">) => {
  const generic = /^(?:具体发现|本期主线|本期总结|总结|概览|主要发现|核心结论|研究进展|工程进展)$/;
  const headings = (brief.content || "").match(/^#{2,6}\s+(.+)$/gm)?.map(value =>
    value.replace(/^#{2,6}\s+/, "").replace(/[*_`]/g, "").trim()
  ).filter(value => value && !generic.test(value)) ?? [];
  if (headings.length) return headings.slice(0, 2).map(compactHeading);
  const lead = reportPreview(brief.content || "")
    .replace(/^[“「]|[”」]$/g, "")
    .replace(/^(?:过去|最近|本期|本周|今日|截至)[^。！？]{0,100}[：:]\s*/, "")
    .trim();
  return [compactHeading(lead.split(/(?<=[。！？])/)[0].trim() || brief.title || "今日研究与工程总结")];
};

function Story({item:i, from}: {item: StoryItem; from:string}) {
  const [open, expand] = useState(false);
  const cache = useQueryClient();
  const save = useMutation({
    mutationFn: (isSaved:boolean) => api.patch("/api/items/"+i.id, {isSaved}),
    onSuccess: (_,isSaved) => {
      cache.setQueriesData<Edition>({queryKey:["items","edition"]}, page => page && ({
        ...page, items:page.items.map(row=>row.id===i.id ? {...row,isSaved} : row)
      }));
      cache.invalidateQueries({queryKey:["items"], predicate: q => q.queryKey[1] !== "edition"});
      cache.invalidateQueries({queryKey:["item",String(i.id)]});
      cache.invalidateQueries({queryKey:["dashboard"]});
    }
  });
  const saved = save.isPending ? save.variables : i.isSaved;
  return <article className="story">
    <div className="story-meta">
      <small><b>{i.kind==="paper"?"论文":"动态"}</b>{i.source} · {date(i.publishedAt||i.createdAt)}{!i.publishedAt && "收录"}</small>
      <button type="button" aria-label={saved?"取消收藏":"收藏"} aria-pressed={!!saved} disabled={save.isPending}
        onClick={()=>save.mutate(!saved)}><Bookmark size={17} fill={saved?"currentColor":"none"}/></button>
    </div>
    {save.isError && <small role="alert">收藏操作失败，请重试</small>}
    <Link href={"/items/"+i.id+"?from="+from}>
      <h3>{i.title}</h3>
    </Link>
    <p id={"summary-"+i.id} className={open ? "" : "clamped"}>{i.summary}</p>
    <div className="story-links">
      {i.summary?.length>50 && <button type="button" aria-controls={"summary-"+i.id} aria-expanded={open} onClick={()=>expand(!open)}>
        {open?"收起":"展开摘要"}<ChevronDown size={15}/>
      </button>}
      {!i.sourceUnavailable && /^https?:\/\//i.test(i.url) && <a href={i.url} target="_blank" rel="noreferrer">原文 <ArrowUpRight size={14}/></a>}
    </div>
  </article>;
}

export function Home() {
  const [params, setParams] = useSearchParams();
  const [filter, ,selected] = filters.find(([, ,channel])=>channel===params.get("channel")) ?? filters[0];
  const from = encodeURIComponent("/"+window.location.search);
  const cache = useQueryClient();
  const edition = (key = "") => ({
    queryKey:["items","edition",key],
    queryFn:()=>api.get<Edition>("/api/edition"+(key?"?channel="+key:"")),
    staleTime:30000,
  });
  const list = useQuery({...edition(selected),enabled:Boolean(selected),placeholderData:keepPreviousData,refetchInterval:60000});
  const overview = useQuery({
    queryKey: ["items", "overview"],
    queryFn: () => api.get<Overview>("/api/overview"),
    staleTime: 30000,
    refetchInterval: 60000,
  });
  const brief = (selected ? list.data : overview.data)?.latestBriefing;
  const items = (selected ? list.data : overview.data)?.items;
  const tone = coverTone(beijingDateKey());
  useEffect(() => {
    if (!list.isSuccess || !window.requestIdleCallback) return;
    const network = (navigator as Navigator & {connection?: {saveData?: boolean; effectiveType?: string}}).connection;
    if (network?.saveData || network?.effectiveType?.includes("2g")) return;
    const idle = window.requestIdleCallback(() => {
      void import("./Feed").catch(() => {});
      if (brief) void import("./BriefingDetail").catch(() => {});
    });
    return () => window.cancelIdleCallback(idle);
  }, [list.isSuccess, brief]);
  return <div className="edition">
    <div className="mast"><div><p className="eyebrow">个人情报台</p><h2>研究速览</h2></div><span>{new Date().toLocaleDateString("zh-CN",{timeZone:"Asia/Shanghai",year:"numeric",month:"long",day:"numeric",weekday:"long"})}</span></div>
    <div className="channels" aria-label="研究分类">{filters.map(([key,label,channel])=><button type="button" key={key}
      onPointerEnter={()=>void cache.prefetchQuery(edition(channel))}
      onClick={()=>setParams(channel?{channel}:{},{replace:true})} aria-pressed={key===filter}>{label}</button>)}</div>
    <div className="world-grid" aria-label="四类情报总览">
      {overviewChannels.map(channel => <section className={`signal-panel signal-panel-${channel.tone}`} key={channel.key} aria-busy={overview.isPlaceholderData}>
        <header><div><span className="signal-dot"/><h3>{channel.label}</h3></div><Link href={channel.href}>查看全部 <ArrowUpRight size={14}/></Link></header>
        <div className="signal-list">
          {overview.isPending && <div className="signal-skeleton"><i/><i/><i/></div>}
          {(overview.data?.channels?.[channel.key] ?? []).map(item => <Link className="signal-story" key={item.id} href={`/items/${item.id}?from=${from}`}>
            <small>{item.source} · {date(item.publishedAt || item.createdAt)}{!item.publishedAt && " · 收录"}</small><strong>{item.title}</strong>
          </Link>)}
          {overview.data && (overview.data.channels?.[channel.key] ?? []).length === 0 && <p className="signal-empty">暂时没有新增内容</p>}
        </div>
      </section>)}
    </div>
    <div className="columns"><section aria-busy={Boolean(selected) && list.isPlaceholderData}>
      {selected && list.isPending && <div className="list-skeleton"><i/><i/></div>}
      {selected && list.isError && <button className="text-button" onClick={()=>list.refetch()}>加载失败，点击重试</button>}
      {selected && items?.length===0 && <p>暂无匹配内容，试试其他分类。</p>}
      {selected && items?.map(i=><Story key={i.id} item={i} from={from}/>)}
      <div className="overview-entry"><Link href={selected ? "/feed?state=all&sort=newest&"+filter : "/feed?state=all&sort=newest"}>进入完整情报库 <ArrowUpRight size={15}/></Link>{!selected && <span>按时间、主题和状态继续筛选</span>}</div>
    </section><aside>
      {brief && <Link className={`cover cover-tone-${tone}`} href={"/reports/"+brief.id+"?from="+from}>
        <div className="cover-content">
          <h3 aria-label={briefingHeadlines(brief).join(" / ")}>{briefingHeadlines(brief).map((headline) => <span key={headline}>{headline}</span>)}</h3>
          <svg viewBox="0 0 320 120" aria-hidden="true">{Array.from({length:30},(_,i)=><path key={i} d={`M-5 ${50+i*2} Q70 ${150-i*4} 150 ${60+i} T330 ${10+i*3}`} fill="none" stroke="#a3ebda" strokeWidth=".8"/>)}</svg>
          <span>阅读完整简报 <ArrowUpRight size={18}/></span>
        </div>
      </Link>}
      <Link href="/feed?state=saved"><Bookmark size={16}/> 我的收藏</Link>
      <Link href="/reports">往期简报 <ArrowUpRight size={16}/></Link>
      <Link href="/settings">管理订阅 <ArrowUpRight size={16}/></Link>
    </aside></div>
  </div>;
}
