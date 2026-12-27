import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { Home } from "./Home";

const { get } = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("../api", () => ({ api: { get } }));
afterEach(cleanup);
beforeEach(() => {
  get.mockReset().mockImplementation((path: string) => Promise.resolve(path === "/api/overview" ? {
    latestBriefing:{id:707,title:"研究日报",createdAt:"2026-12-25T01:00:00Z"},
    items:[{id:1,title:"KVSteer",kind:"paper",source:"arXiv",createdAt:"2026-12-25T01:00:00Z"}],
    channels:{paper:[{id:1,title:"KVSteer",kind:"paper",source:"arXiv",createdAt:"2026-12-25T01:00:00Z"}],news:[],models:[],infra:[]},
  } : {
    latestBriefing:{id:707,title:"研究日报",createdAt:"2026-12-25T01:00:00Z"},
    items:[{id:1,title:"KVSteer",kind:"paper",source:"arXiv",createdAt:"2026-12-25T01:00:00Z"}]
  }));
});
function show() {
  render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false}}})}><Home/></QueryClientProvider>);
}
it("links stories and reports and distinguishes collection dates", async () => {
  show();
  expect((await screen.findAllByText("KVSteer"))[0].closest("a")?.href).toContain("/items/1");
  expect(get.mock.calls).toContainEqual(["/api/overview"]);
  expect(screen.getByText("研究日报").closest("a")?.href).toContain("/reports/707");
  expect(screen.getByText(/收录/)).toBeTruthy();
  expect(screen.queryByText("异常任务")).toBeNull();
});
it("用报告正文主线作为首页简报标题", async () => {
  get.mockImplementation((path: string) => Promise.resolve(path === "/api/overview" ? {
    latestBriefing: { id: 707, title: "工程进展与开源项目简报（2026-12-27）", content: "过去48小时（北京时间 12月25日12:00 至 12月27日12:00）正值假期。\n\n## 开源模型：能力差距缩小\n\n## 安全：控制台高危漏洞", createdAt: "2026-12-25T01:00:00Z" },
    items: [],
    channels:{paper:[],news:[],models:[],infra:[]},
  } : {items:[]}));
  show();
  expect(await screen.findByRole("heading", { name: "开源模型：能力差距缩小 / 安全：控制台高危漏洞" })).toBeVisible();
  expect(screen.queryByText(/工程进展与开源项目/)).toBeNull();
});
it("filters by topic", async () => {
  show();
  await userEvent.click(screen.getByRole("button", {name:"AI Infra"}));
  expect(get).toHaveBeenCalledWith("/api/edition?channel=infra");
});
it("provides a model updates channel", async () => {
  show();
  await userEvent.click(screen.getByRole("button", {name:"模型动态"}));
  expect(get).toHaveBeenCalledWith("/api/edition?channel=models");
});
it("shows an empty edition without losing navigation", async () => {
  get.mockImplementation((path: string) => Promise.resolve(path === "/api/overview" ? {items:[], channels:{paper:[],news:[],models:[],infra:[]}} : {items:[]}));
  show();
  expect(await screen.findAllByText(/暂时没有新增内容/)).not.toHaveLength(0);
});
