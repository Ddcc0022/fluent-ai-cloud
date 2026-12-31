"use client";
import { useCallback, useEffect, useState } from "react";
import type { ZodType } from "zod";
import { authorizedFetch, hasConfiguredApi } from "./api";
import {
  readinessSchema, shadowingResultSchema, writingDeepSchema, writingQuickSchema,
  type Readiness, type ShadowingResult, type WritingDeepGrade, type WritingQuickCheck,
} from "./studio-plus-schemas";

export type CloudState<T> = { state: "missing" | "checking" | "signed-out" | "unavailable" | "error" | "ready"; data: T | null; message?: string };
type Http = typeof authorizedFetch;
const JSON_HEADERS = { "Content-Type": "application/json" };

async function request<T>(path: string, schema: ZodType<T>, init?: RequestInit, http: Http = hasConfiguredApi() ? authorizedFetch : () => Promise.reject(new Error("No learning API configured"))): Promise<CloudState<T>> {
  if (!hasConfiguredApi()) return { state: "missing", data: null };
  try {
    const response = await http(path, { ...init, cache: "no-store", redirect: "error" });
    if (response.status === 401 || response.status === 403) return { state: "signed-out", data: null };
    if ([404, 405, 501, 503].includes(response.status)) return { state: "unavailable", data: null };
    if (!response.ok) return { state: "error", data: null };
    const parsed = schema.safeParse(await response.json());
    return parsed.success ? { state: "ready", data: parsed.data } : { state: "error", data: null };
  } catch { return { state: "error", data: null }; }
}

/** Authenticated core readiness. This adapter never receives provider URLs or credentials. */
export function useServiceReadiness(service: Readiness["service"]) {
  const [result, setResult] = useState<CloudState<Readiness>>({ state: "checking", data: null });
  const [key, setKey] = useState(0);
  const reload = useCallback(() => setKey((value) => value + 1), []);
  useEffect(() => {
    let live = true;
    void request(`/api/v1/services/${service}/readiness`, readinessSchema).then((next) => { if (live) setResult(next); });
    return () => { live = false; };
  }, [key, service]);
  return { result, reload, canUse: result.state === "ready" && result.data?.available === true };
}

export function quickCheckWriting(text: string, language: "en-US" | "en-GB" = "en-US", http?: Http): Promise<CloudState<WritingQuickCheck>> {
  return request("/api/v1/writing/quick-check", writingQuickSchema, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify({ text, language }) }, http);
}

export function deepGradeWriting(payload: { prompt: string; text: string; standard: "ielts" | "cefr"; rubric: "TR" | "CC" | "LR" | "GRA" }, http?: Http): Promise<CloudState<WritingDeepGrade>> {
  return request("/api/v1/writing/deep-grade", writingDeepSchema, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(payload) }, http);
}

export function evaluateShadowing(input: FormData, http?: Http): Promise<CloudState<ShadowingResult>> {
  return request("/api/v1/speech/evaluate", shadowingResultSchema, { method: "POST", body: input }, http);
}

export const canCallCloud = hasConfiguredApi;
