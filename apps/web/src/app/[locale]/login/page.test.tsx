import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import viDictionary from "@/messages";

const push = vi.fn();
const login = vi.fn();

vi.mock("next-intl", () => ({
  NextIntlClientProvider: ({ children }: { children: React.ReactNode }) => children,
  useTranslations: () => (key: keyof typeof viDictionary.vi) => viDictionary.vi[key],
}));
vi.mock("@/i18n/navigation", () => ({
  Link: ({ href, children, ...props }: { href: string; children: React.ReactNode }) => <a href={href} {...props}>{children}</a>,
  usePathname: () => "/",
  useRouter: () => ({ push }),
}));
vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return { ...actual, hasConfiguredApi: () => false, login: (email: string, password: string) => login(email, password) };
});

import Login from "./page";

describe("login in the static preview", () => {
  beforeEach(() => { login.mockReset(); push.mockReset(); });
  afterEach(cleanup);

  it("explains the missing API without sending details or claiming an account", () => {
    render(<Login />);
    expect(screen.getByRole("heading", { name: viDictionary.vi.loginTitle })).toBeInTheDocument();
    expect(screen.getByText(viDictionary.vi.unavailableTitle)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: viDictionary.vi.login })).toBeDisabled();
    expect(screen.getByLabelText(viDictionary.vi.email)).toBeRequired();
    expect(screen.getByLabelText(viDictionary.vi.password)).toBeRequired();
    expect(screen.getByText(viDictionary.vi.unavailableLead)).toBeInTheDocument();
    expect(login).not.toHaveBeenCalled();
    expect(push).not.toHaveBeenCalled();
  });

  it("keeps the form inert without an API", () => {
    render(<Login />);
    expect(screen.getByRole("button", { name: viDictionary.vi.login })).toBeDisabled();
    expect(screen.getByLabelText(viDictionary.vi.email)).toBeRequired;
  });
});
