PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS health_schema_marker (id INTEGER PRIMARY KEY CHECK (id = 1), created_at TEXT NOT NULL);
INSERT OR IGNORE INTO health_schema_marker (id, created_at) VALUES (1, CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY,
  email TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  display_name TEXT NOT NULL,
  locale TEXT NOT NULL DEFAULT 'vi',
  cefr_level TEXT CHECK (cefr_level IN ('A1','A2','B1','B2','C1','C2') OR cefr_level IS NULL),
  learning_goal TEXT,
  audio_sample_consent INTEGER NOT NULL DEFAULT 0 CHECK (audio_sample_consent IN (0,1)),
  consent_policy_version TEXT,
  consent_recorded_at INTEGER,
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_users_email ON users(email);
CREATE TABLE IF NOT EXISTS cloud_sessions (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  family_id TEXT NOT NULL,
  token_hash TEXT NOT NULL UNIQUE,
  expires_at INTEGER NOT NULL,
  revoked_at INTEGER,
  created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_sessions_family ON cloud_sessions(user_id, family_id);
CREATE TABLE IF NOT EXISTS placement_attempts (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  status TEXT NOT NULL CHECK (status IN ('active','submitted')),
  answers TEXT NOT NULL DEFAULT '{}',
  created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_placement_owner ON placement_attempts(user_id, status);
