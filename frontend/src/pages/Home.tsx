// Adapted from mui/material-ui templates/blog/components/MainContent.tsx (MIT, /mui-license.txt)
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowUpRight, Bookmark, ChevronDown } from "lucide-react";
import { useState, useEffect } from "react";
import { Link, useSearchParams } from "wouter";
import { api } from "../api";
import { AiAssistant } from "../components/AiAssistant";
import { reportPreview } from "../reportFormat";
import type { Briefing, IntelligenceItem } from "../types";

type StoryItem = Pick<IntelligenceItem, "id" | "kind" | "source" | "publishedAt" | "createdAt" |
  "title" | "summary" | "url" | "sourceUnavailable" | "isSaved" | "isRead">;
type Edition = {items: StoryItem[]; total?: number; collectionDate?: string; latestBriefing: Pick<Briefing, "id" | "title" | "content" | "createdAt"> | null};

const filters = [["", "全部"], ["kind=paper", "科研论文", "paper"], ["kind=news", "产业动态", "news"], ["q=AI%20Infra", "AI Infra", "infra"], ["models", "模型动态", "models"]];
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
  const markRead = useMutation({
    mutationFn: () => api.patch(`/api/items/${i.id}`, {isRead: true}),
    onMutate: () => {
      cache.setQueriesData<Edition>({queryKey:["items","edition"]}, page => page && ({
        ...page, items: page.items.map(row => row.id === i.id ? {...row, isRead: true} : row),
      }));
      cache.setQueryData(["item", String(i.id)], (current: {isRead?: boolean} | undefined) => current ? {...current, isRead: true} : current);
    },
    onError: () => {
      cache.invalidateQueries({queryKey:["items","edition"]});
      cache.invalidateQueries({queryKey:["item", String(i.id)]});
    },
  });
  const saved = save.isPending ? save.variables : i.isSaved;
  return <article className={`story ${i.isRead ? "story-read" : "story-unread"}`}>
    <div className="story-meta">
      <small><b>{i.kind==="paper"?"论文":"动态"}</b>{i.source} · {date(i.publishedAt||i.createdAt)}{!i.publishedAt && "收录"}</small>
      <button type="button" aria-label={saved?"取消收藏":"收藏"} aria-pressed={!!saved} disabled={save.isPending}
        onClick={()=>save.mutate(!saved)}><Bookmark size={17} fill={saved?"currentColor":"none"}/></button>
    </div>
    {save.isError && <small role="alert">收藏操作失败，请重试</small>}
    <Link href={"/items/"+i.id+"?from="+from} onClick={() => { if (!i.isRead) markRead.mutate(); }}>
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
  const list = useQuery({...edition(selected),placeholderData:keepPreviousData,refetchInterval:60000});
  const brief = list.data?.latestBriefing;
  const items = list.data?.items;
  const tone = coverTone(beijingDateKey());
  const assistantContext = [
    brief ? `今日简报：${brief.title}\n${brief.content}` : "",
    items?.length ? `今日情报：\n${items.map((item) => `- ${item.title}\n  ${item.summary}`).join("\n")}` : "",
  ].filter(Boolean).join("\n\n");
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
    <div className="mast"><div><h2>研究速览</h2></div><span>{new Date().toLocaleDateString("zh-CN",{timeZone:"Asia/Shanghai",year:"numeric",month:"long",day:"numeric",weekday:"long"})}</span></div>
    <div className="channels" aria-label="研究分类">{filters.map(([key,label,channel])=><button type="button" key={key}
      onPointerEnter={()=>void cache.prefetchQuery(edition(channel))}
      onClick={()=>setParams(channel?{channel}:{},{replace:true})} aria-pressed={key===filter}>{label}</button>)}</div>
    <div className="columns"><section aria-busy={list.isPlaceholderData}>
      {list.isPending && <div className="list-skeleton"><i/><i/></div>}
      {list.isError && <button className="text-button" onClick={()=>list.refetch()}>加载失败，点击重试</button>}
      {items?.length===0 && <p>暂无匹配内容，今天还没有符合条件的情报。</p>}
      {items?.map(i=><Story key={i.id} item={i} from={from}/>)}
      {!!items?.length && <p className="edition-count">今日共 {list.data?.total ?? items.length} 条</p>}
      <Link href={"/feed?state=all&sort=newest&"+filter}>进入情报库 →</Link>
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
      <AiAssistant title="知流今日情报" source="知流首页" context={assistantContext || "当前还没有载入今日情报。"} compact />
    </aside></div>
  </div>;
}
