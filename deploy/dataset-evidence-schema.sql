CREATE TABLE IF NOT EXISTS dataset_evidence (
  id TEXT PRIMARY KEY,
  dataset TEXT NOT NULL,
  upstream_rows BIGINT,
  license TEXT,
  source_url TEXT,
  verified_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  note TEXT
);
CREATE INDEX IF NOT EXISTS ix_dataset_evidence_dataset ON dataset_evidence(dataset);
CREATE TABLE IF NOT EXISTS dataset_audio_evidence (
  id TEXT PRIMARY KEY,
  dataset TEXT NOT NULL,
  rows BIGINT,
  license TEXT,
  source_url TEXT,
  verified_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  note TEXT
);
CREATE TABLE IF NOT EXISTS harvest_runs (
  id SERIAL PRIMARY KEY,
  run_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  dataset_count INT NOT NULL,
  cloud_rows_written INT NOT NULL DEFAULT 0,
  note TEXT
);