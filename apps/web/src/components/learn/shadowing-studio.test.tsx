import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import dictionary from "@/messages";
import type { SpeechRecognitionLike } from "@/lib/shadowing";

vi.mock("next-intl", () => ({
  NextIntlClientProvider: ({ children }: { children: React.ReactNode }) => children,
  useTranslations: () => (key: keyof typeof dictionary.vi) => dictionary.vi[key],
}));
const segmentFeedback = vi.fn(async () => ({ state: "ready", data: {
  score: 83, difference: [{ value: "Hi", kind: "correct" }, { value: "there", kind: "mismatch" }],
  feedback: ["Nghe lại cụm thứ hai."], phonemes: [], reference: "Hi there.", source_name: "unit", engine: "deterministic-diff-v1",
} }));
vi.mock("@/lib/tutor-api", () => ({ segmentFeedback: (...args: unknown[]) => (segmentFeedback as (...a: unknown[]) => unknown)(...args) }));

import { ShadowingStudio } from "./shadowing-studio";

const lesson = {
  id: "lesson-1", title: "Unit", level: "B1" as const, audio_url: "https://example.invalid/a.mp3", source_name: "unit",
  segments: [{ id: "seg-1", start_ms: 0, end_ms: 1000, transcript: "Hi there." }, { id: "seg-2", start_ms: 1000, end_ms: 2000, transcript: "Good day." }],
};

function installRecognition() {
  let last: SpeechRecognitionLike | null = null;
  class FakeRecognition implements SpeechRecognitionLike {
    lang = ""; continuous = false; interimResults = false; maxAlternatives = 1;
    onresult: SpeechRecognitionLike["onresult"] = null;
    onerror: SpeechRecognitionLike["onerror"] = null;
    onend: SpeechRecognitionLike["onend"] = null;
    constructor() { last = this; }
    start() {}
    stop() { this.onend?.(); }
    abort() {}
  }
  vi.stubGlobal("SpeechRecognition", FakeRecognition);
  return { recognition: () => last };
}

describe("shadowing: microphone transcript and manual fallback", () => {
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); segmentFeedback.mockClear(); });

  it("sends the SpeechRecognition transcript instead of a typed answer", async () => {
    const { recognition } = installRecognition();
    render(<ShadowingStudio lesson={lesson} />);
    expect(screen.getByText(dictionary.vi.shadowingEngineNote)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: dictionary.vi.shadowingRecord }));
    expect(screen.getByRole("button", { name: dictionary.vi.shadowingStop })).toHaveAttribute("aria-pressed", "true");
    recognition()!.onresult?.({ resultIndex: 0, results: [{ isFinal: true, length: 1, 0: { transcript: "Hi there ", confidence: 0.94 } }] });
    fireEvent.click(screen.getByRole("button", { name: dictionary.vi.shadowingStop }));

    expect(screen.getByText(new RegExp(dictionary.vi.shadowingHeard))).toHaveTextContent("Hi there");
    fireEvent.click(screen.getByRole("button", { name: dictionary.vi.tutorCheckTranscript }));
    expect(await screen.findByText("83")).toBeInTheDocument();
    expect(segmentFeedback).toHaveBeenCalledWith({ lesson_id: "lesson-1", segment_id: "seg-1", transcript: "Hi there" });
    expect(screen.getByText(dictionary.vi.shadowingTranscriptNote)).toBeInTheDocument();
  });

  it("falls back to typing when the browser has no speech recognition", async () => {
    vi.stubGlobal("SpeechRecognition", undefined);
    vi.stubGlobal("webkitSpeechRecognition", undefined);
    render(<ShadowingStudio lesson={lesson} />);
    expect(screen.getByText(dictionary.vi.shadowingUnsupported)).toBeInTheDocument();
    expect(screen.getByText(dictionary.vi.shadowingManualHint)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: dictionary.vi.shadowingRecord })).toBeDisabled();

    const box = screen.getByLabelText(dictionary.vi.shadowingManual);
    expect(screen.getByRole("button", { name: dictionary.vi.tutorCheckTranscript })).toBeDisabled();
    fireEvent.change(box, { target: { value: "Good day" } });
    fireEvent.click(screen.getByRole("button", { name: dictionary.vi.tutorCheckTranscript }));
    expect(await screen.findByText("83")).toBeInTheDocument();
    expect(segmentFeedback).toHaveBeenCalledWith({ lesson_id: "lesson-1", segment_id: "seg-1", transcript: "Good day" });
  });

  it("has a truthful transcript-based label, never a phoneme/GOP claim", () => {
    installRecognition();
    render(<ShadowingStudio lesson={lesson} />);
    expect(dictionary.vi.shadowingTranscriptNote).toMatch(/không phải chấm âm vị âm học/i);
    expect(dictionary.vi.shadowingTranscriptNote).not.toMatch(/GOP|PLLR|điểm âm vị chính xác/i);
  });
});
