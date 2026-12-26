import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { Jobs } from "./Jobs";

const get = vi.hoisted(() => vi.fn());
vi.mock("../api", () => ({ api: { get } }));

const job = {
  id: "42", source: "nowcoder", url: "https://www.nowcoder.com/jobs/detail/42", title: "推理工程师",
  salary: "300元/天", location: "西安", company: "示例", education: "本科", updatedAt: "2026-12-23",
  matchExcerpt: { before: "熟悉 ", term: "GPU", after: " 编程" },
};
const page = { items: [job], total: 1, partialSources: [], fetchedAt: "2026-12-26T12:10:00Z" };

beforeEach(() => {
  window.history.pushState({}, "", "/jobs?q=GPU&location=西安&source=nowcoder");
  get.mockReset().mockImplementation((url: string) => Promise.resolve(url.includes("/nowcoder/42")
    ? { description: "开发推理引擎", requirements: "熟悉 GPU 编程" } : page));
});
afterEach(cleanup);

function renderJobs() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><Jobs /></QueryClientProvider>);
}

it("显示薪资、更新日期和 JD 匹配片段，展开才读取完整要求", async () => {
  renderJobs();
  expect(await screen.findByText("300元/天")).toBeVisible();
  expect(screen.getByText("2026-12-23 更新")).toBeVisible();
  expect(screen.getByText("GPU", { selector: "mark" })).toBeVisible();
  expect(screen.getByRole("link", { name: "原始职位" })).toHaveAttribute("href", job.url);
  expect(get).toHaveBeenCalledTimes(1);
  await userEvent.click(screen.getByRole("button", { name: "查看 JD" }));
  expect(await screen.findByText("开发推理引擎")).toBeVisible();
  expect(screen.getByText("熟悉 GPU 编程")).toBeVisible();
  expect(get).toHaveBeenLastCalledWith("/api/jobs/nowcoder/42");
  await userEvent.click(screen.getByRole("button", { name: "收起 JD" }));
  expect(screen.getByText("开发推理引擎")).not.toBeVisible();
});

it("平台、地点、职位名和薪资筛选可带入草稿，清空后不会残留", async () => {
  renderJobs();
  await screen.findByText(job.title);
  await userEvent.click(screen.getByLabelText("只看有薪资"));
  await userEvent.click(screen.getByLabelText("只搜职位名"));
  await waitFor(() => expect(get.mock.lastCall?.[0]).toContain("titleOnly=true"));
  const search = new URL(get.mock.lastCall![0], location.origin);
  expect(search.searchParams.get("paid")).toBe("true");
  const preset = new URL(screen.getByRole("link", { name: "订阅岗位" }).getAttribute("href")!, location.origin);
  expect(Object.fromEntries(preset.searchParams)).toEqual({
    preset: "job-radar", q: "GPU", location: "西安", platform: "牛客", titleOnly: "true", paid: "true",
  });
  const boss = new URL(screen.getByRole("link", { name: "BOSS 直聘" }).getAttribute("href")!);
  expect(boss.searchParams.get("query")).toBe("GPU 西安");
  await userEvent.click(screen.getByRole("button", { name: "清空" }));
  expect(screen.getByLabelText("招聘平台")).toHaveValue("");
  expect(screen.getByLabelText("只搜职位名")).not.toBeChecked();
  expect(screen.getByLabelText("只看有薪资")).not.toBeChecked();
  expect(screen.getByLabelText("工作地点")).toHaveValue("");
});

it("实习和正式岗位使用清晰的双段切换并保留链接状态", async () => {
  renderJobs();
  await screen.findByText(job.title);
  expect(screen.getByLabelText("正式岗位")).toBeChecked();
  expect(screen.getByLabelText("实习岗位")).toBeChecked();
  await userEvent.click(screen.getByLabelText("正式岗位"));
  await waitFor(() => expect(get.mock.lastCall?.[0]).toContain("employment=intern"));
  expect(screen.getByLabelText("正式岗位")).not.toBeChecked();
  expect(screen.getByLabelText("实习岗位")).toBeChecked();
  await userEvent.click(screen.getByLabelText("正式岗位"));
  await waitFor(() => expect(get.mock.lastCall?.[0]).toBeTruthy());
  expect(screen.getByLabelText("正式岗位")).toBeChecked();
  expect(screen.getByLabelText("实习岗位")).toBeChecked();
  const preset = new URL(screen.getByRole("link", { name: "订阅岗位" }).getAttribute("href")!, location.origin);
  expect(preset.searchParams.get("employment")).toBeNull();
});

it("平台无可用数据时不会显示正常的空结果，详情读取失败时仍可去原站", async () => {
  get.mockResolvedValueOnce({ items: [], total: 0, partialSources: ["牛客"], fetchedAt: null });
  renderJobs();
  expect(await screen.findByText("职位源暂时不可用")).toBeVisible();
  expect(screen.queryByText(/没有匹配岗位/)).toBeNull();
  get.mockResolvedValueOnce({ ...page, items: [{ ...job, salary: null }] }).mockRejectedValueOnce(new Error("timeout"));
  await userEvent.click(screen.getByRole("button", { name: "清空" }));
  expect(await screen.findByText("薪资未披露")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "查看 JD" }));
  expect(await screen.findByRole("link", { name: "原站查看" })).toHaveAttribute("href", job.url);
});
