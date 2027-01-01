import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import dictionary from "@/messages";
import type { ListeningLesson } from "@/lib/studio-schemas";

vi.mock("next-intl", () => ({
  NextIntlClientProvider: ({ children }: { children: React.ReactNode }) => children,
  useTranslations: () => (key: keyof typeof dictionary.vi) => dictionary.vi[key],
}));
vi.mock("@/i18n/navigation", () => ({
  Link: ({ href, children, ...props }: { href: string; children: React.ReactNode }) => <a href={href} {...props}>{children}</a>,
}));
const state = vi.hoisted(() => ({ params: new URLSearchParams() }));
vi.mock("next/navigation", () => ({ useSearchParams: () => state.params }));

const lesson: ListeningLesson = {
  id: "listen-1", title: "Morning walk", level: "B1", audio_url: "https://audio.example.invalid/walk.mp3", source_name: "LibriVox · CC0",
  segments: [
    { id: "seg-1", start_ms: 0, end_ms: 4200, transcript: "I walk to the park every morning." },
    { id: "seg-2", start_ms: 4200, end_ms: 8100, transcript: "The air is cold and quiet." },
  ],
};
const list = { items: [{ id: "listen-1", title: "Morning walk", level: "B1", audio_url: lesson.audio_url }] };
const grade = {
  score: 76.5, feedback: ["Có từ chưa khớp; hãy nghe lại đoạn ngắn."],
  difference: [
    { value: "I walk to the park", kind: "correct" }, { value: "every", kind: "missing" },
    { value: "morning", kind: "mismatch" }, { value: "today", kind: "extra" },
  ],
};

const fetchMock = vi.fn();
vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return { ...actual, hasConfiguredApi: () => true, apiPath: (path: string) => `https://api.example.com${path}`,
    authorizedFetch: (path: string, init?: RequestInit) => fetchMock(path, init) };
});
vi.stubGlobal("fetch", (path: string, init?: RequestInit) => fetchMock(String(path).replace("https://api.example.com", ""), init));

import DictationPage, { DictationStudio } from "./page";

function respondJson(body: unknown, status = 200) {
  return Promise.resolve({ ok: status >= 200 && status < 300, status, json: async () => body } as Response);
}

describe("dictation studio", () => {
  afterEach(() => { cleanup(); fetchMock.mockReset(); state.params = new URLSearchParams(); });

  it("loads the selected lesson and keeps the transcript hidden until checked", async () => {
    state.params.set("lesson", "listen-1");
    fetchMock.mockImplementation((path: string) => {
      if (path === "/api/v1/lessons?skill=listening&commercial_safe=true") return respondJson(list);
      if (path === "/api/v1/lessons/listen-1") return respondJson(lesson);
      return respondJson({}, 404);
    });
    render(<DictationPage />);
    expect(await screen.findAllByText("Morning walk")).not.toHaveLength(0);
    expect(screen.getByLabelText(dictionary.vi.dictationTypeLabel)).toBeInTheDocument();
    expect(screen.queryByText(lesson.segments[0]!.transcript)).not.toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /01/ })).toHaveAttribute("aria-selected", "true");
  });

  it("grades a sentence through POST /api/v1/dictation/grade and labels every diff kind", async () => {
    fetchMock.mockImplementation((path: string) => path === "/api/v1/dictation/grade" ? respondJson(grade) : respondJson({}, 404));
    render(<DictationStudio lesson={lesson} />);
    expect(screen.getByRole("button", { name: dictionary.vi.dictationCheck })).toBeDisabled();
    fireEvent.change(screen.getByLabelText(dictionary.vi.dictationTypeLabel), { target: { value: "I walk to the park morning today" } });
    fireEvent.click(screen.getByRole("button", { name: dictionary.vi.dictationCheck }));
    expect(await screen.findByText(dictionary.vi.diffTitle)).toBeInTheDocument();
    expect(screen.getAllByText(dictionary.vi.diffCorrect).length).toBeGreaterThan(0);
    expect(screen.getAllByText(dictionary.vi.diffMissing).length).toBeGreaterThan(0);
    expect(screen.getAllByText(dictionary.vi.diffExtra).length).toBeGreaterThan(0);
    expect(screen.getAllByText(dictionary.vi.diffMismatch).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/77/).length).toBeGreaterThan(0);
    expect(screen.getByText((_, node) => node?.tagName === "P" && node.textContent === `${dictionary.vi.dictationReveal}: ${lesson.segments[0]!.transcript}`)).toBeInTheDocument();
    const call = fetchMock.mock.calls.find(([path]) => path === "/api/v1/dictation/grade");
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({ text: "I walk to the park morning today", lesson_id: "listen-1", segment_id: "seg-1" });
  });

  it("offers replay, loop and speed controls for the streaming audio", () => {
    render(<DictationStudio lesson={lesson} />);
    expect(screen.getByRole("button", { name: new RegExp(dictionary.vi.dictationReplay) })).toBeInTheDocument();
    const loop = screen.getByRole("button", { name: new RegExp(dictionary.vi.playbackLoop) });
    expect(loop).toHaveAttribute("aria-pressed", "false");
    fireEvent.click(loop);
    expect(loop).toHaveAttribute("aria-pressed", "true");
    const speed = screen.getByLabelText(dictionary.vi.playbackSpeed) as HTMLSelectElement;
    fireEvent.change(speed, { target: { value: "0.75" } });
    expect(speed.value).toBe("0.75");
    expect(screen.getByLabelText("Play")).toBeInTheDocument();
  });

  it("switches sentence and only reveals a one-word hint", () => {
    render(<DictationStudio lesson={lesson} />);
    fireEvent.click(screen.getByRole("tab", { name: /02/ }));
    expect(screen.getByRole("tab", { name: /02/ })).toHaveAttribute("aria-selected", "true");
    fireEvent.click(screen.getByRole("button", { name: dictionary.vi.dictationHint }));
    expect(screen.getByText(/The/)).toBeInTheDocument();
    expect(screen.queryByText(lesson.segments[1]!.transcript)).not.toBeInTheDocument();
  });

  it("does not fabricate a score when the grading endpoint is unavailable", async () => {
    fetchMock.mockImplementation(() => respondJson({ error: { code: "unavailable" } }, 404));
    render(<DictationStudio lesson={lesson} />);
    fireEvent.change(screen.getByLabelText(dictionary.vi.dictationTypeLabel), { target: { value: "I walk" } });
    fireEvent.click(screen.getByRole("button", { name: dictionary.vi.dictationCheck }));
    expect(await screen.findByText(dictionary.vi.gradeUnavailableCopy)).toBeInTheDocument();
    expect(screen.queryByText(dictionary.vi.diffTitle)).not.toBeInTheDocument();
  });
});
