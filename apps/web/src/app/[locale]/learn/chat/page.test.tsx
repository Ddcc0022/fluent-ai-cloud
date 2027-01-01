import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import dictionary from "@/messages";
import { sendChatTurn } from "@/lib/chat-api";

const translations = { value: "vi" as "vi" | "en" };
vi.mock("next-intl", () => ({
  useTranslations: () => (key: keyof typeof dictionary.vi) => dictionary[translations.value][key],
}));
vi.mock("@/i18n/navigation", () => ({
  Link: ({ href, children, ...props }: { href: string; children: React.ReactNode }) => <a href={href} {...props}>{children}</a>,
}));
vi.mock("@/lib/chat-api", () => ({ sendChatTurn: vi.fn() }));

import ChatPage from "./page";

const sendMock = vi.mocked(sendChatTurn);

describe("chat page", () => {
  afterEach(() => { cleanup(); sendMock.mockReset(); translations.value = "vi"; });

  it("sends a message with the chosen CEFR/topic and shows engine + available_llm", async () => {
    sendMock.mockImplementation(async (_input, handlers) => {
      handlers?.onDelta?.("Use ");
      handlers?.onDelta?.("Use the present perfect.");
      return { state: "ready", reply: "Use the present perfect.", engine: "llm:gemini-free", available_llm: true, fallback: false };
    });
    render(<ChatPage />);
    expect(screen.getByRole("heading", { name: /Gia sư AI/ })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: dictionary.vi.chatTopicPresetTravel }));
    fireEvent.change(screen.getByLabelText(dictionary.vi.chatInputLabel), { target: { value: "Explain the present perfect" } });
    fireEvent.click(screen.getByRole("button", { name: dictionary.vi.chatSend }));
    await waitFor(() => expect(screen.getByText("Use the present perfect.")).toBeInTheDocument());
    expect(sendMock).toHaveBeenCalledWith(
      expect.objectContaining({ message: "Explain the present perfect", cefr: "B1", topic: "travel", history: [] }),
      expect.any(Object),
    );
    expect(screen.getAllByText(new RegExp(`llm:gemini-free`)).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/true/).length).toBeGreaterThan(0);
    expect(screen.getByText(dictionary.vi.chatAvailableLlm)).toBeInTheDocument();
  });

  it("shows the honest scripted engine and fallback badge when streaming falls back", async () => {
    sendMock.mockResolvedValue({ state: "ready", reply: "Tell me about yesterday.", engine: "scripted:socratic-v1", available_llm: false, fallback: true });
    render(<ChatPage />);
    fireEvent.change(screen.getByLabelText(dictionary.vi.chatInputLabel), { target: { value: "Hello" } });
    fireEvent.submit(screen.getByLabelText(dictionary.vi.chatInputLabel).closest("form")!);
    await waitFor(() => expect(screen.getByText("Tell me about yesterday.")).toBeInTheDocument());
    expect(screen.getAllByText(/scripted:socratic-v1/).length).toBeGreaterThan(0);
    expect(screen.getByText(dictionary.vi.chatNoLlm)).toBeInTheDocument();
    expect(screen.getByText(dictionary.vi.chatFallbackBadge)).toBeInTheDocument();
    expect(screen.getByText(dictionary.vi.chatFallbackNote)).toBeInTheDocument();
  });

  it("surfaces errors without leaving an invented assistant reply", async () => {
    sendMock.mockResolvedValue({ state: "signed-out", reply: "", engine: null, available_llm: false, fallback: true });
    render(<ChatPage />);
    fireEvent.change(screen.getByLabelText(dictionary.vi.chatInputLabel), { target: { value: "Hi" } });
    fireEvent.click(screen.getByRole("button", { name: dictionary.vi.chatSend }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent(dictionary.vi.chatSignedOut));
    expect(screen.getByText("Hi")).toBeInTheDocument();
    expect(screen.queryByText("…")).not.toBeInTheDocument();
  });

  it("offers all six CEFR levels and switches labels to English", () => {
    translations.value = "en";
    render(<ChatPage />);
    const select = screen.getByLabelText(dictionary.en.chatLevel);
    expect(Array.from(select.querySelectorAll("option")).map((option) => option.textContent)).toEqual(["A1", "A2", "B1", "B2", "C1", "C2"]);
    expect(screen.getByRole("button", { name: dictionary.en.chatSend })).toBeInTheDocument();
  });
});
