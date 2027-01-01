import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import dictionary from "@/messages";

const fetchMock = vi.fn();
const configured = { value: true };

vi.mock("next-intl", () => ({
  NextIntlClientProvider: ({ children }: { children: React.ReactNode }) => children,
  useTranslations: () => (key: keyof typeof dictionary.vi) => dictionary.vi[key],
}));
vi.mock("@/i18n/navigation", () => ({
  Link: ({ href, children, ...props }: { href: string; children: React.ReactNode }) => <a href={href} {...props}>{children}</a>,
}));
vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return { ...actual, hasConfiguredApi: () => configured.value, apiPath: (path: string) => `https://api.example.com${path}` };
});

import DataLedgerPage from "./page";

const ledger = {
  generated_at: "2027-01-01T05:20:26Z", status: "ok", dataset_count: 2,
  confirmed_rows: 3558351648, cloud_rows_stored: 0, upstream_rows_are_metadata: true,
  group_rows: { text: 3558351648, audio: 12712332, curriculum: 61969015 },
  note: "upstream metadata", source: "Hugging Face datasets-server /size",
  audio_hours: { measured_hours: 1066.6, measurements: [{ dataset: "espnet/yodas3.1", estimated_hours: 1066.6, rows_counted: 4076191, configs_counted: 88, configs_missing: 15 }], claimed_by_spec: { yodas_v3_hours: 1100000 }, caveat: "upstream paper claim", note: "not stored" },
  datasets: [
    { key: "fineweb_edu", repo_id: "HuggingFaceFW/fineweb-edu", rows: 3496736741, parquet_bytes: 10358470137499, license: "odc-by", verified_at: "2027-01-01T05:20:26Z", hub_revision: "abc", hub_gated: false },
    { key: "wiki", repo_id: "wikimedia/wikipedia", rows: null, parquet_bytes: 0, license: "cc-by-sa-3.0", verified_at: "2027-01-01T05:20:26Z", hub_revision: "", hub_gated: true },
  ],
};

describe("verified data ledger page", () => {
  afterEach(() => { cleanup(); fetchMock.mockReset(); configured.value = true; vi.unstubAllGlobals(); });

  it("shows the confirmed row total and never claims stored rows", async () => {
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockResolvedValueOnce({ ok: true, status: 200, json: async () => ledger });
    render(<DataLedgerPage />);
    expect(await screen.findByText("HuggingFaceFW/fineweb-edu")).toBeInTheDocument();
    expect(screen.getAllByText(dictionary.vi.dataHonesty).length).toBeGreaterThan(0);
    expect(screen.getByText(dictionary.vi.dataUnverified)).toBeInTheDocument();
    expect(screen.getByText(dictionary.vi.dataAudioTitle)).toBeInTheDocument();
    expect(screen.getByText(dictionary.vi.dataGroupAudio)).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      "https://api.example.com/api/v1/data/ledger",
      expect.objectContaining({ credentials: "omit" }),
    );
  });

  it("does not fetch or fabricate when no API is configured", () => {
    configured.value = false;
    vi.stubGlobal("fetch", fetchMock);
    render(<DataLedgerPage />);
    expect(fetchMock).not.toHaveBeenCalled();
    expect(screen.getByText(dictionary.vi.serviceMissingCopy)).toBeInTheDocument();
  });
});
