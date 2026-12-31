import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import dictionary from "@/messages";

const authorizedFetch = vi.fn();
const configured = { value: true };
const questionResponse = {
  question: { id: "q1", level: "B1", prompt: "Choose the best option.", choices: ["one", "two"] },
  position: 1, total: 2,
};

vi.mock("next-intl", () => ({
  NextIntlClientProvider: ({ children }: { children: React.ReactNode }) => children,
  useTranslations: () => (key: keyof typeof dictionary.vi) => dictionary.vi[key],
}));
vi.mock("@/i18n/navigation", () => ({
  Link: ({ children, href, ...props }: { children: React.ReactNode; href: string }) => <a href={href} {...props}>{children}</a>,
  usePathname: () => "/",
  useRouter: () => ({ push: vi.fn() }),
}));
vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return { ...actual, hasConfiguredApi: () => configured.value, authorizedFetch: (...args: unknown[]) => authorizedFetch(...args) };
});

import Placement from "./page";

function response(status: number, body?: unknown) {
  return { ok: status >= 200 && status < 300, status, json: async () => body };
}

describe("placement studio with a validated API response", () => {
  beforeEach(() => { authorizedFetch.mockReset(); configured.value = true; });
  afterEach(cleanup);

  it("submits the selected answer and shows an explicitly illustrative result", async () => {
    authorizedFetch
      .mockResolvedValueOnce(response(200, { ...questionResponse, position: 2 }))
      .mockResolvedValueOnce(response(200, { cefr_level: "B1", correct: 1, total: 2, demo_only: true }));
    render(<Placement />);
    expect(await screen.findByRole("heading", { name: "Choose the best option." })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("radio", { name: /two/ }));
    fireEvent.click(screen.getByRole("button", { name: dictionary.vi.submit }));
    expect(await screen.findByRole("heading", { name: dictionary.vi.resultTitle })).toBeInTheDocument();
    expect(screen.getByText(dictionary.vi.resultDemo)).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: `${dictionary.vi.result} 1/2` })).toHaveAttribute("aria-valuenow", "1");
    expect(authorizedFetch).toHaveBeenLastCalledWith("/api/v1/placement/answers", expect.objectContaining({
      method: "PATCH", body: JSON.stringify({ question_id: "q1", choice: 1, submit: true }),
    }));
  });

  it("shows a truthful recovery state for a failed request", async () => {
    authorizedFetch.mockResolvedValueOnce(response(503));
    render(<Placement />);
    expect(await screen.findByText(dictionary.vi.requestFailed)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: dictionary.vi.placement })).toBeEnabled();
  });

  it("keeps a sign-in boundary when the API rejects the anonymous session", async () => {
    authorizedFetch.mockResolvedValueOnce(response(401));
    render(<Placement />);
    expect(await screen.findByRole("link", { name: dictionary.vi.placementSignIn })).toHaveAttribute("href", "/login");
  });

  it("renders a truthful locked state and sends no request without an API", () => {
    configured.value = false;
    render(<Placement />);
    expect(screen.getByText(dictionary.vi.unavailableTitle)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: dictionary.vi.placementSignIn })).toBeDisabled();
    expect(authorizedFetch).not.toHaveBeenCalled();
  });
});
