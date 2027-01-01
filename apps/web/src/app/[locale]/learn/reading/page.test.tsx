import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import dictionary from "@/messages";

const fetchMock = vi.fn();
const configured = { value: true };

vi.mock("next-intl", () => ({
  NextIntlClientProvider: ({ children }: { children: React.ReactNode }) => children,
  useTranslations: () => (key: keyof typeof dictionary.vi) => dictionary.vi[key],
}));
vi.mock("@/i18n/navigation", () => ({
  Link: ({ href, children, ...props }: { href: string; children: React.ReactNode }) => <a href={href} {...props}>{children}</a>,
  useRouter: () => ({ push: vi.fn() }),
}));
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams() }));
vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    hasConfiguredApi: () => configured.value,
    apiPath: (path: string) => `https://api.example.com${path}`,
    authorizedFetch: (...args: unknown[]) => fetchMock(...args),
  };
});

import ReadingLibrary from "./page";

describe("public reading library", () => {
  afterEach(() => { cleanup(); fetchMock.mockReset(); configured.value = true; vi.unstubAllGlobals(); });

  it("loads the public catalog without triggering a session refresh", async () => {
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockResolvedValueOnce({
      ok: true, status: 200,
      json: async () => ({ items: [{ id: "reading-1", title: "A Quiet Morning", topic: "A Quiet Morning", level: "A2" }] }),
    });
    render(<ReadingLibrary />);
    expect(await screen.findByRole("heading", { name: "A Quiet Morning" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: new RegExp(dictionary.vi.openReading) })).toHaveAttribute(
      "href", "/learn/reading?lesson=reading-1",
    );
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock).toHaveBeenCalledWith(
      "https://api.example.com/api/v1/reading?commercial_safe=true",
      expect.objectContaining({ credentials: "omit" }),
    );
  });

  it("keeps the preview notice when the public catalog has no items", async () => {
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockResolvedValueOnce({ ok: true, status: 200, json: async () => ({ items: [] }) });
    render(<ReadingLibrary />);
    expect(await screen.findByText(dictionary.vi.readingMissing)).toBeInTheDocument();
  });

  it("loads the next page only after the user asks for more", async () => {
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockResolvedValueOnce({ ok: true, status: 200, json: async () => ({ items: [{ id: "reading-1", title: "First", topic: "First", level: "A2" }], total: 3 }) });
    render(<ReadingLibrary />);
    expect(await screen.findByRole("heading", { name: "First" })).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    fetchMock.mockResolvedValueOnce({ ok: true, status: 200, json: async () => ({ items: [{ id: "reading-2", title: "Second", topic: "Second", level: "B1" }, { id: "reading-3", title: "Third", topic: "Third", level: "C1" }], total: 3 }) });
    fireEvent.click(screen.getByRole("button", { name: dictionary.vi.readingLoadMore }));
    expect(await screen.findByRole("heading", { name: "Second" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Third" })).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(fetchMock.mock.calls[1]?.[0]).toContain("offset=50");
    expect(fetchMock.mock.calls[1]?.[0]).toContain("limit=50");
  });
});
