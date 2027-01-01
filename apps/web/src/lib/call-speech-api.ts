"use client";
import { z } from "zod";
import { authorizedFetch, hasConfiguredApi } from "./api";
import type { TutorDialogue } from "./tutor-schemas";

export const callCefrSchema = z.enum(["A1", "A2", "B1", "B2", "C1", "C2"]);
export type CallCefr = z.infer<typeof callCefrSchema>;

export const speechRecognizeSchema = z.object({
  available: z.boolean(),
  service: z.literal("speech"),
  code: z.string().max(80).nullable().optional(),
  message: z.string().max(400).nullable().optional(),
  transcript: z.string().max(8000).nullable(),
  confidence: z.number().min(0).max(1).nullable(),
  engine: z.string().max(80),
});
export type SpeechRecognize = z.infer<typeof speechRecognizeSchema>;

export const speechFeedbackSchema = z.object({
  available: z.boolean(),
  service: z.literal("speech"),
  code: z.string().max(80).nullable().optional(),
  message: z.string().max(400).nullable().optional(),
  diff: z.array(z.object({ value: z.string().max(400), kind: z.string().max(40) })).max(600),
  coaching: z.array(z.string().max(600)).max(24),
  engine: z.string().max(80),
});
export type SpeechFeedback = z.infer<typeof speechFeedbackSchema>;

export type SpeechState<T> = { state: "missing" | "signed-out" | "unavailable" | "error" | "ready"; data: T | null };
type Http = typeof authorizedFetch;

async function multipartPost<T>(path: string, form: FormData, schema: z.ZodType<T>, http?: Http): Promise<SpeechState<T>> {
  if (!hasConfiguredApi()) return { state: "missing", data: null };
  try {
    const send = http ?? authorizedFetch;
    const response = await send(path, { method: "POST", body: form, cache: "no-store", redirect: "error" });
    if (response.status === 401 || response.status === 403) return { state: "signed-out", data: null };
    if ([404, 405, 501, 503].includes(response.status)) return { state: "unavailable", data: null };
    if (!response.ok) return { state: "error", data: null };
    const parsed = schema.safeParse(await response.json());
    return parsed.success ? { state: "ready", data: parsed.data } : { state: "error", data: null };
  } catch { return { state: "error", data: null }; }
}

/** The audio Blob is kept only for the lifetime of this request; it is never stored in app state. */
export function recognizeSpeech(audio: Blob, filename = "call-audio.webm", http?: Http): Promise<SpeechState<SpeechRecognize>> {
  const form = new FormData();
  form.append("audio", audio, filename);
  return multipartPost("/api/v1/speech/recognize", form, speechRecognizeSchema, http);
}

export function speechFeedback(audio: Blob, referenceText: string, filename = "call-audio.webm", http?: Http): Promise<SpeechState<SpeechFeedback>> {
  const form = new FormData();
  form.append("audio", audio, filename);
  form.append("reference_text", referenceText);
  return multipartPost("/api/v1/speech/feedback", form, speechFeedbackSchema, http);
}

/** Uses the shared dialogue endpoint; the reply is shown as soon as it returns. */
export function callDialogue(input: { turn: number; cefr: CallCefr; topic?: string; goal?: string }, http?: Http): Promise<SpeechState<TutorDialogue>> {
  if (!hasConfiguredApi()) return Promise.resolve({ state: "missing", data: null });
  const send = http ?? authorizedFetch;
  return send("/api/v1/tutor/dialogue/turn", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(input), cache: "no-store", redirect: "error" })
    .then(async (response) => {
      if (response.status === 401 || response.status === 403) return { state: "signed-out" as const, data: null };
      if ([404, 405, 501, 503].includes(response.status)) return { state: "unavailable" as const, data: null };
      if (!response.ok) return { state: "error" as const, data: null };
      const parsed = z.object({ reply: z.string().max(800), scaffold: z.string().max(200).default(""), engine: z.string().max(80), available_llm: z.boolean().default(false) }).safeParse(await response.json());
      return parsed.success ? { state: "ready" as const, data: parsed.data } : { state: "error" as const, data: null };
    })
    .catch(() => ({ state: "error" as const, data: null }));
}
