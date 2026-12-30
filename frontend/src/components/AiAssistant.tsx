import {
  ActionBarPrimitive,
  AuiIf,
  AssistantRuntimeProvider,
  ComposerPrimitive,
  MessagePrimitive,
  ThreadPrimitive,
  useAuiState,
  useLocalRuntime,
  type ChatModelAdapter,
} from "@assistant-ui/react";
import { Bot, Check, Copy, Pencil, RefreshCw, Send, Settings2, Sparkles, Square, X } from "lucide-react";
import ReactMarkdown from "react-markdown";
import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";

type Config = { baseUrl: string | null; model: string | null; apiKeyConfigured: boolean; apiKeyHint: string | null; status: "unconfigured" | "connected" | "error"; message: string };
type Props = { title: string; context: string; source?: string; compact?: boolean };

function textOf(message: { content: unknown }) {
  if (typeof message.content === "string") return message.content;
  if (!Array.isArray(message.content)) return "";
  return message.content.filter((part): part is { type: "text"; text: string } => Boolean(part && typeof part === "object" && (part as { type?: unknown }).type === "text")).map((part) => part.text).join("\n");
}

function AssistantText({ text }: { text: string }) {
  return <div className="aui-markdown"><ReactMarkdown>{text}</ReactMarkdown></div>;
}

function MessageActions() {
  const copied = useAuiState((state) => state.message.isCopied);
  return <ActionBarPrimitive.Root hideWhenRunning className="aui-message-actions"><ActionBarPrimitive.Copy asChild><button type="button" aria-label="复制回答" title="复制回答">{copied ? <Check size={14} /> : <Copy size={14} />}</button></ActionBarPrimitive.Copy><ActionBarPrimitive.Reload asChild><button type="button" aria-label="重新生成" title="重新生成"><RefreshCw size={14} /></button></ActionBarPrimitive.Reload></ActionBarPrimitive.Root>;
}

function AssistantMessage() {
  const role = useAuiState((state) => state.message.role);
  return <MessagePrimitive.Root className={`aui-message aui-message-${role}`}><div className="aui-message-avatar" aria-hidden="true">{role === "assistant" ? <Bot size={15} /> : "你"}</div><div className="aui-message-column"><div className="aui-message-body"><MessagePrimitive.Parts components={{ Text: AssistantText }} /></div>{role === "assistant" && <MessageActions />}{role === "user" && <ActionBarPrimitive.Edit asChild><button className="aui-message-edit" type="button" aria-label="编辑问题" title="编辑问题"><Pencil size={14} /></button></ActionBarPrimitive.Edit>}</div></MessagePrimitive.Root>;
}

function AssistantThread() {
  return <ThreadPrimitive.Root className="aui-thread"><ThreadPrimitive.Viewport className="aui-thread-viewport"><ThreadPrimitive.Empty><div className="aui-thread-empty"><Sparkles size={18} /><strong>开始理解这篇内容</strong><span>可以问贡献、方法、数据、局限，或让助手解释术语。</span></div></ThreadPrimitive.Empty><ThreadPrimitive.Messages>{() => <AssistantMessage />}</ThreadPrimitive.Messages><ThreadPrimitive.ViewportFooter className="aui-thread-footer"><ComposerPrimitive.Root className="aui-composer"><ComposerPrimitive.Input aria-label="向文章提问" placeholder="问问这篇内容……" /><AuiIf condition={(state) => state.composer.canCancel}><ComposerPrimitive.Cancel asChild><button type="button" aria-label="停止生成" title="停止生成" className="aui-composer-stop"><Square size={15} /></button></ComposerPrimitive.Cancel></AuiIf><AuiIf condition={(state) => !state.composer.canCancel}><ComposerPrimitive.Send asChild><button type="button" aria-label="发送问题" title="发送问题"><Send size={16} /></button></ComposerPrimitive.Send></AuiIf></ComposerPrimitive.Root><small>回答仅基于当前文章上下文，重要结论请打开原文核对</small></ThreadPrimitive.ViewportFooter></ThreadPrimitive.Viewport></ThreadPrimitive.Root>;
}

export function AiAssistant({ title, context, source = "", compact = false }: Props) {
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const [configOpen, setConfigOpen] = useState(false);
  const [baseUrl, setBaseUrl] = useState("");
  const [model, setModel] = useState("");
  const [apiKey, setApiKey] = useState("");
  const config = useQuery({ queryKey: ["ai-assistant-config"], queryFn: () => api.get<Config>("/api/ai-assistant"), enabled: open });
  const save = useMutation({ mutationFn: () => api.put<Config>("/api/ai-assistant", { baseUrl, model, apiKey }), onSuccess: (next) => { client.setQueryData(["ai-assistant-config"], next); setApiKey(""); setConfigOpen(false); } });
  const adapter = useMemo<ChatModelAdapter>(() => ({ async run({ messages, abortSignal }) { const lastUser = [...messages].reverse().find((message) => message.role === "user"); const question = lastUser ? textOf(lastUser) : ""; if (!question.trim()) throw new Error("请输入问题"); const response = await fetch("/api/ai-assistant/chat", { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question, contextTitle: title, contextText: context, contextSource: source }), signal: abortSignal }); const payload = await response.json().catch(() => null); if (!response.ok) throw new Error(payload?.detail ?? "问答请求失败"); return { content: [{ type: "text", text: payload.answer }] }; } }), [context, source, title]);
  const runtime = useLocalRuntime(adapter);
  return <section className={`ai-assistant ${compact ? "compact" : ""}`} aria-label="文章问答助手">{!open ? <button className="ai-assistant-trigger" type="button" onClick={() => setOpen(true)}><Sparkles size={17} />问问这篇内容</button> : <div className="ai-assistant-panel"><div className="ai-assistant-head"><div><span className="ai-assistant-kicker"><Bot size={15} />assistant-ui 文章问答</span><strong>围绕当前内容继续追问</strong></div><div className="ai-assistant-head-actions"><button type="button" aria-label="配置问答API" onClick={() => setConfigOpen((value) => !value)}><Settings2 size={16} /></button><button type="button" aria-label="关闭问答助手" onClick={() => setOpen(false)}><X size={17} /></button></div></div>{configOpen && <form className="ai-assistant-config" onSubmit={(event) => { event.preventDefault(); save.mutate(); }}><label>OpenAI兼容API地址<input value={baseUrl || config.data?.baseUrl || "https://api.openai.com/v1"} onChange={(event) => setBaseUrl(event.target.value)} required /></label><label>模型名<input value={model || config.data?.model || "gpt-4o-mini"} onChange={(event) => setModel(event.target.value)} required /></label><label>API Key<input type="password" value={apiKey} onChange={(event) => setApiKey(event.target.value)} placeholder={config.data?.apiKeyConfigured ? `已配置${config.data.apiKeyHint ?? ""}，留空保持不变` : "sk-..."} /></label><button className="secondary-compact" type="submit" disabled={save.isPending}>{save.isPending ? "保存中" : "保存配置"}</button></form>}{!config.data?.apiKeyConfigured && <p className="ai-assistant-hint">先在设置中填入 OpenAI 兼容 API，或点击右上角配置。</p>}<AssistantRuntimeProvider runtime={runtime}><AssistantThread /></AssistantRuntimeProvider></div>}</section>;
}

