// Adapted from mui/material-ui templates/blog/components/MainContent.tsx (MIT, /mui-license.txt)
import CardContent from "@mui/material/CardContent";
import Typography from "@mui/material/Typography";
import Chip from "@mui/material/Chip";
import { styled } from "@mui/material/styles";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowUpRight, Bookmark, ChevronDown } from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "wouter";
import { api } from "../api";
import type { Dashboard, ItemPage, IntelligenceItem } from "../types";
const StyledCardContent = styled(CardContent)({
  display: 'flex',
  flexDirection: 'column',
  gap: 4,
  padding: 16,
  flexGrow: 1,
  '&:last-child': {
    paddingBottom: 16,
  },
});

const StyledTypography = styled(Typography)({
  display: '-webkit-box',
  WebkitBoxOrient: 'vertical',
  WebkitLineClamp: 2,
  overflow: 'hidden',
  textOverflow: 'ellipsis',
});
const filters = [["", "全部"], ["kind=paper", "科研论文", "paper"], ["kind=news", "产业动态", "news"], ["q=AI%20Infra", "AI Infra", "infra"]];
const date = (s: string) => new Date(/[Zz]|[+-]\d\d:\d\d$/.test(s) ? s : s+"Z").toLocaleDateString("zh-CN",{timeZone:"Asia/Shanghai",month:"long",day:"numeric"});

function Story({item:i, from}: {item: IntelligenceItem; from:string}) {
  const [open, expand] = useState(false);
  const cache = useQueryClient();
  const save = useMutation({
    mutationFn: (isSaved:boolean) => api.patch("/api/items/"+i.id, {isSaved}),
    onSuccess: (_,isSaved) => {
      cache.setQueriesData<ItemPage>({queryKey:["items","edition"]}, page => page && ({
        ...page, items:page.items.map(row=>row.id===i.id ? {...row,isSaved} : row)
      }));
      cache.invalidateQueries({queryKey:["items"]});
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
    <Link href={"/items/"+i.id+"?from="+from} onPointerEnter={()=>void import("./ItemDetail").catch(()=>{})}>
      <h3>{i.title}</h3>
    </Link>
    <StyledTypography id={"summary-"+i.id} sx={open?{display:"block"}:{}}>{i.summary}</StyledTypography>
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
  const filter = filters.find(([, ,channel])=>channel===params.get("channel"))?.[0] ?? "";
  const from = encodeURIComponent("/"+window.location.search);
  const cache = useQueryClient();
  const edition = (key:string) => ({
    queryKey:["items","edition",key],
    queryFn:()=>api.get<ItemPage>("/api/items?sort=newest&limit=30"+(key?"&"+key:"")),
    staleTime:30000,
  });
  const {data} = useQuery({queryKey:["dashboard"],queryFn:()=>api.get<Dashboard>("/api/dashboard"),refetchInterval:60000});
  const list = useQuery({...edition(filter),placeholderData:keepPreviousData,refetchInterval:60000});
  const brief = data?.latestBriefing;
  const items = list.data?.items.filter(i=>!i.isIgnored && i.kind!=="job").slice(0,10);
  return <div className="edition">
    <div className="mast"><h2>研究速览</h2><span>{new Date().toLocaleDateString("zh-CN",{timeZone:"Asia/Shanghai",year:"numeric",month:"long",day:"numeric",weekday:"long"})}</span></div>
    <div className="channels" aria-label="研究分类">{filters.map(([key,label,channel])=><Chip key={key} label={label}
      onPointerEnter={()=>void cache.prefetchQuery(edition(key))}
      onClick={()=>setParams(channel?{channel}:{},{replace:true})} aria-pressed={key===filter}/>)}</div>
    <div className="columns"><section aria-busy={list.isPlaceholderData}>
      {list.isPending && <div className="list-skeleton"><i/><i/></div>}
      {list.isError && <button className="text-button" onClick={()=>list.refetch()}>加载失败，点击重试</button>}
      {items?.length===0 && <p>暂无匹配内容，试试其他分类。</p>}
      {items?.map(i=><Story key={i.id} item={i} from={from}/>)}
      <Link href={"/feed?state=all&sort=newest&"+filter}>继续阅读 →</Link>
    </section><aside>
      {brief && <Link className="cover" href={"/reports/"+brief.id+"?from="+from}>
        <StyledCardContent>
          <small>最新简报　/　{date(brief.createdAt)}</small>
          <h3>{brief.title}</h3>
          <svg viewBox="0 0 320 120" aria-hidden="true">{Array.from({length:30},(_,i)=><path key={i} d={`M-5 ${50+i*2} Q70 ${150-i*4} 150 ${60+i} T330 ${10+i*3}`} fill="none" stroke="#a3ebda" strokeWidth=".8"/>)}</svg>
          <span>阅读完整简报 <ArrowUpRight size={18}/></span>
        </StyledCardContent>
      </Link>}
      <Link href="/feed?state=saved"><Bookmark size={16}/> 我的收藏</Link>
      <Link href="/reports">往期简报 <ArrowUpRight size={16}/></Link>
      <Link href="/settings">管理订阅 <ArrowUpRight size={16}/></Link>
    </aside></div>
  </div>;
}
