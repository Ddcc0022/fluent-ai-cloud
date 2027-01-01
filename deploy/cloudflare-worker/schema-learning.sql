PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS lessons (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  skill TEXT NOT NULL CHECK (skill IN ('listening','speaking','reading','writing','vocabulary')),
  cefr_level TEXT NOT NULL CHECK (cefr_level IN ('A1','A2','B1','B2','C1','C2')),
  stream_url TEXT NOT NULL,
  duration_seconds INTEGER NOT NULL DEFAULT 0,
  language TEXT NOT NULL DEFAULT 'en',
  source_name TEXT NOT NULL,
  source_url TEXT NOT NULL,
  license TEXT NOT NULL,
  license_tier TEXT NOT NULL CHECK (license_tier IN ('commercial_safe','verify_commercial','research_non_commercial')),
  usage_policy TEXT NOT NULL,
  commercial_safe INTEGER NOT NULL DEFAULT 0 CHECK (commercial_safe IN (0,1)),
  created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_lessons_catalog ON lessons(skill, cefr_level, commercial_safe);

CREATE TABLE IF NOT EXISTS lesson_segments (
  id TEXT PRIMARY KEY,
  lesson_id TEXT NOT NULL REFERENCES lessons(id) ON DELETE CASCADE,
  start_ms INTEGER NOT NULL CHECK (start_ms >= 0),
  end_ms INTEGER NOT NULL CHECK (end_ms > start_ms),
  transcript TEXT NOT NULL,
  ipa TEXT,
  reference_pitch_f0 REAL
);
CREATE INDEX IF NOT EXISTS ix_lesson_segments_lesson ON lesson_segments(lesson_id, start_ms);

CREATE TABLE IF NOT EXISTS vocab_entries (
  id TEXT PRIMARY KEY,
  lemma TEXT NOT NULL,
  ipa TEXT,
  definition TEXT NOT NULL,
  audio_url TEXT,
  cefr_level TEXT CHECK (cefr_level IN ('A1','A2','B1','B2','C1','C2') OR cefr_level IS NULL),
  frequency_rank INTEGER,
  source_name TEXT NOT NULL,
  source_url TEXT NOT NULL,
  license TEXT NOT NULL,
  license_tier TEXT NOT NULL CHECK (license_tier IN ('commercial_safe','verify_commercial','research_non_commercial')),
  usage_policy TEXT NOT NULL,
  commercial_safe INTEGER NOT NULL DEFAULT 0 CHECK (commercial_safe IN (0,1)),
  UNIQUE (lemma, source_name)
);
CREATE INDEX IF NOT EXISTS ix_vocab_entries_lookup ON vocab_entries(lemma, commercial_safe);

CREATE TABLE IF NOT EXISTS user_srs_cards (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  vocab_entry_id TEXT NOT NULL REFERENCES vocab_entries(id) ON DELETE CASCADE,
  interval_days INTEGER NOT NULL DEFAULT 0 CHECK (interval_days >= 0),
  ease_factor REAL NOT NULL DEFAULT 2.5,
  next_review_at INTEGER NOT NULL,
  repetitions INTEGER NOT NULL DEFAULT 0,
  UNIQUE (user_id, vocab_entry_id)
);
CREATE INDEX IF NOT EXISTS ix_user_srs_cards_due ON user_srs_cards(user_id, next_review_at);
