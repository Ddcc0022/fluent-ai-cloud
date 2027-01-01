import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { vi as vitest } from "vitest";

const configured = vitest.hoisted(() => ({ value: true }));
const authorizedFetchMock = vitest.fn();
vi.mock("./api", () => ({
  hasConfiguredApi: () => configured.value,
  authorizedFetch: (...args: unknown[]) => authorizedFetchMock(...args),
}));

import { dialogueFallback, sendChatTurn, streamChat } from "./chat-api";

function sseResponse(chunks: string[], init: ResponseInit = {}) {
  const encoder = new TextEncoder();
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk));
      controller.close();
    },
  });
  return new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream; charset=utf-8" }, ...init });
}

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

describe("chat stream client", () => {
  beforeEach(() => {
    configured.value = true;
    authorizedFetchMock.mockReset();
  });
  afterEach(() => vi.unstubAllGlobals());

  it("reads SSE deltas incrementally and returns the final engine metadata", async () => {
    authorizedFetchMock.mockResolvedValue(sseResponse([
      'data: {"delta":"Hello "}\r\n\r\n',
      'data: {"delta":"there"}\r\n\r\ndata: {"done":true,"engine":"llm:gemini-free","available_llm":true}\r\n\r\n',
    ]));
    const partials: string[] = [];
    const engines: unknown[] = [];
    const result = await streamChat(
      { message: "Hi", history: [{ role: "user", content: "Previous" }], cefr: "A2", topic: "travel" },
      { onDelta: (text) => partials.push(text), onEngine: (info) => engines.push(info) },
    );
    expect(result).toEqual({ state: "ready", reply: "Hello there", engine: "llm:gemini-free", available_llm: true, fallback: false });
    expect(partials).toEqual(["Hello ", "Hello there"]);
    expect(engines).toEqual([{ engine: "llm:gemini-free", available_llm: true, fallback: false }]);
    const [path, init] = authorizedFetchMock.mock.calls[0] as [string, RequestInit];
    expect(path).toBe("/api/v1/chat/stream");
    expect(init.method).toBe("POST");
    expect(JSON.parse(String(init.body))).toEqual({ message: "Hi", history: [{ role: "user", content: "Previous" }], cefr: "A2", topic: "travel" });
  });

  it("reports scripted engine honestly when the server falls back to rules", async () => {
    authorizedFetchMock.mockResolvedValue(sseResponse([
      'data: {"delta":"Question?"}\r\ndata: {"done":true,"engine":"scripted:socratic-v1","available_llm":false}\r\n',
    ]));
    const result = await streamChat({ message: "Hi", cefr: "B1", topic: "" });
    expect(result).toEqual({ state: "ready", reply: "Question?", engine: "scripted:socratic-v1", available_llm: false, fallback: false });
  });

  it("marks missing or non-stream responses as unavailable so the caller can fall back", async () => {
    authorizedFetchMock.mockResolvedValueOnce(jsonResponse({ error: { message: "missing" } }, 404));
    expect((await streamChat({ message: "Hi", cefr: "B1", topic: "" })).state).toBe("unavailable");
    authorizedFetchMock.mockResolvedValueOnce(jsonResponse({ reply: "not SSE" }, 200));
    expect((await streamChat({ message: "Hi", cefr: "B1", topic: "" })).state).toBe("unavailable");
    authorizedFetchMock.mockResolvedValueOnce(jsonResponse({ error: "unauth" }, 401));
    expect((await streamChat({ message: "Hi", cefr: "B1", topic: "" })).state).toBe("signed-out");
    authorizedFetchMock.mockResolvedValueOnce(new Response("boom", { status: 500 }));
    expect((await streamChat({ message: "Hi", cefr: "B1", topic: "" })).state).toBe("error");
  });

  it("does not accept a truncated stream missing the final done/engine frame", async () => {
    authorizedFetchMock.mockResolvedValue(sseResponse(['data: {"delta":"partial"}\r\n']));
    expect(await streamChat({ message: "Hi", cefr: "B1", topic: "" })).toMatchObject({ state: "error", reply: "" });
  });

  it("tries POST /api/v1/chat/stream first and falls back to dialogue/turn", async () => {
    authorizedFetchMock
      .mockResolvedValueOnce(jsonResponse({ error: { message: "not configured" } }, 404))
      .mockResolvedValueOnce(jsonResponse({ reply: "In one sentence, what did you do yesterday?", scaffold: "sentence", engine: "scripted:socratic-v1", available_llm: false }));
    const result = await sendChatTurn({ message: "Hello", history: [{ role: "user", content: "Earlier" }, { role: "assistant", content: "Ok" }], cefr: "C1", topic: "work" });
    expect(result).toEqual({ state: "ready", reply: "In one sentence, what did you do yesterday?", engine: "scripted:socratic-v1", available_llm: false, fallback: true });
    expect(authorizedFetchMock.mock.calls[0]?.[0]).toBe("/api/v1/chat/stream");
    expect(authorizedFetchMock.mock.calls[1]?.[0]).toBe("/api/v1/tutor/dialogue/turn");
    expect(JSON.parse(String(authorizedFetchMock.mock.calls[1]?.[1]?.body))).toEqual({ turn: 1, cefr: "C1", topic: "work", goal: "" });
  });

  it("does not call the fallback when signing out or when no API is configured", async () => {
    authorizedFetchMock.mockResolvedValueOnce(jsonResponse({ detail: "auth" }, 401));
    expect((await sendChatTurn({ message: "Hi", cefr: "B1", topic: "" })).state).toBe("signed-out");
    expect(authorizedFetchMock).toHaveBeenCalledTimes(1);
    configured.value = false;
    expect(await dialogueFallback({ turn: 0, cefr: "B1" })).toMatchObject({ state: "missing", fallback: true });
  });

  it("rejects a malformed fallback body", async () => {
    authorizedFetchMock.mockResolvedValue(jsonResponse({ reply: "ok", engine: "e", available_llm: false }, 200));
    expect((await dialogueFallback({ turn: 0, cefr: "B1" })).state).toBe("error");
  });
});
