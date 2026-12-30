import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, ChevronDown, LoaderCircle, Send, Settings2, Sparkles, X } from "lucide-react";
import { FormEvent, useEffect, useState } from "react";

import { api } from "../api";

type Config = {
  baseUrl: string | null;
  model: string | null;
  apiKeyConfigured: boolean;
  apiKeyHint: string | null;
  status: "unconfigured" | "connected" | "error";
  message: string;
};

type Props = { title: string; context: string; source?: string; compact?: boolean };

export function AiAssistant({ title, context, source = "", compact = false }: Props) {
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const [configOpen, setConfigOpen] = useState(false);
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [model, setModel] = useState("");
  const [apiKey, setApiKey] = useState("");
  const config = useQuery({ queryKey: ["ai-assistant-config"], queryFn: () => api.get<Config>("/api/ai-assistant"), enabled: open });
  const save = useMutation({
    mutationFn: () => api.put<Config>("/api/ai-assistant", { baseUrl, model, apiKey }),
    onSuccess: (next) => { client.setQueryData(["ai-assistant-config"], next); setApiKey(""); setConfigOpen(false); },
  });
  const chat = useMutation({
    mutationFn: () => api.post<{ answer: string; model: string }>("/api/ai-assistant/chat", { question, contextTitle: title, contextText: context, contextSource: source }),
    onSuccess: (result) => setAnswer(result.answer),
  });

  useEffect(() => {
    if (!config.data) return;
    setBaseUrl(config.data.baseUrl ?? "https://api.openai.com/v1");
    setModel(config.data.model ?? "gpt-4o-mini");
  }, [config.data]);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (question.trim() && !chat.isPending) chat.mutate();
  }

  return (
    <section className={`ai-assistant ${compact ? "compact" : ""}`} aria-label="文章问答助手">
      {!open ? (
        <button className="ai-assistant-trigger" type="button" onClick={() => setOpen(true)}><Sparkles size={17} />问问这篇内容</button>
      ) : <>
        <div className="ai-assistant-head"><div><span className="ai-assistant-kicker"><Bot size={15} />文章问答</span><strong>看不懂的地方，直接问</strong></div><div className="ai-assistant-head-actions"><button type="button" aria-label="配置问答API" onClick={() => setConfigOpen((value) => !value)}><Settings2 size={16} /></button><button type="button" aria-label="关闭问答助手" onClick={() => setOpen(false)}><X size={17} /></button></div></div>
        {configOpen && <form className="ai-assistant-config" onSubmit={(event) => { event.preventDefault(); save.mutate(); }}>
          <label>OpenAI兼容API地址<input value={baseUrl} onChange={(event) => setBaseUrl(event.target.value)} placeholder="https://api.openai.com/v1" required /></label>
          <label>模型名<input value={model} onChange={(event) => setModel(event.target.value)} placeholder="gpt-4o-mini" required /></label>
          <label>API Key<input type="password" value={apiKey} onChange={(event) => setApiKey(event.target.value)} placeholder={config.data?.apiKeyConfigured ? `已配置${config.data.apiKeyHint ?? ""}，留空保持不变` : "sk-..."} /></label>
          <button className="secondary-compact" type="submit" disabled={save.isPending}>{save.isPending ? "保存中" : "保存配置"}</button>
          {save.isError && <p className="form-error" role="alert">配置保存失败，请检查地址和模型名</p>}
        </form>}
        {!config.data?.apiKeyConfigured && <p className="ai-assistant-hint">先点右上角设置，填入你的 OpenAI 兼容 API。</p>}
        <form className="ai-assistant-form" onSubmit={submit}><textarea aria-label="向文章提问" value={question} onChange={(event) => setQuestion(event.target.value)} placeholder="例如：这项工作的核心贡献是什么？它解决了什么问题？" rows={2} /><button className="primary-compact" type="submit" disabled={!question.trim() || chat.isPending || !config.data?.apiKeyConfigured}>{chat.isPending ? <LoaderCircle className="spin" size={16} /> : <Send size={16} />}提问</button></form>
        {chat.isError && <p className="form-error" role="alert">{chat.error.message}</p>}
        {answer && <div className="ai-assistant-answer"><div><Bot size={16} /><strong>回答</strong></div><p>{answer}</p><button className="ai-assistant-clear" type="button" onClick={() => setAnswer("")}><ChevronDown size={15} />收起回答</button></div>}
      </>}
    </section>
  );
}
