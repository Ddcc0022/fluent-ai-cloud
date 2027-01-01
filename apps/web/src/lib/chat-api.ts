"use client";
import { authorizedFetch, hasConfiguredApi } from "./api";
import {
  CHAT_HISTORY_LIMIT,
  chatFallbackSchema,
  chatRequestSchema,
  parseChatFrame,
  type ChatCefr,
  type ChatFrame,
  type ChatHistoryItem,
} from "./chat-schemas";

export type ChatEngineInfo = { engine: string; available_llm: boolean; fallback: boolean };
export type ChatOutcome =
  | { state: "ready"; reply: string; engine: string; available_llm: boolean; fallback: boolean }
  | { state: "missing" | "signed-out" | "unavailable" | "error"; reply: ""; engine: null; available_llm: false; fallback: boolean };

type Http = typeof authorizedFetch;
export type ChatRequestInput = { message: string; history?: ChatHistoryItem[]; cefr: ChatCefr; topic: string };
export type ChatHandlers = { onDelta?: (text: string) => void; onEngine?: (info: ChatEngineInfo) => void };

const JSON_HEADERS = { "Content-Type": "application/json" };
const FALLBACK_STATUSES = [404, 405, 406, 415, 501, 503];

function isEventStream(response: Response): boolean {
  return (response.headers.get("content-type") ?? "").toLowerCase().includes("text/event-stream");
}

/** Extracts a readable, bounded message from `{ error: { message } }` JSON errors. */
async function readError(response: Response): Promise<string> {
  try {
    const body = await response.json() as { error?: { message?: unknown }; detail?: unknown };
    const message = body.error?.message ?? body.detail;
    if (typeof message === "string" && message.trim()) return message.slice(0, 200);
  } catch { /* non-JSON body */ }
  return `HTTP ${response.status}`;
}

/**
 * POST /api/v1/chat/stream and read SSE deltas from the response body as they
 * arrive. `onDelta` is called for every text frame, so the UI can render the
 * answer while it is still being generated.
 */
export async function streamChat(input: ChatRequestInput, handlers: ChatHandlers = {}, http?: Http): Promise<ChatOutcome> {
  if (!hasConfiguredApi()) return { state: "missing", reply: "", engine: null, available_llm: false, fallback: false };
  const payload = chatRequestSchema.parse({ message: input.message.trim(), history: input.history ?? [], cefr: input.cefr, topic: input.topic.trim() });
  let response: Response;
  try {
    const send = http ?? authorizedFetch;
    response = await send("/api/v1/chat/stream", {
      method: "POST", headers: { ...JSON_HEADERS, Accept: "text/event-stream" },
      body: JSON.stringify(payload), cache: "no-store", redirect: "error",
    });
  } catch { return { state: "error", reply: "", engine: null, available_llm: false, fallback: false }; }
  if (response.status === 401 || response.status === 403) return { state: "signed-out", reply: "", engine: null, available_llm: false, fallback: false };
  if ([422, 429, 500, 502, 504].includes(response.status)) return { state: "error", reply: "", engine: null, available_llm: false, fallback: false };
  if (FALLBACK_STATUSES.includes(response.status) || !isEventStream(response) || !response.body) {
    await response.body?.cancel().catch(() => undefined);
    return { state: "unavailable", reply: "", engine: null, available_llm: false, fallback: false };
  }
  if (!response.ok) return { state: "error", reply: "", engine: null, available_llm: false, fallback: false };

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let reply = "";
  let engine = "";
  let availableLlm: boolean | undefined;
  let done = false;
  try {
    while (true) {
      const { value, done: finished } = await reader.read();
      if (finished) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split(/\r?\n/);
      buffer = lines.pop() ?? "";
      for (const line of lines) {
        const frame: ChatFrame | null = parseChatFrame(line);
        if (!frame) continue;
        if (frame.delta) { reply += frame.delta; handlers.onDelta?.(reply); }
        if (frame.engine) engine = frame.engine;
        if (typeof frame.available_llm === "boolean") availableLlm = frame.available_llm;
        if (frame.done) done = true;
      }
    }
    buffer += decoder.decode();
    const last = parseChatFrame(buffer);
    if (last) {
      if (last.delta) { reply += last.delta; handlers.onDelta?.(reply); }
      if (last.engine) engine = last.engine;
      if (typeof last.available_llm === "boolean") availableLlm = last.available_llm;
      if (last.done) done = true;
    }
  } catch { return { state: "error", reply: "", engine: null, available_llm: false, fallback: false }; }
  if (!reply.trim() || !done || !engine || typeof availableLlm !== "boolean") {
    // A truncated stream without the final engine frame is not an answer.
    return { state: "error", reply: "", engine: null, available_llm: false, fallback: false };
  }
  const info = { engine, available_llm: availableLlm, fallback: false };
  handlers.onEngine?.(info);
  return { state: "ready", reply, ...info };
}

/** Deterministic fallback: POST /api/v1/tutor/dialogue/turn. */
export async function dialogueFallback(input: { turn: number; cefr: ChatCefr; topic?: string }, http?: Http): Promise<ChatOutcome> {
  if (!hasConfiguredApi()) return { state: "missing", reply: "", engine: null, available_llm: false, fallback: true };
  try {
    const send = http ?? authorizedFetch;
    const response = await send("/api/v1/tutor/dialogue/turn", {
      method: "POST", headers: JSON_HEADERS, cache: "no-store", redirect: "error",
      body: JSON.stringify({ turn: input.turn, cefr: input.cefr, topic: (input.topic ?? "").slice(0, 120), goal: "" }),
    });
    if (response.status === 401 || response.status === 403) return { state: "signed-out", reply: "", engine: null, available_llm: false, fallback: true };
    if (response.status === 404 || response.status === 405 || response.status === 501 || response.status === 503) return { state: "unavailable", reply: "", engine: null, available_llm: false, fallback: true };
    if (!response.ok) return { state: "error", reply: "", engine: null, available_llm: false, fallback: true };
    const parsed = chatFallbackSchema.safeParse(await response.json());
    if (!parsed.success) return { state: "error", reply: "", engine: null, available_llm: false, fallback: true };
    return { state: "ready", reply: parsed.data.reply, engine: parsed.data.engine, available_llm: parsed.data.available_llm, fallback: true };
  } catch { return { state: "error", reply: "", engine: null, available_llm: false, fallback: true }; }
}

/**
 * Sends one chat turn. Tries the SSE endpoint first and transparently falls
 * back to the deterministic dialogue turn when streaming is not deployed.
 */
export async function sendChatTurn(
  input: ChatRequestInput, handlers: ChatHandlers = {}, options: { stream?: Http; fallback?: Http } = {},
): Promise<ChatOutcome> {
  let streamed = await streamChat(input, handlers, options.stream);
  if (streamed.state === "unavailable" || streamed.state === "error") {
    const turn = input.history?.filter((item) => item.role === "user").length ?? 0;
    streamed = await dialogueFallback({ turn, cefr: input.cefr, topic: input.topic }, options.fallback);
    return { ...streamed, fallback: true };
  }
  return streamed;
}

export { CHAT_HISTORY_LIMIT };
