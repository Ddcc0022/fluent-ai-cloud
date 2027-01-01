"use client";
import { useEffect, useState } from "react";
import { apiPath, hasConfiguredApi } from "./api";
import { dataLedgerSchema, type DataLedger } from "./data-ledger-schemas";

export type LedgerState = { state: "missing" | "loading" | "error" | "ready"; data: DataLedger | null };

/** Public read-only endpoint; no credentials are sent. */
export function useDataLedger(): LedgerState {
  const [result, setResult] = useState<LedgerState>({ state: "missing", data: null });
  useEffect(() => {
    let live = true;
    if (!hasConfiguredApi()) { setResult({ state: "missing", data: null }); return () => { live = false; }; }
    setResult({ state: "loading", data: null });
    void fetch(apiPath("/api/v1/data/ledger"), { cache: "no-store", redirect: "error", credentials: "omit" })
      .then(async (response) => {
        if (!response.ok) return { state: "error" as const, data: null };
        const parsed = dataLedgerSchema.safeParse(await response.json());
        return parsed.success ? { state: "ready" as const, data: parsed.data } : { state: "error" as const, data: null };
      })
      .catch(() => ({ state: "error" as const, data: null }))
      .then((next) => { if (live) setResult(next); });
    return () => { live = false; };
  }, []);
  return result;
}

export function formatRows(value: number): string {
  return new Intl.NumberFormat("vi-VN").format(value);
}
