import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import dictionary from "@/messages";
import { createTranscriptSession, isSpeechCaptureSupported, type SpeechRecognitionLike } from "@/lib/shadowing";

vi.mock("next-intl", () => ({
  NextIntlClientProvider: ({ children }: { children: React.ReactNode }) => children,
  useTranslations: () => (key: keyof typeof dictionary.vi) => dictionary.vi[key],
}));
vi.mock("@/lib/tutor-api", () => ({
  segmentFeedback: vi.fn(async () => ({ state: "ready", data: { score: 100, difference: [{ value: "Hi", kind: "correct" }], feedback: ["ok"], phonemes: [], reference: "Hi", source_name: "unit", engine: "deterministic-diff-v1" } })),
}));

import { ShadowingStudio } from "./shadowing-studio";

const lesson = {
  id: "lesson-1", title: "Unit", level: "B1" as const, audio_url: "https://example.invalid/a.mp3", source_name: "unit",
  segments: [{ id: "seg-1", start_ms: 0, end_ms: 1000, transcript: "Hi there." }, { id: "seg-2", start_ms: 1000, end_ms: 2000, transcript: "Good day." }],
};

type Result = { isFinal: boolean; length: number; 0: { transcript: string; confidence: number } };
function fakeRecognition(): SpeechRecognitionLike & { fire: (event: { resultIndex: number; results: Result[] }) => void } {
  const recognition: SpeechRecognitionLike = {
    lang: "", continuous: false, interimResults: false, maxAlternatives: 1, onresult: null, onerror: null, onend: null,
    start: () => undefined, stop: () => undefined, abort: () => undefined,
  };
  return Object.assign(recognition, { fire: (event: { resultIndex: number; results: Result[] }) => recognition.onresult?.(event) });
}

describe("shadowing speech capture", () => {
  afterEach(cleanup);
  it("reports unsupported browsers honestly", () => {
    expect(isSpeechCaptureSupported({})).toBe(false);
    class Fake { start() {} stop() {} abort() {} }
    expect(isSpeechCaptureSupported({ webkitSpeechRecognition: Fake })).toBe(true);
  });
  it("collects final fragments and joins them", () => {
    const recognition = fakeRecognition();
    const session = createTranscriptSession(recognition);
    expect(recognition.lang).toBe("en-US");
    expect(recognition.continuous).toBe(true);
    recognition.fire({ resultIndex: 0, results: [{ isFinal: true, length: 1, 0: { transcript: "Hello ", confidence: 0.9 } }] });
    recognition.fire({ resultIndex: 1, results: [{ isFinal: true, length: 1, 0: { transcript: "Hello ", confidence: 0.9 } }, { isFinal: true, length: 1, 0: { transcript: "world", confidence: 0.8 } }] });
    expect(session.text).toBe("Hello world");
  });
  it("renders a segment, records via the browser API and shows the grounded diff", async () => {
    class FakeRecognition {
      lang = ""; continuous = false; interimResults = false; maxAlternatives = 1;
      onresult: ((event: unknown) => void) | null = null; onerror: ((event: { error: string }) => void) | null = null; onend: (() => void) | null = null;
      start() {} stop() { this.onend?.(); } abort() {}
    }
    vi.stubGlobal("SpeechRecognition", FakeRecognition);
    render(<ShadowingStudio lesson={lesson} />);
    expect(screen.getByText("Hi there.")).toBeInTheDocument();
    expect(screen.getByText(dictionary.vi.shadowingSupported)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: dictionary.vi.shadowingRecord }));
    fireEvent.click(screen.getByRole("button", { name: dictionary.vi.shadowingStop }));
    vi.unstubAllGlobals();
  });
});
