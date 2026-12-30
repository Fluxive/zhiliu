import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../api";

type Config = { baseUrl: string | null; model: string | null; apiKeyConfigured: boolean; apiKeyHint: string | null; status: string; message: string };

export function AiAssistantSettings() {
  const client = useQueryClient();
  const query = useQuery({ queryKey: ["ai-assistant-config"], queryFn: () => api.get<Config>("/api/ai-assistant") });
  const [baseUrl, setBaseUrl] = useState("https://api.openai.com/v1");
  const [model, setModel] = useState("gpt-4o-mini");
  const [apiKey, setApiKey] = useState("");
  const save = useMutation({ mutationFn: () => api.put<Config>("/api/ai-assistant", { baseUrl, model, apiKey }), onSuccess: (next) => { client.setQueryData(["ai-assistant-config"], next); setApiKey(""); } });
  useEffect(() => { if (query.data) { setBaseUrl(query.data.baseUrl ?? "https://api.openai.com/v1"); setModel(query.data.model ?? "gpt-4o-mini"); } }, [query.data]);
  return <section className="hermes-connection ai-settings" aria-label="AI问答助手配置"><div className="hermes-summary"><div><h2><Bot size={19} />文章问答助手</h2><p>在情报和简报页面直接提问，使用你自己的 OpenAI 兼容 API。</p></div><div className="hermes-meta"><span>{query.data?.apiKeyConfigured ? `已配置${query.data.apiKeyHint ?? ""}` : "尚未配置"}</span><span>{query.data?.model ?? model}</span></div></div><form className="ai-settings-form" onSubmit={(event) => { event.preventDefault(); save.mutate(); }}><label>API地址<input value={baseUrl} onChange={(event) => setBaseUrl(event.target.value)} required /></label><label>模型<input value={model} onChange={(event) => setModel(event.target.value)} required /></label><label>API Key<input type="password" value={apiKey} onChange={(event) => setApiKey(event.target.value)} placeholder={query.data?.apiKeyConfigured ? "留空保持原密钥" : "sk-..."} /></label><button className="primary-button" disabled={save.isPending}>{save.isPending ? "保存中" : "保存问答配置"}</button></form>{save.isError && <p className="form-error" role="alert">保存失败，请检查配置</p>}</section>;
}
