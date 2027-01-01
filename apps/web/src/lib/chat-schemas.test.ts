import { describe, expect, it } from "vitest";
import {
  CHAT_CEFR_LEVELS,
  CHAT_HISTORY_LIMIT,
  chatFallbackSchema,
  chatFrameSchema,
  chatRequestSchema,
  parseChatFrame,
  parseChatFrames,
  toChatHistory,
  type ChatMessage,
} from "./chat-schemas";

describe("chat schemas", () => {
  it("accepts a valid stream request with CEFR and topic", () => {
    const parsed = chatRequestSchema.parse({
      message: "Explain present perfect",
      history: [{ role: "user", content: "Hi" }, { role: "assistant", content: "Hello!" }],
      cefr: "A2",
      topic: "daily life",
    });
    expect(parsed.cefr).toBe("A2");
    expect(parsed.history).toHaveLength(2);
    expect(CHAT_CEFR_LEVELS).toEqual(["A1", "A2", "B1", "B2", "C1", "C2"]);
  });

  it("rejects blank or oversized messages and unknown fields", () => {
    expect(chatRequestSchema.safeParse({ message: "   " }).success).toBe(false);
    expect(chatRequestSchema.safeParse({ message: "a".repeat(4001) }).success).toBe(false);
    expect(chatRequestSchema.safeParse({ message: "hi", model: "paid" }).success).toBe(false);
    expect(chatRequestSchema.safeParse({ message: "hi", history: Array.from({ length: 51 }, () => ({ role: "user", content: "x" })) }).success).toBe(false);
  });

  it("defaults history, CEFR and topic", () => {
    const parsed = chatRequestSchema.parse({ message: "  Hello  " });
    expect(parsed).toEqual({ message: "Hello", history: [], cefr: "B1", topic: "" });
  });

  it("parses SSE deltas and the final engine frame", () => {
    const delta = parseChatFrame('data: {"delta":"Xin chà"}');
    expect(delta).toEqual({ delta: "Xin chà" });
    const done = parseChatFrame('data: {"done":true,"engine":"llm:gemini-free","available_llm":true}');
    expect(done).toMatchObject({ done: true, engine: "llm:gemini-free", available_llm: true });
    expect(parseChatFrame('data: {"done":true,"engine":"scripted:socratic-v1","available_llm":false}')).toMatchObject({ engine: "scripted:socratic-v1", available_llm: false });
  });

  it("honours only valid JSON frames and bounded fields", () => {
    expect(parseChatFrame("")).toBeNull();
    expect(parseChatFrame(": keep-alive")).toBeNull();
    expect(parseChatFrame("data: [DONE]")).toBeNull();
    expect(parseChatFrame("data: not-json")).toBeNull();
    expect(parseChatFrame('data: {"delta":123}')).toBeNull();
    expect(parseChatFrame('data: {"engine":"' + "e".repeat(81) + '"}')).toBeNull();
    expect(chatFrameSchema.safeParse({ done: false }).success).toBe(false);
  });

  it("parses multiple frames split across CRLF lines", () => {
    const frames = parseChatFrames('data: {"delta":"Hello"}\r\ndata: {"delta":" world"}\r\ndata: {"done":true,"engine":"scripted:socratic-v1","available_llm":false}\r\n\r\n');
    expect(frames).toHaveLength(3);
    expect(frames.map((frame) => frame.delta ?? "").join("")).toBe("Hello world");
    expect(frames[2]).toMatchObject({ done: true, engine: "scripted:socratic-v1", available_llm: false });
  });

  it("validates the dialogue fallback payload", () => {
    const parsed = chatFallbackSchema.parse({ reply: "Tell me more.", scaffold: "sentence", engine: "scripted:socratic-v1", available_llm: false });
    expect(parsed.available_llm).toBe(false);
    expect(chatFallbackSchema.safeParse({ reply: "", scaffold: "sentence", engine: "e", available_llm: false }).success).toBe(false);
  });

  it("keeps only the most recent bounded history items", () => {
    const messages: ChatMessage[] = Array.from({ length: 60 }, (_, index) => ({
      id: `m-${index}`, role: index % 2 ? "assistant" : "user", content: `message ${index}`,
    }));
    const history = toChatHistory(messages);
    expect(history).toHaveLength(CHAT_HISTORY_LIMIT);
    expect(history[0]?.content).toBe("message 10");
    expect(history[history.length - 1]?.content).toBe("message 59");
  });
});
