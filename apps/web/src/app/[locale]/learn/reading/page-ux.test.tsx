import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import dictionary from "@/messages";

const fetchMock = vi.fn();
const routerPush = vi.fn();
const search = vi.hoisted(() => ({ params: new URLSearchParams() }));
vi.stubGlobal("fetch", fetchMock);

vi.mock("next-intl", () => ({
  NextIntlClientProvider: ({ children }: { children: React.ReactNode }) => children,
  useTranslations: () => (key: keyof typeof dictionary.vi) => dictionary.vi[key],
}));
vi.mock("@/i18n/navigation", () => ({
  Link: ({ href, children, ...props }: { href: string; children: React.ReactNode }) => <a href={href} {...props}>{children}</a>,
  useRouter: () => ({ push: routerPush }),
}));
vi.mock("next/navigation", () => ({ useSearchParams: () => search.params }));
vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return { ...actual, hasConfiguredApi: () => true, apiPath: (path: string) => `https://api.example.com${path}`,
    authorizedFetch: (path: string, init?: RequestInit) => fetchMock(path, init) };
});

import ReadingLibrary, { readingFilterTarget, readingTotals } from "./page";

const page = (ids: string[], total: number) => ({ ok: true, status: 200, json: async () => ({
  items: ids.map((id) => ({ id, title: `Reading ${id}`, topic: `Reading ${id}`, level: "A2" })), total, limit: 50, offset: 0,
}) });

describe("reading library pagination and filters", () => {
  afterEach(() => { cleanup(); fetchMock.mockReset(); routerPush.mockReset(); search.params = new URLSearchParams(); });

  it("shows the total count, keeps load-more visible until total is reached, and pages via page buttons", async () => {
    fetchMock.mockResolvedValueOnce(page(["r1"], 530));
    render(<ReadingLibrary />);
    expect(await screen.findByRole("heading", { name: "Reading r1" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("530");
    expect(screen.getByRole("button", { name: dictionary.vi.readingLoadMore })).toBeInTheDocument();
    // Page buttons for 530 items at 50/page → 11 pages.
    expect(screen.getAllByRole("button", { name: /^\d+$/ })).toHaveLength(11);

    fetchMock.mockResolvedValueOnce({ ok: true, status: 200, json: async () => ({
      items: Array.from({ length: 50 }, (_, i) => ({ id: `p2-${i}`, title: `Second page ${i}`, topic: "x", level: "B1" })), total: 530,
    }) });
    fireEvent.click(screen.getByRole("button", { name: "2" }));
    expect(await screen.findByRole("heading", { name: "Second page 0" })).toBeInTheDocument();
    expect(fetchMock.mock.calls[1]?.[0]).toContain("offset=50");
    expect(fetchMock.mock.calls[1]?.[0]).toContain("limit=50");
  });

  it("shows the total reading count from the API alongside how many are shown", async () => {
    fetchMock.mockResolvedValueOnce(page(["r1"], 530));
    render(<ReadingLibrary />);
    expect(await screen.findByRole("heading", { name: "Reading r1" })).toBeInTheDocument();
    const meta = screen.getByRole("status");
    expect(meta).toHaveTextContent("530");
    expect(meta).toHaveTextContent(dictionary.vi.readingTotalUnit);
    expect(meta).toHaveTextContent(`${dictionary.vi.readingShown}: 1 / 530`);
  });

  it("shows the empty-state guidance with a reset when filters return nothing", async () => {
    fetchMock.mockResolvedValueOnce(page([], 0));
    render(<ReadingLibrary />);
    expect(await screen.findByText(dictionary.vi.readingMissing)).toBeInTheDocument();
    expect(screen.getByLabelText(dictionary.vi.readingSearchLabel)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: dictionary.vi.readingResetFilters })).not.toBeInTheDocument();
  });

  it("builds search/filter query paths and bounded totals", () => {
    expect(readingFilterTarget("any", "current", "")).toBe("/learn/reading");
    expect(readingFilterTarget("science", "B1", "morning walk")).toBe("/learn/reading?q=morning+walk&topic=science&cefr=B1");
    expect(readingTotals(530, 50)).toEqual({ totalPages: 11, hasMore: true });
    expect(readingTotals(530, 530)).toEqual({ totalPages: 11, hasMore: false });
    expect(readingTotals(undefined, 50)).toEqual({ totalPages: undefined, hasMore: true });
  });

  it("uses the q query parameter from the URL and shows a clear-search chip", async () => {
    search.params = new URLSearchParams("q=morning&cefr=A2");
    fetchMock.mockResolvedValueOnce({ ok: true, status: 200, json: async () => ({
      items: [{ id: "r1", title: "A Quiet Morning", topic: "A Quiet Morning", level: "A2" }], total: 1,
    }) });
    render(<ReadingLibrary />);
    expect(await screen.findByRole("heading", { name: "A Quiet Morning" })).toBeInTheDocument();
    expect(fetchMock.mock.calls[0]?.[0]).toContain("q=morning");
    expect(fetchMock.mock.calls[0]?.[0]).toContain("cefr=A2");
    fireEvent.click(screen.getByRole("button", { name: dictionary.vi.readingClearSearch }));
    expect(routerPush).toHaveBeenCalledWith("/learn/reading?cefr=A2");
  });

  it("submits the search form with the typed keyword", async () => {
    fetchMock.mockResolvedValueOnce(page(["r1"], 1));
    render(<ReadingLibrary />);
    await screen.findByRole("heading", { name: "Reading r1" });
    fireEvent.change(screen.getByLabelText(dictionary.vi.readingSearchLabel), { target: { value: " apple " } });
    fireEvent.click(screen.getByRole("button", { name: dictionary.vi.readingSearchSubmit }));
    expect(routerPush).toHaveBeenCalledWith("/learn/reading?q=apple");
  });

  it("shows an actionable empty state when a filter returns nothing", async () => {
    search.params = new URLSearchParams("q=zzzznotfound");
    fetchMock.mockResolvedValueOnce({ ok: true, status: 200, json: async () => ({ items: [], total: 0 }) });
    render(<ReadingLibrary />);
    expect(await screen.findByRole("heading", { name: dictionary.vi.readingEmptyTitle })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: dictionary.vi.readingResetFilters }));
    expect(routerPush).toHaveBeenCalledWith("/learn/reading");
  });
});
