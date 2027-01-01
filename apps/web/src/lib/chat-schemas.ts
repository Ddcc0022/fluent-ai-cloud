import { z } from "zod";

export const CHAT_CEFR_LEVELS = ["A1", "A2", "B1", "B2", "C1", "C2"] as const;
export type ChatCefr = (typeof CHAT_CEFR_LEVELS)[number];

export const chatCefrSchema = z.enum(CHAT_CEFR_LEVELS);
export const chatRoleSchema = z.enum(["user", "assistant"]);
export type ChatRole = z.infer<typeof chatRoleSchema>;

export const chatHistoryItemSchema = z.object({
  role: chatRoleSchema,
  content: z.string().trim().min(1).max(4000),
});
export type ChatHistoryItem = z.infer<typeof chatHistoryItemSchema>;

export const chatMessageSchema = chatHistoryItemSchema.extend({
  id: z.string().min(1).max(120),
  engine: z.string().trim().min(1).max(80).optional(),
  available_llm: z.boolean().optional(),
  fallback: z.boolean().optional(),
});
export type ChatMessage = z.infer<typeof chatMessageSchema>;

/** POST /api/v1/chat/stream request body (mirrors ChatStreamIn, extra=forbid). */
export const chatRequestSchema = z.strictObject({
  message: z.string().trim().min(1).max(4000),
  history: z.array(chatHistoryItemSchema).max(50).default([]),
  cefr: chatCefrSchema.default("B1"),
  topic: z.string().trim().max(120).default(""),
});
export type ChatRequest = z.infer<typeof chatRequestSchema>;

/**
 * One `data:` payload from the chat SSE endpoint. A delta carries text; the
 * final frame carries done + the honest engine/available_llm fields.
 */
export const chatFrameSchema = z.object({
  delta: z.string().max(8000).optional(),
  done: z.literal(true).optional(),
  engine: z.string().trim().min(1).max(80).optional(),
  available_llm: z.boolean().optional(),
});
export type ChatFrame = z.infer<typeof chatFrameSchema>;

/** POST /api/v1/tutor/dialogue/turn response used when streaming is missing. */
export const chatFallbackSchema = z.object({
  reply: z.string().trim().min(1).max(500),
  scaffold: z.string().max(200),
  engine: z.string().trim().min(1).max(80),
  available_llm: z.boolean(),
});
export type ChatFallback = z.infer<typeof chatFallbackSchema>;

/** Client-side conversation cap; keeps only recent user state. */
export const CHAT_HISTORY_LIMIT = 50;

export function toChatHistory(messages: ChatMessage[]): ChatHistoryItem[] {
  return messages
    .filter((message) => message.content.trim().length > 0)
    .slice(-CHAT_HISTORY_LIMIT)
    .map(({ role, content }) => ({ role, content }));
}

/** Parses one raw SSE `data:` line. Returns null for comments/heartbeats/invalid JSON. */
export function parseChatFrame(raw: string): ChatFrame | null {
  const line = raw.trim();
  if (!line.startsWith("data:")) return null;
  const payload = line.slice(5).trim();
  if (!payload || payload === "[DONE]") return null;
  try {
    const parsed = chatFrameSchema.safeParse(JSON.parse(payload));
    return parsed.success ? parsed.data : null;
  } catch {
    return null;
  }
}

/** Parses all complete `data:` frames currently available in a buffered chunk. */
export function parseChatFrames(chunk: string): ChatFrame[] {
  return chunk
    .split(/\r?\n/)
    .map(parseChatFrame)
    .filter((frame): frame is ChatFrame => frame !== null);
}
