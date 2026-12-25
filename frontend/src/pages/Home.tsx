// Adapted from mui/material-ui templates/blog/components/MainContent.tsx (MIT, /mui-license.txt)
import CardContent from "@mui/material/CardContent";
import Typography from "@mui/material/Typography";
import Chip from "@mui/material/Chip";
import { styled } from "@mui/material/styles";
import { useQuery } from "@tanstack/react-query";
import { ArrowUpRight, Bookmark } from "lucide-react";
import { useState } from "react";
import { Link } from "wouter";
import { api } from "../api";
import type { Dashboard, ItemPage } from "../types";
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
const filters = [["", "全部"], ["kind=paper", "科研论文"], ["kind=news", "产业动态"], ["q=AI%20Infra", "AI Infra"]];
const date = (s: string) => new Date(/[Zz]|[+-]\d\d:\d\d$/.test(s) ? s : s+"Z").toLocaleDateString("zh-CN",{timeZone:"Asia/Shanghai",month:"long",day:"numeric"});

export function Home() {
  const [filter, choose] = useState("");
  const {data} = useQuery({queryKey:["dashboard"],queryFn:()=>api.get<Dashboard>("/api/dashboard"),refetchInterval:60000});
  const list = useQuery({queryKey:["items","edition",filter],queryFn:()=>api.get<ItemPage>("/api/items?sort=newest&limit=30"+(filter?"&"+filter:"")),refetchInterval:60000});
  const brief = data?.latestBriefing;
  const items = list.data?.items.filter(i=>!i.isIgnored && i.kind!=="job").slice(0,10);
  return <div className="edition">
    <div className="mast"><h2>研究速览</h2><span>{new Date().toLocaleDateString("zh-CN",{timeZone:"Asia/Shanghai",year:"numeric",month:"long",day:"numeric",weekday:"long"})}</span></div>
    <div className="channels">{filters.map(([key,label])=><Chip key={key} label={label} onClick={()=>choose(key)} aria-pressed={key===filter}/>)}</div>
    <div className="columns"><section>
      {list.isPending && <div className="list-skeleton"><i/><i/></div>}
      {list.isError && <button className="text-button" onClick={()=>list.refetch()}>加载失败，点击重试</button>}
      {items?.length===0 && <p>暂无匹配内容，试试其他分类。</p>}
      {items?.map(i=><Link className="story" key={i.id} href={"/items/"+i.id+"?from=%2F"}>
        <small><b>{i.kind==="paper"?"论文":"动态"}</b>{i.source} · {date(i.publishedAt||i.createdAt)}{!i.publishedAt && "收录"}</small>
        <h3>{i.title}</h3><StyledTypography>{i.summary}</StyledTypography>
      </Link>)}
      <Link href={"/feed?state=all&sort=newest&"+filter}>继续阅读 →</Link>
    </section><aside>
      {brief && <Link className="cover" href={"/reports/"+brief.id+"?from=%2F"}>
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
