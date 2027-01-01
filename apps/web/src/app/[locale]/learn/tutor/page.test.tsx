import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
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
}));
vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    hasConfiguredApi: () => configured.value,
    apiPath: (path: string) => `https://api.example.com${path}`,
    authorizedFetch: (...args: unknown[]) => fetchMock(...args),
  };
});

import TutorPage from "./page";

const analysis = {
  spans: [{ kind: "sentence", text: "This is a very long sentence.", start: 0, end: 30, detail: { words: 6, limit: 10 } }],
  grammar: [{ start: 0, end: 7, rule: "a_vs_an", message_vi: "Dùng an trước nguyên âm.", replacements: ["an apple"], evidence: "a apple" }],
  stats: { word_count: 2, sentence_count: 1, average_sentence_length: 2, type_token_ratio: 1, cefr_distribution: { A1: 1 }, repeated_words: [] },
  engine: "deterministic-rules-v1",
};

describe("AI tutor page", () => {
  afterEach(() => { cleanup(); fetchMock.mockReset(); configured.value = true; vi.unstubAllGlobals(); });

  it("does not call the network when no API is configured", () => {
    configured.value = false;
    vi.stubGlobal("fetch", fetchMock);
    render(<TutorPage />);
    expect(screen.getByRole("heading", { name: /Gia sư AI/ })).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("submits text and renders grounded grammar evidence with an apply-fix control", async () => {
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockResolvedValueOnce({ ok: true, status: 200, json: async () => analysis });
    render(<TutorPage />);
    fireEvent.change(screen.getByLabelText(dictionary.vi.tutorText), { target: { value: "a apple" } });
    fireEvent.click(screen.getByRole("button", { name: dictionary.vi.tutorAnalyze }));
    expect(await screen.findByText("Dùng an trước nguyên âm.")).toBeInTheDocument();
    expect(screen.getByText(dictionary.vi.tutorLongSentence)).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/tutor/text/analyze",
      expect.objectContaining({ method: "POST", cache: "no-store", redirect: "error" }),
    );
    const init = fetchMock.mock.calls[0]?.[1] as RequestInit | undefined;
    const body = JSON.parse(String(init?.body));
    expect(body).toEqual({ text: "a apple", cefr: "B1" });
    fireEvent.click(screen.getByRole("button", { name: new RegExp(dictionary.vi.tutorApplyFix) }));
    await waitFor(() => {
      expect((screen.getByLabelText(dictionary.vi.tutorText) as HTMLTextAreaElement).value).toBe("an apple");
    });
  });

  it("shows the signed-out message instead of pretending success", async () => {
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockResolvedValueOnce({ ok: false, status: 401, json: async () => ({ error: { code: "unauthenticated" } }) });
    render(<TutorPage />);
    fireEvent.change(screen.getByLabelText(dictionary.vi.tutorText), { target: { value: "hello" } });
    fireEvent.click(screen.getByRole("button", { name: dictionary.vi.tutorAnalyze }));
    expect(await screen.findByRole("alert")).toHaveTextContent(dictionary.vi.tutorSignedOut);
  });
});
