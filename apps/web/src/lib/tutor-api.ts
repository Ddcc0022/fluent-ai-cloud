"use client";
import type { ZodType } from "zod";
import { authorizedFetch, hasConfiguredApi } from "./api";
import {
  tutorDialogueSchema, tutorSearchSchema, tutorSegmentFeedbackSchema, tutorTextSchema,
  type TutorDialogue, type TutorSearch, type TutorSegmentFeedback, type TutorText,
} from "./tutor-schemas";

export type TutorState<T> = { state: "missing" | "signed-out" | "unavailable" | "error" | "ready"; data: T | null };
type Http = typeof authorizedFetch;
const JSON_HEADERS = { "Content-Type": "application/json" };

async function post<T>(path: string, body: unknown, schema: ZodType<T>, http?: Http): Promise<TutorState<T>> {
  if (!hasConfiguredApi()) return { state: "missing", data: null };
  try {
    const send = http ?? authorizedFetch;
    const response = await send(path, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body), cache: "no-store", redirect: "error" });
    if (response.status === 401 || response.status === 403) return { state: "signed-out", data: null };
    if ([404, 405, 501, 503].includes(response.status)) return { state: "unavailable", data: null };
    if (!response.ok) return { state: "error", data: null };
    const parsed = schema.safeParse(await response.json());
    return parsed.success ? { state: "ready", data: parsed.data } : { state: "error", data: null };
  } catch { return { state: "error", data: null }; }
}

export function analyzeText(text: string, cefr?: "A1" | "A2" | "B1" | "B2" | "C1" | "C2", http?: Http): Promise<TutorState<TutorText>> {
  return post("/api/v1/tutor/text/analyze", { text, ...(cefr ? { cefr } : {}) }, tutorTextSchema, http);
}

export function segmentFeedback(input: { lesson_id: string; segment_id: string; transcript: string }, http?: Http): Promise<TutorState<TutorSegmentFeedback>> {
  return post("/api/v1/tutor/segment/feedback", input, tutorSegmentFeedbackSchema, http);
}

export function searchCatalog(query: string, limit = 5, http?: Http): Promise<TutorState<TutorSearch>> {
  return post("/api/v1/tutor/catalog/search", { query, limit }, tutorSearchSchema, http);
}

export function dialogueTurn(input: { turn: number; cefr: "A1" | "A2" | "B1" | "B2" | "C1" | "C2"; topic?: string; goal?: string }, http?: Http): Promise<TutorState<TutorDialogue>> {
  return post("/api/v1/tutor/dialogue/turn", input, tutorDialogueSchema, http);
}

/** Deterministic offline preview: the same tokens/spans the API returns, computed in the browser for the preview only. */
export function previewStats(text: string) {
  const tokens = text.trim() ? text.trim().split(/\s+/) : [];
  const sentences = text.split(/[.!?]+/).filter((part) => part.trim().length > 0);
  return {
    words: tokens.length,
    sentences: sentences.length,
    average: sentences.length ? Math.round((tokens.length / sentences.length) * 10) / 10 : 0,
  };
}
