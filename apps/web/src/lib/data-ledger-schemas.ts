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
});
export type DataLedger = z.infer<typeof dataLedgerSchema>;
