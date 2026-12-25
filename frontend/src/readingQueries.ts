import { api } from "./api";
import type { BriefingDetail, BriefingPage, IntelligenceItemDetail, ItemPage } from "./types";

export const PAGE_SIZE = 20;

export function feedQuery(kind = "", states = ["unread"], tags: string[] = [], sort = "newest",
  days = "", source = "", q = "", page = 1) {
  const itemQuery = new URLSearchParams();
  states.forEach((value) => itemQuery.append("state", value));
  tags.forEach((value) => itemQuery.append("tag", value));
  itemQuery.set("sort", sort);
  itemQuery.set("limit", String(PAGE_SIZE));
  itemQuery.set("offset", String((page - 1) * PAGE_SIZE));
  if (q) itemQuery.set("q", q);
  if (kind) itemQuery.set("kind", kind);
  if (days) itemQuery.set("days", days);
  if (source) itemQuery.set("source", source);
  return {
    queryKey: ["items", kind, states, tags, sort, days, source, q, page],
    queryFn: () => api.get<ItemPage>(`/api/items?${itemQuery.toString()}`),
  };
}

export function reportsQuery(kind = "", period = "", q = "", page = 1) {
  const requestParams = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String((page - 1) * PAGE_SIZE) });
  if (kind) requestParams.set("kind", kind);
  if (period) requestParams.set("days", period);
  if (q) requestParams.set("q", q);
  return {
    queryKey: ["briefings", kind, period, q, page],
    queryFn: () => api.get<BriefingPage>(`/api/briefings?${requestParams.toString()}`),
  };
}

export function briefingQuery(id: string) {
  return {
    queryKey: ["briefing", id],
    queryFn: () => api.get<BriefingDetail>(`/api/briefings/${id}`),
  };
}

export function itemQuery(id: string) {
  return {
    queryKey: ["item", id],
    queryFn: () => api.get<IntelligenceItemDetail>(`/api/items/${id}`),
  };
}
