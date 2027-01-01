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

import WritingStudio from "./page";

describe("writing quick check falls back to the core rule engine", () => {
  afterEach(() => { cleanup(); fetchMock.mockReset(); configured.value = true; vi.unstubAllGlobals(); });

  it("renders grammar matches returned by the core API local_rules check", async () => {
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockImplementation(async (path: string) => {
      if (String(path).includes("/services/writing/readiness")) {
        return { ok: true, status: 200, json: async () => ({ available: false, service: "writing", capabilities: [{ name: "writing", available: false, state: "unconfigured" }] }) };
      }
      if (String(path).includes("/api/v1/writing/quick-check")) {
        return { ok: true, status: 200, json: async () => ({
          matches: [{ offset: 0, length: 7, message: "Dùng \"an\" trước nguyên âm, \"a\" trước phụ âm.", rule_id: "core.a_vs_an", replacements: ["an apple"] }],
          stats: { word_count: 2, sentence_count: 1, average_sentence_length: 2, type_token_ratio: 1, cefr_distribution: { A1: 1 }, repeated_words: [] },
          grammar: { available: true, code: "local_rules", message: "Checked by the core API deterministic rules (not LanguageTool)." },
        }) };
      }
      return { ok: false, status: 404, json: async () => ({}) };
    });
    render(<WritingStudio />);
    fireEvent.change(screen.getByLabelText(dictionary.vi.writingDraft), { target: { value: "a apple" } });
    const quickButton = screen.getByRole("button", { name: dictionary.vi.writingQuick });
    expect(quickButton).not.toBeDisabled();
    fireEvent.click(quickButton);
    expect(await screen.findByText(/Dùng .*an.* trước nguyên âm/)).toBeInTheDocument();
    const call = fetchMock.mock.calls.find(([path]) => String(path).includes("/api/v1/writing/quick-check"));
    expect(call).toBeTruthy();
  });
});
