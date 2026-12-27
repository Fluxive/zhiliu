import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";

import { App } from "./App";

vi.mock("./pages/ItemDetail", () => ({ ItemDetail: () => <p>情报详情内容</p> }));
vi.mock("./pages/BriefingDetail", () => ({ BriefingDetail: () => <p>报告详情内容</p> }));
vi.mock("./pages/TraceDetail", () => ({ TraceDetail: () => <p>处理链路内容</p> }));

afterEach(cleanup);

function renderApp(path: string) {
  window.history.pushState({}, "", path);
  return render(<QueryClientProvider client={new QueryClient()}><App /></QueryClientProvider>);
}

test("直接显示应用，即使地址为/login", () => {
  renderApp("/login");
  expect(screen.getByRole("heading", { name: "最新动态" })).toBeVisible();
  expect(screen.queryByText("登录")).not.toBeInTheDocument();
});

test("情报详情路由显示正确顶栏标题", async () => {
  renderApp("/items/1?from=%2Ffeed%3Fstate%3Dunread");
  expect(screen.getByRole("heading", { name: "情报详情" })).toBeVisible();
  expect(await screen.findByText("情报详情内容")).toBeVisible();
  expect(screen.getByRole("link", { name: "返回上一列表" })).toHaveAttribute("href", "/feed?state=unread");
  expect(document.title).toBe("情报详情 · 知流");
});

test("报告详情路由显示正确顶栏标题", async () => {
  renderApp("/reports/1");
  expect(screen.getByRole("heading", { name: "报告详情" })).toBeVisible();
  expect(await screen.findByText("报告详情内容")).toBeVisible();
});

test.each(["/items/1", "/reports/1", "/traces/1"])("详情页隐藏会覆盖内容的手机底部导航：%s", (path) => {
  renderApp(path);
  expect(screen.queryByRole("navigation", { name: "主导航" })).not.toBeInTheDocument();
});

test("筛选参数不影响顶栏和页签标题", () => {
  renderApp("/feed?state=saved&q=Agent");
  expect(screen.getByRole("heading", { name: "情报库" })).toBeVisible();
  expect(document.title).toBe("情报库 · 知流");
});

test("报告页使用涵盖微信整理和订阅产出的通用标题", () => {
  renderApp("/reports");
  expect(screen.getByRole("heading", { name: "简报" })).toBeVisible();
  expect(document.title).toBe("简报 · 知流");
});

test("Hermes运行视图使用对应顶栏标题", () => {
  renderApp("/settings?view=runtime");
  expect(screen.getByRole("heading", { name: "Hermes与运行", level: 1 })).toBeVisible();
  expect(document.title).toBe("Hermes与运行 · 知流");
});

test("详情页拒绝跨站返回地址", () => {
  renderApp("/reports/1?from=https%3A%2F%2Fevil.example");
  expect(screen.getByRole("link", { name: "返回上一列表" })).toHaveAttribute("href", "/reports");
});

test("处理链路顶栏返回发起追踪的内容详情", () => {
  renderApp("/traces/7?from=%2Fitems%2F9");
  expect(screen.getByRole("link", { name: "返回上一列表" })).toHaveAttribute("href", "/items/9");
  expect(screen.queryByRole("link", { name: "返回内容详情" })).not.toBeInTheDocument();
});

test("提供键盘跳转正文入口", () => {
  renderApp("/");
  expect(screen.getByRole("link", { name: "跳到主要内容" })).toHaveAttribute("href", "#main-content");
  expect(document.querySelector("main")).toHaveAttribute("id", "main-content");
});

test.each([["/tasks", "任务收件箱"], ["/quality", "内容质量"]])("管理页仍可直接访问 %s", (path, title) => {
  renderApp(path);
  expect(screen.getByRole("heading", { name: title, level: 1 })).toBeVisible();
});

test.each([["/", "最新动态"], ["/feed", "情报库"], ["/reports", "简报"]])("手机主导航高亮当前阅读入口 %s", (path, name) => {
  renderApp(path);
  const link = within(screen.getByRole("navigation", { name: "主导航" })).getByRole("link", { name });
  expect(link).toHaveAttribute("href", path);
  expect(link).toHaveAttribute("aria-current", "page");
});

test("路由切换后把键盘焦点移到主要内容", async () => {
  renderApp("/");
  await userEvent.click(within(screen.getByRole("navigation", { name: "桌面导航" })).getByRole("link", { name: "简报" }));
  await waitFor(() => expect(document.getElementById("main-content")).toHaveFocus());
});

test("桌面品牌可返回首页", () => {
  renderApp("/feed");
  expect(screen.getByRole("link", { name: "知流首页" })).toHaveAttribute("href", "/");
});

test("聚焦简报时只预读一次，点击复用相同查询", async () => {
  const client = new QueryClient({ defaultOptions: { queries: { staleTime: 30_000, retry: false } } });
  const read = vi.spyOn((await import("./api")).api, "get").mockImplementation(async path =>
    path.startsWith("/api/briefings?") ? {items: [], total: 0} : {items: []});
  try {
    window.history.pushState({}, "", "/");
    render(<QueryClientProvider client={client}><App /></QueryClientProvider>);
    const link = within(screen.getByRole("navigation", { name: "桌面导航" })).getByRole("link", { name: "简报" });
    link.focus();
    const calls = () => read.mock.calls.filter(([url]) => url.startsWith("/api/briefings?"));
    expect(calls()).toHaveLength(1);
    await userEvent.click(link);
    expect(await screen.findByText("0份报告")).toBeVisible();
    expect(calls()).toHaveLength(1);
  } finally {
    read.mockRestore();
  }
});
