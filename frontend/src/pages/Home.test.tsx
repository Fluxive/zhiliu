import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { Home } from "./Home";

const { get } = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("../api", () => ({ api: { get } }));
afterEach(cleanup);
beforeEach(() => {
  get.mockReset().mockResolvedValue({
    latestBriefing:{id:707,title:"研究日报",createdAt:"2026-12-25T01:00:00Z"},
    items:[{id:1,title:"KVSteer",kind:"paper",source:"arXiv",createdAt:"2026-12-25T01:00:00Z"}]
  });
});
function show() {
  render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false}}})}><Home/></QueryClientProvider>);
}
it("links stories and reports and distinguishes collection dates", async () => {
  show();
  expect((await screen.findByText("KVSteer")).closest("a")?.href).toContain("/items/1");
  expect(get.mock.calls).toEqual([["/api/edition"]]);
  expect(screen.getByText("研究日报").closest("a")?.href).toContain("/reports/707");
  expect(screen.getByText(/收录/)).toBeTruthy();
  expect(screen.queryByText("异常任务")).toBeNull();
});
it("用报告正文主线作为首页简报标题", async () => {
  get.mockResolvedValue({
    latestBriefing: { id: 707, title: "工程进展简报", content: "本期重点是推理引擎和 KV 缓存的工程优化。", createdAt: "2026-12-25T01:00:00Z" },
    items: [],
  });
  show();
  expect(await screen.findByRole("heading", { name: "本期重点是推理引擎和 KV 缓存的工程优化。" })).toBeVisible();
  expect(screen.getByText(/工程进展简报/)).toBeVisible();
});
it("filters by topic", async () => {
  show();
  await userEvent.click(screen.getByText("AI Infra"));
  expect(get).toHaveBeenCalledWith("/api/edition?channel=infra");
});
it("shows an empty edition without losing navigation", async () => {
  get.mockResolvedValue({items:[]});
  show();
  expect(await screen.findByText(/暂无匹配/)).toBeTruthy();
});
