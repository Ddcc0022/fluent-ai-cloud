import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import dictionary from "@/messages";

vi.mock("next-intl", () => ({
  useTranslations: () => (key: keyof typeof dictionary.vi) => dictionary.vi[key],
}));
vi.mock("@/lib/call-speech-api", () => ({
  recognizeSpeech: vi.fn(async () => ({
    state: "ready",
    data: { available: false, service: "speech", code: "not_configured", message: "speech service is unavailable", transcript: null, confidence: null, engine: "none" },
  })),
  callDialogue: vi.fn(),
}));
import { PushToTalkCall } from "./push-to-talk-call";
import { callDialogue, recognizeSpeech } from "@/lib/call-speech-api";

class FakeRecorder {
  static isTypeSupported = () => true;
  state = "inactive";
  mimeType = "audio/webm";
  ondataavailable: ((event: { data: Blob }) => void) | null = null;
  onstop: (() => void) | null = null;
  start() { this.state = "recording"; }
  stop() { this.state = "inactive"; this.ondataavailable?.({ data: new Blob(["audio"], { type: this.mimeType }) }); this.onstop?.(); }
}

describe("PushToTalkCall", () => {
  afterEach(() => { cleanup(); vi.clearAllMocks(); vi.unstubAllGlobals(); });

  it("shows an explicit unavailable message instead of inventing a transcript", async () => {
    const realNow = Date.now;
    vi.stubGlobal("MediaRecorder", FakeRecorder);
    vi.stubGlobal("navigator", { ...navigator, mediaDevices: { getUserMedia: vi.fn(async () => ({ getTracks: () => [{ stop: vi.fn() }] })) } });
    render(<PushToTalkCall />);
    fireEvent.click(screen.getByRole("button", { name: dictionary.vi.callMic }));
    expect(await screen.findByText(dictionary.vi.callListening)).toBeInTheDocument();
    const started = realNow();
    Date.now = () => started + 3_100;
    fireEvent.click(screen.getByRole("button", { name: dictionary.vi.callStop }));
    Date.now = realNow;
    await waitFor(() => expect(recognizeSpeech).toHaveBeenCalled());
    expect(await screen.findByText(dictionary.vi.callSpeechUnavailable)).toBeInTheDocument();
    expect(screen.getByText(dictionary.vi.callNoTranscript)).toBeInTheDocument();
    expect(callDialogue).not.toHaveBeenCalled();
  });

  it("has honest fallback controls without a WebRTC promise", () => {
    render(<PushToTalkCall />);
    expect(screen.getByRole("button", { name: dictionary.vi.callMute })).toBeInTheDocument();
    expect(screen.getByLabelText(dictionary.vi.callCefr)).toBeInTheDocument();
    expect(screen.getByLabelText(dictionary.vi.callTopic)).toBeInTheDocument();
    expect(screen.getByText(dictionary.vi.callNoTranscript)).toBeInTheDocument();
  });
});
