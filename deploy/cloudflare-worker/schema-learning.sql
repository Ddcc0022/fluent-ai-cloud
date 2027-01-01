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

CREATE TABLE IF NOT EXISTS reading_questions (
  id TEXT PRIMARY KEY,
  lesson_id TEXT NOT NULL REFERENCES lessons(id) ON DELETE CASCADE,
  ordinal INTEGER NOT NULL CHECK (ordinal BETWEEN 1 AND 20),
  prompt TEXT NOT NULL,
  choices_json TEXT NOT NULL,
  answer INTEGER NOT NULL CHECK (answer >= 0),
  source_name TEXT NOT NULL,
  source_url TEXT NOT NULL,
  license TEXT NOT NULL,
  license_tier TEXT NOT NULL CHECK (license_tier IN ('commercial_safe','verify_commercial','research_non_commercial')),
  usage_policy TEXT NOT NULL,
  commercial_safe INTEGER NOT NULL DEFAULT 0 CHECK (commercial_safe IN (0,1)),
  UNIQUE (lesson_id, ordinal)
);
CREATE INDEX IF NOT EXISTS ix_question_lesson_public ON reading_questions(lesson_id, ordinal, commercial_safe);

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

-- Original CC0 demo comprehension questions; insert only when its imported lesson exists.
INSERT OR IGNORE INTO reading_questions
  (id, lesson_id, ordinal, prompt, choices_json, answer, source_name, source_url, license, license_tier, usage_policy, commercial_safe)
SELECT id, lesson_id, ordinal, prompt, choices_json, answer,
  'Fluent AI original comprehension questions',
  'https://github.com/Ddcc0022/fluent-ai-cloud', 'CC0-1.0', 'commercial_safe',
  'Original authored; commercial use allowed; no external source text', 1
FROM (
  SELECT 'demo-question-quiet-morning-01' AS id, 'e523e362-6ad5-4789-9980-afaab0e29637' AS lesson_id,
         1 AS ordinal, 'When does the speaker open the window?' AS prompt,
         '[{"id":"s0-p0-w0","text":"Before breakfast.","evidence_span_ids":["s0-p0-w3","s0-p0-w4","s0-p0-w5"]},{"id":"s0-p0-w1","text":"Before dinner.","evidence_span_ids":[]},{"id":"s0-p0-w2","text":"At the end of the day.","evidence_span_ids":[]}]' AS choices_json,
         0 AS answer
  UNION ALL
  SELECT 'demo-question-quiet-morning-02', 'e523e362-6ad5-4789-9980-afaab0e29637', 2,
         'How does the passage describe the morning air?',
         '[{"id":"s0-p1-w0","text":"It is cool.","evidence_span_ids":["s0-p1-w2","s0-p1-w3","s0-p1-w4"]},{"id":"s0-p1-w1","text":"It is warm and wet.","evidence_span_ids":[]},{"id":"s0-p1-w2","text":"It is too hot to breathe.","evidence_span_ids":[]}]', 0
  UNION ALL
  SELECT 'demo-question-quiet-morning-03', 'e523e362-6ad5-4789-9980-afaab0e29637', 3,
         'What is the street like in the morning?',
         '[{"id":"s0-p1-w0","text":"It is quiet.","evidence_span_ids":["s0-p1-w7","s0-p1-w8","s0-p1-w9"]},{"id":"s0-p1-w1","text":"It is full of traffic.","evidence_span_ids":[]},{"id":"s0-p1-w2","text":"It is closed for repairs.","evidence_span_ids":[]}]', 0
) AS seeded
WHERE EXISTS (SELECT 1 FROM lessons WHERE id = seeded.lesson_id AND skill = 'reading');
