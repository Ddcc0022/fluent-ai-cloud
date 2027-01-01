"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { apiPath, authorizedFetch, hasConfiguredApi } from "./api";
import {
  dictationGradeSchema, lessonListSchema, listeningLessonSchema, readingListSchema,
  readingQuestionSchema, readingTextSchema, studyNoteSchema, videoStudySchema,
  vocabularyDeckSchema, vocabularyEntrySchema,
  type DictationGrade, type LessonList, type ListeningLesson, type ReadingQuestion,
  type ReadingText, type StudyNote, type VideoStudy, type VocabularyCard, type VocabularyEntry,
} from "./studio-schemas";
import type { ZodType } from "zod";

type ServiceResult<T> = { status: "ready"; data: T } | { status: "missing" | "error"; message: string };

/**
 * Cloud responses are checked before any studio renders them. A test seam returns
 * the same shape without another HTTP service; previews never fabricate success.
 */
export type StudioHttp = (path: string, init?: RequestInit) => Promise<Response>;
const unavailable = () => Promise.reject(new Error("No learning API configured"));

async function readValidated<T>(http: StudioHttp, path: string, schema: ZodType<T>, init?: RequestInit): Promise<ServiceResult<T>> {
  try {
    const response = await http(path, init);
    if ([404, 405, 501].includes(response.status)) return { status: "missing", message: `HTTP ${response.status}` };
    if (!response.ok) return { status: "error", message: `HTTP ${response.status}` };
    const data = schema.safeParse(await response.json());
    return data.success ? { status: "ready", data: data.data } : { status: "error", message: "Invalid response" };
  } catch { return { status: "missing", message: "Request unavailable" }; }
}

export function useStudioResource<T>(path: string, schema: ZodType<T>, dependencies: readonly unknown[] = [], http?: StudioHttp) {
  const [result, setResult] = useState<ServiceResult<T>>({ status: "missing", message: "Not loaded" });
  const [reloadKey, setReloadKey] = useState(0);
  const reload = useCallback(() => setReloadKey((key) => key + 1), []);
  useEffect(() => {
    let live = true;
    if (!hasConfiguredApi()) { setResult({ status: "missing", message: "No learning API configured" }); return () => { live = false; }; }
    setResult({ status: "missing", message: "Loading" });
    void readValidated(http ?? authorizedFetch, path, schema).then((response) => { if (live) setResult(response); });
    return () => { live = false; };
  // Callers supply the complete request identity through dependencies.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, schema, reloadKey, http, ...dependencies]);
  return { result, reload };
}

const publicCatalogFetch: StudioHttp = (path, init) => fetch(apiPath(path), {
  ...init, credentials: "omit",
});
export const useLessonList = (http?: StudioHttp) => useStudioResource<LessonList>("/api/v1/lessons?skill=listening&commercial_safe=true", lessonListSchema, [], http ?? publicCatalogFetch);
export const useListeningLesson = (id: string, http?: StudioHttp) => useStudioResource<ListeningLesson>(`/api/v1/lessons/${encodeURIComponent(id)}`, listeningLessonSchema, [id], http ?? publicCatalogFetch);
export const readingListPagePath = (topic: string, level: string, offset: number, limit: number, q = "") =>
  `/api/v1/reading?${topic === "any" ? "" : `topic=${encodeURIComponent(topic)}&`}${level === "current" ? "" : `cefr=${encodeURIComponent(level)}&`}${q.trim() ? `q=${encodeURIComponent(q.trim().slice(0, 80))}&` : ""}commercial_safe=true&limit=${limit}&offset=${offset}`;
export const useReadingListPage = (topic: string, level: string, offset: number, limit: number, http?: StudioHttp, q = "") => useStudioResource(readingListPagePath(topic, level, offset, limit, q), readingListSchema, [level, topic, offset, limit, q], http ?? publicCatalogFetch);
/** Fetches only after `enabled` turns true; keeps the first render free of an extra request. */
export function useStudioResourceWhen<T>(enabled: boolean, path: string, schema: ZodType<T>, dependencies: readonly unknown[], http?: StudioHttp) {
  const [result, setResult] = useState<ServiceResult<T>>({ status: "missing", message: "Not loaded" });
  useEffect(() => {
    if (!enabled) return undefined;
    let live = true;
    if (!hasConfiguredApi()) { setResult({ status: "missing", message: "No learning API configured" }); return () => { live = false; }; }
    setResult({ status: "missing", message: "Loading" });
    void readValidated(http ?? authorizedFetch, path, schema).then((response) => { if (live) setResult(response); });
    return () => { live = false; };
  // Callers supply the complete request identity through dependencies.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled, path, schema, http, ...dependencies]);
  return { result };
}
export const readingListPath = (topic: string, level: string, q = "") =>
  `/api/v1/reading?${topic === "any" ? "" : `topic=${encodeURIComponent(topic)}&`}${level === "current" ? "" : `cefr=${encodeURIComponent(level)}&`}${q.trim() ? `q=${encodeURIComponent(q.trim().slice(0, 80))}&` : ""}commercial_safe=true`;
export const useReadingList = (topic: string, level: string, q = "", http?: StudioHttp) => useStudioResource(readingListPath(topic, level, q), readingListSchema, [level, topic, q], http ?? publicCatalogFetch);
export const useReadingText = (id: string, http?: StudioHttp) => useStudioResource(`/api/v1/reading/${encodeURIComponent(id)}`, readingTextSchema, [id], http ?? publicCatalogFetch);
export const useReadingQuestions = (id: string, http?: StudioHttp) => useStudioResource<ReadonlyArray<ReadingQuestion>>(`/api/v1/reading/${encodeURIComponent(id)}/questions`, readingQuestionSchema.array().max(20), [id], http ?? publicCatalogFetch);
export const useVocabularyDeck = (http?: StudioHttp) => useStudioResource("/api/v1/vocabulary/cards?due=true", vocabularyDeckSchema, [], http);
export const useVideoStudy = (id: string, http?: StudioHttp) => useStudioResource<VideoStudy>(`/api/v1/video-studies/${encodeURIComponent(id)}`, videoStudySchema, [id], http);

export async function lookupWord(wordId: string, http?: StudioHttp): Promise<ServiceResult<VocabularyEntry>> {
  return readValidated(http ?? publicCatalogFetch, `/api/v1/vocabulary/${encodeURIComponent(wordId)}?cefr=current`, vocabularyEntrySchema);
}

export async function gradeDictation(payload: { text: string; lesson_id: string; segment_id: string }, http?: StudioHttp): Promise<ServiceResult<DictationGrade>> {
  return readValidated(http ?? authorizedFetch, "/api/v1/dictation/grade", dictationGradeSchema, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
  });
}

export async function saveReviewCard(entryId: string, http?: StudioHttp): Promise<ServiceResult<VocabularyCard>> {
  return readValidated(http ?? authorizedFetch, "/api/v1/vocabulary/cards", vocabularyDeckSchema.shape.cards.element, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ vocab_entry_id: entryId }),
  });
}

export async function reviewCard(cardId: string, grade: 1 | 2 | 3, http?: StudioHttp): Promise<ServiceResult<VocabularyCard>> {
  return readValidated(http ?? authorizedFetch, `/api/v1/vocabulary/cards/${encodeURIComponent(cardId)}/review`, vocabularyDeckSchema.shape.cards.element, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ grade }),
  });
}

export async function saveStudyNote(videoId: string, note: StudyNote, http?: StudioHttp): Promise<ServiceResult<StudyNote>> {
  return readValidated(http ?? authorizedFetch, `/api/v1/video-studies/${encodeURIComponent(videoId)}/notes`, studyNoteSchema, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(note),
  });
}

export function getStudioClient(): StudioHttp { return hasConfiguredApi() ? authorizedFetch : unavailable; }
