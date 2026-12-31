import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import dictionary from "@/messages";
import { quickCheckWriting } from "@/lib/studio-plus-api";

vi.mock("next-intl", () => ({
  NextIntlClientProvider: ({ children }: { children: React.ReactNode }) => children,
  useTranslations: () => (key: keyof typeof dictionary.vi) => dictionary.vi[key],
}));
vi.mock("@/i18n/navigation", () => ({
  Link: ({ href, children, ...props }: { href: string; children: React.ReactNode }) => <a href={href} {...props}>{children}</a>,
}));
vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return { ...actual, hasConfiguredApi: () => false, authorizedFetch: vi.fn(() => Promise.reject(new Error("offline"))) };
});

import WritingStudio from "@/app/[locale]/learn/writing/page";
import Workspace from "@/app/[locale]/workspace/page";
import CallSetup from "@/app/[locale]/call/page";
import LocalCallPreview from "@/app/[locale]/call-local/page";

describe("Prompt 5–8 preview boundaries", () => {
  afterEach(cleanup);

  it("keeps writing edit/check controls disabled and stateful text inert without a server", async () => {
    render(<WritingStudio />);
    expect(await screen.findByText(dictionary.vi.serviceMissing)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(dictionary.vi.writingDraft), { target: { value: "A thoughtful draft." } });
    expect(screen.getByRole("button", { name: dictionary.vi.writingQuick })).toBeDisabled();
    expect(screen.getByRole("button", { name: dictionary.vi.writingDeep })).toBeDisabled();
    expect(screen.getAllByText(dictionary.vi.writingNoGrade).length).toBeGreaterThan(0);
  });

  it("does not open a file picker or fabricate a document result", async () => {
    render(<Workspace />);
    expect(await screen.findByRole("button", { name: dictionary.vi.workspaceUpload })).toBeDisabled();
    expect(screen.queryByRole("input")).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(dictionary.vi.workspaceQuery), { target: { value: "What changed?" } });
    fireEvent.click(screen.getByRole("button", { name: dictionary.vi.workspaceSearch }));
    expect(screen.getByRole("heading", { name: dictionary.vi.workspaceCitationEmpty })).toBeInTheDocument();
    expect(screen.queryByText(/cited paragraph/i)).not.toBeInTheDocument();
  });

  it("keeps calling optional, offers no false live session and respects local consent", async () => {
    render(<CallSetup />);
    expect(await screen.findByRole("heading", { name: dictionary.vi.callMissing })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: dictionary.vi.callStart })).toBeDisabled();
    expect(screen.getByRole("link", { name: new RegExp(dictionary.vi.callLocalPreview) })).toHaveAttribute("href", "/call-local");
    cleanup();
    render(<LocalCallPreview />);
    const consent = screen.getByRole("checkbox", { name: dictionary.vi.callLocalConsent });
    expect(consent).not.toBeChecked();
    expect(screen.getByText(dictionary.vi.callLocalBlockedCopy)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: dictionary.vi.callLocalTitle })).toBeDisabled();
  });

  it("prevents a static preview from issuing a quick-check request", async () => {
    expect((await quickCheckWriting("A short draft.")).state).toBe("missing");
  });
});
