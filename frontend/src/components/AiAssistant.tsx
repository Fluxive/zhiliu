import { AssistantRuntimeProvider, useLocalRuntime, type ChatModelAdapter } from "@assistant-ui/react";
import { useMemo } from "react";
import { AssistantModal } from "./assistant-ui/elements/assistant-modal.aui";

type Props = { title: string; context: string; source?: string; compact?: boolean };

function textOf(message: { content: unknown }) {
  if (typeof message.content === "string") return message.content;
  if (!Array.isArray(message.content)) return "";
  return message.content
    .filter((part): part is { type: "text"; text: string } => Boolean(part && typeof part === "object" && (part as { type?: unknown }).type === "text"))
    .map((part) => part.text)
    .join("\n");
}

export function AiAssistant({ title, context, source = "" }: Props) {
  const adapter = useMemo<ChatModelAdapter>(() => ({
    async run({ messages, abortSignal }) {
      const lastUser = [...messages].reverse().find((message) => message.role === "user");
      const question = lastUser ? textOf(lastUser) : "";
      if (!question.trim()) throw new Error("请输入问题");
      const response = await fetch("/api/ai-assistant/chat", {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question, contextTitle: title, contextText: context, contextSource: source }),
        signal: abortSignal,
      });
      const payload = await response.json().catch(() => null);
      if (!response.ok) throw new Error(payload?.detail ?? "问答请求失败");
      return { content: [{ type: "text", text: payload.answer }] };
    },
  }), [context, source, title]);
  const runtime = useLocalRuntime(adapter);
  return <AssistantRuntimeProvider runtime={runtime}><AssistantModal title={source && source !== "知流" ? "文章问答" : "知流助手"} /></AssistantRuntimeProvider>;
}
