import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import dictionary from "@/messages";
import { gradeDictation, lookupWord, saveReviewCard } from "@/lib/studio-api";

const fetchMock = vi.fn();
vi.stubGlobal("fetch", fetchMock);

vi.mock("next-intl", () => ({
  NextIntlClientProvider: ({ children }: { children: React.ReactNode }) => children,
  useTranslations: () => (key: keyof typeof dictionary.vi) => dictionary.vi[key],
}));
vi.mock("@/i18n/navigation", () => ({
  Link: ({ href, children, ...props }: { href: string; children: React.ReactNode }) => <a href={href} {...props}>{children}</a>,
}));
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams() }));
vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return { ...actual, hasConfiguredApi: () => false, authorizedFetch: (...args: unknown[]) => fetchMock(...args) };
});
vi.mock("@/components/learn/lesson-player", () => ({
  LessonPlayer: ({ onStatus }: { onStatus: (status: string) => void }) => <button type="button" onClick={() => onStatus("unavailable")}>Mock audio check</button>,
}));

import ListeningLibrary from "@/app/[locale]/learn/listening/page";
import { ListeningExperience } from "./listening-experience";

const lesson = {
  id: "lesson-1", title: "A thoughtful pause", level: "B1" as const, source_name: "Sample",
  audio_url: "https://audio.example.com/stream.mp3",
  segments: [{ id: "s1", start_ms: 0, end_ms: 2200, transcript: "There is still plenty of time." }],
};

describe("listening studios with no connected learning service", () => {
  afterEach(() => { cleanup(); fetchMock.mockReset(); });

  it("shows a preview without making a network request and keeps an honest player boundary", async () => {
    render(<ListeningLibrary />);
    expect(await screen.findByText(dictionary.vi.lessonsUnavailable)).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
    cleanup();
    render(<ListeningExperience lesson={lesson} />);
    fireEvent.click(await screen.findByRole("button", { name: "Mock audio check" }));
    expect(screen.getByText(dictionary.vi.audioUnavailable)).toBeInTheDocument();
  });

  it("uses a validated response as the grading request and labels every diff kind", async () => {
    fetchMock.mockResolvedValueOnce({
      ok: true, status: 200, json: async () => ({ score: 85, feedback: ["Try listening for the final sound."],
        difference: [{ value: "There", kind: "correct" }, { value: "is", kind: "mismatch" }] }),
    });
    render(<ListeningExperience lesson={lesson} />);
    fireEvent.change(screen.getByLabelText(dictionary.vi.dictationLabel), { target: { value: "There iz still plenty of time." } });
    fireEvent.click(screen.getByRole("button", { name: new RegExp(dictionary.vi.gradeAction) }));
    expect(await screen.findByText("85%")).toBeInTheDocument();
    expect(screen.getByText(dictionary.vi.diffCorrect)).toBeInTheDocument();
    expect(screen.getByText(dictionary.vi.diffMismatch)).toBeInTheDocument();
    expect(screen.getByText("Try listening for the final sound.")).toBeInTheDocument();
  });

  it("does not assert a grade when the server does not expose the endpoint", async () => {
    fetchMock.mockResolvedValueOnce({ ok: false, status: 404, json: async () => ({}) });
    render(<ListeningExperience lesson={lesson} />);
    fireEvent.change(screen.getByLabelText(dictionary.vi.dictationLabel), { target: { value: "There is still plenty of time." } });
    fireEvent.click(screen.getByRole("button", { name: new RegExp(dictionary.vi.gradeAction) }));
    expect(await screen.findByText(dictionary.vi.gradeUnavailable)).toBeInTheDocument();
    expect(screen.queryByText(dictionary.vi.diffTitle)).not.toBeInTheDocument();
  });
});

describe("reading and vocabulary service adapter", () => {
  afterEach(() => { cleanup(); fetchMock.mockReset(); });

  it("loads a valid vocabulary lookup and labels an unavailable one", async () => {
    fetchMock.mockResolvedValueOnce({ ok: true, status: 200, json: async () => ({ id: "w1", term: "curious", meaning: "Tò mò", phonetic: "", examples: ["curious"], synonyms: [], audio_url: null }) });
    expect((await lookupWord("w1")).status).toBe("ready");
    expect(fetchMock).toHaveBeenLastCalledWith("/api/v1/vocabulary/w1?cefr=current", expect.objectContaining({ credentials: "omit" }));
    fetchMock.mockResolvedValueOnce({ ok: false, status: 404, json: async () => ({}) });
    expect((await lookupWord("w2")).status).toBe("missing");
    fetchMock.mockResolvedValueOnce({ ok: true, status: 401, json: async () => ({}) });
    expect((await saveReviewCard("w1")).status).toBe("error");
    expect(fetchMock).toHaveBeenLastCalledWith("/api/v1/vocabulary/cards", expect.objectContaining({
      method: "POST", body: JSON.stringify({ vocab_entry_id: "w1" }),
    }));
  });

  it("does not send a malformed audio lesson to the grading endpoint", async () => {
    fetchMock.mockResolvedValueOnce({ ok: true, status: 200, json: async () => ({ score: 120, feedback: [], difference: [] }) });
    expect((await gradeDictation({ text: "test", lesson_id: "l1", segment_id: "s1" })).status).toBe("error");
  });
});

