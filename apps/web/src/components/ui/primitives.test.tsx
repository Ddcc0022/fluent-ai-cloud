import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import dictionary from "@/messages";
import { AuthShell } from "../auth-shell";
import { FormField, StoreMeter } from "./primitives";

vi.mock("next-intl", () => ({
  NextIntlClientProvider: ({ children }: { children: React.ReactNode }) => children,
  useTranslations: () => (key: keyof typeof dictionary.vi) => dictionary.vi[key],
}));
vi.mock("@/i18n/navigation", () => ({
  Link: ({ children, href, ...props }: { children: React.ReactNode; href: string }) => <a href={href} {...props}>{children}</a>,
}));

describe("shared studio UI primitives", () => {
  afterEach(cleanup);

  it("announces current and maximum progress and clamps out-of-range values", () => {
    const { rerender } = render(<StoreMeter value={2} maximum={5} label="Completion" />);
    const meter = screen.getByRole("progressbar", { name: "Completion" });
    expect(meter).toHaveAttribute("aria-valuemin", "0");
    expect(meter).toHaveAttribute("aria-valuemax", "5");
    expect(meter).toHaveAttribute("aria-valuenow", "2");
    rerender(<StoreMeter value={99} maximum={5} label="Completion" />);
    expect(meter).toHaveAttribute("aria-valuenow", "5");
    rerender(<StoreMeter value={-2} maximum={5} label="Completion" />);
    expect(meter).toHaveAttribute("aria-valuenow", "0");
  });

  it("associates field hints and validation messages without discarding explicit references", () => {
    render(<FormField name="email" label="Email" hint="Use your address" error="Try again"><input id="email" aria-describedby="external-note" /></FormField>);
    const input = screen.getByLabelText("Email");
    expect(input).toHaveAccessibleDescription("Use your address Try again");
    expect(input).toHaveAttribute("aria-describedby", "email-hint email-error external-note");
    expect(input).toBeRequired();
    expect(screen.getByRole("alert")).toHaveTextContent("Try again");
  });

  it("uses native required semantics for fields while allowing explicit opt-out", () => {
    render(<FormField name="note" label="Note" required={false}><input id="note" /></FormField>);
    expect(screen.getByLabelText("Note")).not.toBeRequired();
  });

  it("offers a labelled home link, optional controls, and a quiet form disclosure", async () => {
    await act(async () => { render(<AuthShell eyebrow="Space" title="Your account" description="Start small"><label><input type="checkbox" />Optional</label></AuthShell>); });
    expect(screen.getByRole("link", { name: dictionary.vi.back })).toHaveAttribute("href", "/");
    expect(screen.getByRole("heading", { level: 1, name: "Your account" })).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Optional" })).not.toBeChecked();
  });
});
