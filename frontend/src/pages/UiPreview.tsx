import { useState } from "react";
import "./UiPreview.css";
import { ArrowRight, Bookmark, Check, ChevronRight, Clock3, Command, Filter, Layers3, Search, Sparkles, Star, Zap } from "lucide-react";

type Variant = "editorial" | "workbench" | "journal";

const stories = [
  { category: "模型动态", source: "IEEE Spectrum", date: "12月28日", title: "年度半导体五大进展：AI 设计芯片、晶体管模拟神经元与存储紧缺", summary: "从 AI 设计芯片到存储供应，半导体产业正在同时改变计算架构与成本曲线。", tone: "violet", score: "高优先级" },
  { category: "产业动态", source: "OpenRouter", date: "12月29日", title: "年度报告：Agent 占 79% token，开源权重占 78% 但支出仍多在闭源", summary: "Agent 工作负载快速增长，开源模型在调用量上占优，商业支出仍集中在闭源 API。", tone: "amber", score: "高优先级" },
  { category: "模型动态", source: "GitHub / QwenLM", date: "12月29日", title: "Qwen Code v0.34.0：新增独立 Managed Git 引擎与 ACP 会话回溯", summary: "新版本带来 55 项新特性和 37 项修复，重点改善仓库级 Agent 的上下文管理。", tone: "blue", score: "中优先级" },
  { category: "AI Infra", source: "GitHub / DeepSeek AI", date: "12月29日", title: "DeepSeek Harness 发布 v0.4.0-rc.2，修复文件权限与分叉按钮", summary: "面向开发者的 Agent Harness 更新，继续补齐长任务运行和调试体验。", tone: "green", score: "中优先级" },
  { category: "科研论文", source: "arXiv", date: "12月27日", title: "WebsiteBench：用真实网站评估 Agent 的交互工作流能力", summary: "隐藏测试显示，模型在单步请求上表现良好，在跨页面、多步骤工作流上仍有明显差距。", tone: "rose", score: "值得精读" },
];

const tones: Record<string, string> = { violet: "#6758b8", amber: "#b7791f", blue: "#3571a9", green: "#168365", rose: "#b05268" };

export function UiPreview() {
  const [variant, setVariant] = useState<Variant>("editorial");
  const [active, setActive] = useState("全部");
  const [saved, setSaved] = useState<number[]>([2]);
  const [query, setQuery] = useState("");
  const filtered = stories.filter((story) => (active === "全部" || story.category === active) && (!query.trim() || `${story.title}${story.summary}`.toLowerCase().includes(query.toLowerCase())));

  return (
    <div className={`ui-preview ui-preview-${variant}`}>
      <header className="preview-switcher">
        <div className="preview-brand"><span className="preview-brand-mark"><Sparkles size={15} /></span><strong>知流前端演示</strong><span className="preview-badge">三种方向</span></div>
        <div className="preview-variants" role="tablist" aria-label="设计方向">
          <button className={variant === "editorial" ? "active" : ""} onClick={() => setVariant("editorial")} role="tab" aria-selected={variant === "editorial"}>01 编辑部总览</button>
          <button className={variant === "workbench" ? "active" : ""} onClick={() => setVariant("workbench")} role="tab" aria-selected={variant === "workbench"}>02 研究工作台</button>
          <button className={variant === "journal" ? "active" : ""} onClick={() => setVariant("journal")} role="tab" aria-selected={variant === "journal"}>03 日报杂志</button>
        </div>
        <a className="preview-back" href="/">返回知流 <ArrowRight size={15} /></a>
      </header>

      {variant === "editorial" && <Editorial filtered={filtered} active={active} setActive={setActive} query={query} setQuery={setQuery} saved={saved} setSaved={setSaved} />}
      {variant === "workbench" && <Workbench filtered={filtered} active={active} setActive={setActive} query={query} setQuery={setQuery} saved={saved} setSaved={setSaved} />}
      {variant === "journal" && <Journal filtered={filtered} saved={saved} setSaved={setSaved} />}
    </div>
  );
}

type SharedProps = { filtered: typeof stories; active: string; setActive: (value: string) => void; query: string; setQuery: (value: string) => void; saved: number[]; setSaved: (value: number[]) => void };
const filters = ["全部", "科研论文", "产业动态", "模型动态", "AI Infra"];

function FilterBar({ active, setActive, query, setQuery }: Pick<SharedProps, "active" | "setActive" | "query" | "setQuery">) {
  return <div className="preview-filterbar"><div className="preview-filter-chips">{filters.map((item) => <button key={item} className={active === item ? "active" : ""} onClick={() => setActive(item)}>{item}</button>)}</div><label className="preview-search"><Search size={16} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="搜索今日情报" aria-label="搜索今日情报" /></label></div>;
}

function Editorial({ filtered, active, setActive, query, setQuery, saved, setSaved }: SharedProps) {
  return <div className="editorial-shell"><aside className="editorial-rail"><div className="editorial-rail-logo">知</div><div className="editorial-rail-date">12<br /><span>月</span></div><nav><a className="active" href="#today">今日</a><a href="#saved">收藏</a><a href="#reports">简报</a></nav><div className="editorial-rail-bottom"><Command size={16} /><span>⌘K</span></div></aside><main className="editorial-main"><div className="editorial-heading"><div><p className="eyebrow">WEDNESDAY · 2026.12.30</p><h1>今日研究速览</h1><p className="editorial-deck">把科研、产业、模型和 AI Infra 的重要变化，压缩成今天值得读的几分钟。</p></div><div className="editorial-heading-stat"><strong>{filtered.length + 27}</strong><span>条已核验动态</span><small><span className="live-dot" /> 每日 08:00 更新</small></div></div><FilterBar active={active} setActive={setActive} query={query} setQuery={setQuery} /><div className="editorial-grid"><section className="editorial-feed" id="today"><div className="section-label"><span>今日焦点</span><span>按重要程度排序 <ChevronRight size={14} /></span></div>{filtered.map((story, index) => <StoryRow key={story.title} story={story} index={index} saved={saved.includes(index)} onSave={() => setSaved(saved.includes(index) ? saved.filter((item) => item !== index) : [...saved, index])} />)}</section><aside className="editorial-aside"><div className="editorial-aside-card editorial-aside-summary"><div className="aside-card-top"><Sparkles size={17} /><span>Hermes 今日摘要</span></div><strong>模型能力继续扩张，基础设施开始成为瓶颈。</strong><p>今天的变化集中在 Agent 工具链、推理效率和 AI 芯片供应三个方向。</p><a href="#today">阅读 5 条重点 <ArrowRight size={15} /></a></div><div className="editorial-aside-card"><div className="aside-card-top"><Star size={16} /><span>我的关注</span><span className="aside-count">3 个主题</span></div><div className="topic-pills"><span>Agent</span><span>开源模型</span><span>AI Infra</span></div></div><div className="editorial-aside-links"><a href="#reports">昨日简报 <ArrowRight size={15} /></a><a href="#saved">我的收藏 <ArrowRight size={15} /></a></div></aside></div></main></div>;
}

function StoryRow({ story, index, saved, onSave }: { story: typeof stories[number]; index: number; saved: boolean; onSave: () => void }) {
  return <article className={`editorial-story ${index === 0 ? "featured" : ""}`}><div className="story-marker" style={{ background: tones[story.tone] }} /><div className="story-content"><div className="story-meta"><span className="story-category" style={{ color: tones[story.tone] }}>{story.category}</span><span>{story.source}</span><span>{story.date}</span><span className={`story-score ${story.tone}`}>{story.score}</span></div><h2>{story.title}</h2><p>{story.summary}</p><div className="story-actions"><a href="#read">阅读全文 <ArrowRight size={14} /></a><button onClick={onSave} aria-label={saved ? "取消收藏" : "收藏"} className={saved ? "saved" : ""}><Bookmark size={15} fill={saved ? "currentColor" : "none"} />{saved ? "已收藏" : "收藏"}</button></div></div></article>;
}

function Workbench({ filtered, active, setActive, query, setQuery, saved, setSaved }: SharedProps) {
  return <div className="workbench-shell"><aside className="workbench-sidebar"><div className="workbench-wordmark"><span>知流</span><small>RESEARCH OS</small></div><div className="workbench-nav-group"><p>工作区</p><a className="active" href="#all"><Layers3 size={16} />全部情报 <em>32</em></a><a href="#papers"><Star size={16} />科研论文 <em>12</em></a><a href="#models"><Zap size={16} />模型动态 <em>8</em></a><a href="#infra"><Command size={16} />AI Infra <em>7</em></a></div><div className="workbench-nav-group"><p>个人</p><a href="#saved"><Bookmark size={16} />我的收藏 <em>3</em></a><a href="#reports"><Clock3 size={16} />历史简报</a></div><div className="workbench-user"><span>知</span><div><strong>今天</strong><small>12 月 30 日</small></div></div></aside><main className="workbench-main"><div className="workbench-top"><div><p className="workbench-kicker">INBOX / TODAY</p><h1>研究工作台</h1></div><button className="workbench-command"><Command size={15} /> 快捷键 <kbd>⌘ K</kbd></button></div><FilterBar active={active} setActive={setActive} query={query} setQuery={setQuery} /><div className="workbench-layout"><section className="workbench-results"><div className="workbench-results-head"><strong>{filtered.length + 27} 条情报</strong><button><Filter size={15} /> 筛选</button></div>{filtered.map((story, index) => <WorkbenchCard key={story.title} story={story} index={index} saved={saved.includes(index)} onSave={() => setSaved(saved.includes(index) ? saved.filter((item) => item !== index) : [...saved, index])} />)}</section><aside className="workbench-inspector"><div className="inspector-head"><span>今日摘要</span><button aria-label="关闭摘要">×</button></div><div className="inspector-highlight"><Sparkles size={18} /><p>今天最值得关注的，是模型发布开始从“参数规模”转向“工程闭环”。</p></div><div className="inspector-section"><small>关键判断</small><strong>Agent 工具链正在成为新的基础设施层</strong><p>从 Qwen Code 到 DeepSeek Harness，开发者工具开始围绕会话、权限和仓库上下文形成独立产品。</p></div><div className="inspector-section"><small>相关主题</small><div className="inspector-tags"><span>Agent</span><span>开发者工具</span><span>推理基础设施</span></div></div><button className="inspector-ask"><Sparkles size={16} /> 让助手解释这组信息</button></aside></div></main></div>;
}

function WorkbenchCard({ story, index, saved, onSave }: { story: typeof stories[number]; index: number; saved: boolean; onSave: () => void }) {
  return <article className="workbench-card"><div className="workbench-card-number">{String(index + 1).padStart(2, "0")}</div><div className="workbench-card-body"><div className="workbench-card-meta"><span style={{ color: tones[story.tone] }}>{story.category}</span><span>{story.source}</span><span>{story.date}</span></div><h2>{story.title}</h2><p>{story.summary}</p><div className="workbench-card-bottom"><div><span className="mini-tag">{story.score}</span><span className="mini-tag">已核验</span></div><button onClick={onSave} aria-label={saved ? "取消收藏" : "收藏"} className={saved ? "saved" : ""}><Bookmark size={16} fill={saved ? "currentColor" : "none"} /></button></div></div></article>;
}

function Journal({ filtered, saved, setSaved }: { filtered: typeof stories; saved: number[]; setSaved: (value: number[]) => void }) {
  const lead = filtered[0] ?? stories[0];
  return <div className="journal-shell"><header className="journal-header"><div className="journal-logo">知流<span>·</span>DAILY</div><div className="journal-date">2026 年 12 月 30 日<br /><span>星期三 / 第 364 期</span></div><div className="journal-header-action"><button><Search size={17} /></button><button><Bookmark size={17} /></button></div></header><main className="journal-main"><div className="journal-issue"><span>今日精选</span><span>科研 · 产业 · AI Infra</span><span className="journal-issue-line" /></div><section className="journal-lead"><div className="journal-lead-copy"><p className="journal-overline">第一篇 / 模型与基础设施</p><h1>{lead.title}</h1><p className="journal-lead-summary">{lead.summary} {lead.title.includes("半导体") ? "新的计算架构正在重写 AI 产业链的边界。" : "从研究进展到工程落地，今天的信号已经足够清晰。"}</p><div className="journal-lead-meta"><span>IEEE Spectrum</span><span>12月28日</span><span>约 6 分钟</span></div><a href="#read" className="journal-read">阅读全文 <ArrowRight size={17} /></a></div><div className="journal-lead-art"><div className="journal-art-grid" /><div className="journal-art-circle circle-one" /><div className="journal-art-circle circle-two" /><span>01</span></div></section><section className="journal-lower"><div className="journal-section-head"><h2>今天还有</h2><p>按主题阅读剩余 4 条重点动态</p></div><div className="journal-list">{filtered.slice(1, 5).map((story, index) => <article key={story.title} className="journal-item"><span className="journal-item-index">0{index + 2}</span><div><p>{story.category} · {story.source}</p><h3>{story.title}</h3><span>{story.summary}</span></div><button onClick={() => setSaved(saved.includes(index + 1) ? saved.filter((item) => item !== index + 1) : [...saved, index + 1])} aria-label={saved.includes(index + 1) ? "取消收藏" : "收藏"} className={saved.includes(index + 1) ? "saved" : ""}><Bookmark size={17} fill={saved.includes(index + 1) ? "currentColor" : "none"} /></button></article>)}</div></section></main></div>;
}


