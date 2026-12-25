import { useQuery } from "@tanstack/react-query";
import { Activity, Bookmark, Cable, Check, Copy, MessageSquareText, Radio, TriangleAlert } from "lucide-react";
import { useState } from "react";
import { Link } from "wouter";

import { api } from "../api";
import { BriefingCard } from "../components/BriefingCard";
import { DailyAttention } from "../components/DailyAttention";
import { ItemCard } from "../components/ItemCard";
import { TaskRunCard, taskMessage } from "../components/TaskRunCard";
import type { Dashboard, HermesConnection } from "../types";

const hermesIssueTitle: Partial<Record<HermesConnection["status"], string>> = {
  unconfigured: "Hermes尚未配置",
  unreachable: "Hermes暂时无法访问",
  unauthorized: "Hermes授权无效",
  error: "Hermes连接检查失败",
};

const firstWeChatCommand = "请检索今天AI Agent领域的重要更新，整理后写入知流，并生成一份带来源链接的简报。";

export function Home() {
  const [copyState, setCopyState] = useState<"idle" | "success" | "error">("idle");
  const query = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => api.get<Dashboard>("/api/dashboard"),
    refetchInterval: (current) => current.state.data?.recentRuns?.some((run) => run.status === "queued" || run.status === "running") ? 5000 : 60_000,
  });
  const hermesQuery = useQuery({
    queryKey: ["hermes-connection"],
    queryFn: () => api.get<HermesConnection>("/api/integrations/hermes"),
    refetchInterval: (current) => current.state.data?.status === "connected" ? 60_000 : 15_000,
  });
  if (query.isPending) return <div className="dashboard-skeleton"><i /><i /><i /><i /></div>;
  if (query.isError) return <div className="inline-error" role="alert">首页数据加载失败<button type="button" onClick={() => query.refetch()}>重新加载</button></div>;
  const data = query.data;
  const latestFailedRun = data.recentRuns?.find((run) => run.status === "failed");
  const hermesNeedsAttention = hermesQuery.isError || (hermesQuery.data && hermesQuery.data.status !== "connected");
  const hermesTemporarilyOffline = hermesQuery.isError
    || hermesQuery.data?.status === "unreachable"
    || hermesQuery.data?.status === "error";
  const showConnectionNotice = hermesNeedsAttention && !hermesTemporarilyOffline;
  const hermesTitle = hermesQuery.isError
    ? "Hermes连接检查失败"
    : hermesIssueTitle[hermesQuery.data?.status ?? "error"] ?? "Hermes连接异常";
  const hermesMessage = hermesQuery.isError
    ? "暂时无法读取连接状态，请到设置页重新检查。"
    : hermesQuery.data?.message || "请检查服务地址和API密钥。";
  const showQuickStart = data.topItems.length === 0
    && !data.latestBriefing
    && (data.recentRuns?.length ?? 0) === 0
    && hermesQuery.data?.status === "connected";
  const hasRecentRuns = (data.recentRuns?.length ?? 0) > 0;

  async function copyFirstCommand() {
    try {
      await navigator.clipboard.writeText(firstWeChatCommand);
      setCopyState("success");
    } catch {
      setCopyState("error");
    }
  }
  return (
    <div className="research-home">
      <section className="research-intro">
        <p className="eyebrow">今日研究 · {new Intl.DateTimeFormat("zh-CN", { month: "long", day: "numeric", weekday: "long" }).format(new Date())}</p>
        <h2>今天，研究界发生了什么？</h2>
        <p>知流从你关注的主题中筛出值得花时间读的变化。</p>
      </section>
      {data.failedRuns > 0 && <Link className="research-alert" href="/tasks?status=failed">有 {data.failedRuns} 个任务需要检查</Link>}
      <div className="research-grid">
        <section className="research-main-column">
          <div className="research-section-head"><h3>重点发现</h3><Link href="/feed">进入阅读</Link></div>
          {data.topItems.length > 0 ? <div className="research-lead-list">{data.topItems.slice(0, 4).map((item, index) => <article className={index === 0 ? "research-lead featured" : "research-lead"} key={item.id}><ItemCard item={item} detailHref={`/items/${item.id}?from=${encodeURIComponent("/")}`} compact /></article>)}</div> : <div className="research-empty">今天还没有重点发现。配置研究主题后，知流会在这里整理新进展。</div>}
        </section>
        <aside className="research-side-column">
          <section className="research-brief-panel"><div className="research-section-head"><h3>最新简报</h3><Link href="/reports">全部</Link></div>{data.latestBriefing ? <BriefingCard briefing={data.latestBriefing} detailHref={`/reports/${data.latestBriefing.id}?from=${encodeURIComponent("/")}`} /> : <div className="research-empty">简报会在完成整理后出现在这里。</div>}</section>
          <section className="research-start-panel"><span>想看什么？</span><p>直接告诉 Hermes 你的研究方向，它会记住并持续整理。</p><Link href="/settings">管理研究主题 →</Link></section>
        </aside>
      </div>
    </div>
  );
}

