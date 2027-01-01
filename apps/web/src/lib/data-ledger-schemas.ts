import { z } from "zod";

export const ledgerDatasetSchema = z.object({
  key: z.string().max(80),
  group: z.string().max(20).optional(),
  repo_id: z.string().max(200),
  rows: z.number().int().min(0).nullable(),
  parquet_bytes: z.number().int().min(0),
  license: z.string().max(160),
  verified_at: z.string().max(40),
  hub_revision: z.string().max(80),
  hub_gated: z.boolean(),
});
export type LedgerDataset = z.infer<typeof ledgerDatasetSchema>;

export const audioHoursSchema = z.object({
  measured_hours: z.number().min(0).max(10_000_000),
  measurements: z.array(z.object({
    dataset: z.string().max(120), estimated_hours: z.number().min(0), rows_counted: z.number().int().min(0),
    configs_counted: z.number().int().min(0), configs_missing: z.number().int().min(0),
  })).max(10),
  claimed_by_spec: z.record(z.string(), z.number().int().min(0)),
  caveat: z.string().max(400), note: z.string().max(400),
});

export const dataLedgerSchema = z.object({
  generated_at: z.string().max(40),
  status: z.string().max(20),
  dataset_count: z.number().int().min(0),
  confirmed_rows: z.number().int().min(0),
  group_rows: z.record(z.string(), z.number().int().min(0)).optional(),
  cloud_rows_stored: z.number().int().min(0),
  upstream_rows_are_metadata: z.boolean(),
  note: z.string().max(400),
  source: z.string().max(200),
  datasets: z.array(ledgerDatasetSchema).max(60),
  audio_hours: audioHoursSchema.nullable().optional(),
});
export type DataLedger = z.infer<typeof dataLedgerSchema>;
