interface Env {
  DB: D1Database;
  JWT_SECRET: string;
  GOOGLE_API_KEY?: string;
}

const enc = new TextEncoder();
const dec = new TextDecoder();

const WEB_ORIGIN = "https://ddcc0022.github.io";
const json = (body: unknown, init: ResponseInit = {}): Response => {
  const headers = new Headers(init.headers);
  headers.set("Content-Type", "application/json; charset=utf-8");
  headers.set("Cache-Control", "no-store");
  return new Response(JSON.stringify(body), { ...init, headers });
};
const normEmail = (s: string): string => s.trim().toLowerCase();
const isEmail = (s: string): boolean => /^[^\s@]{1,120}@[^\s@]+\.[^\s@]{2,}$/.test(s);
const b64 = (bytes: Uint8Array): string => btoa(String.fromCharCode(...bytes));
const from64 = (value: string): Uint8Array => Uint8Array.from(atob(value), (c) => c.charCodeAt(0));
const b64url = (bytes: Uint8Array): string => b64(bytes).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const encodeJwtPart = (value: unknown): string => b64url(enc.encode(JSON.stringify(value)));

async function pbkdf2(password: string, salt: Uint8Array, iterations = 100000): Promise<string> {
  const key = await crypto.subtle.importKey("raw", enc.encode(password), { name: "PBKDF2" }, false, ["deriveBits"]);
  const bits = await crypto.subtle.deriveBits({ name: "PBKDF2", salt, iterations, hash: "SHA-256" }, key, 256);
  return `pbkdf2$sha256$${iterations}$${b64(salt)}$${b64(new Uint8Array(bits))}`;
}

async function verifyPassword(password: string, stored: string): Promise<boolean> {
  const [scheme, hash, iterationsText, salt64, expected64] = stored.split("$");
  if (scheme !== "pbkdf2" || hash !== "sha256") return false;
  const actual = await pbkdf2(password, from64(salt64 ?? ""), Number(iterationsText));
  const actualBytes = from64(actual.split("$")[4] ?? "");
  const expectedBytes = from64(expected64 ?? "");
  if (actualBytes.length !== expectedBytes.length) return false;
  let diff = 0;
  for (let i = 0; i < actualBytes.length; i++) diff |= actualBytes[i] ^ expectedBytes[i];
  return diff === 0;
}

async function sha256(value: string): Promise<string> {
  return b64url(new Uint8Array(await crypto.subtle.digest("SHA-256", enc.encode(value))));
}

async function signAccess(userId: string, secret: string): Promise<string> {
  const now = Math.floor(Date.now() / 1000);
  const header = encodeJwtPart({ alg: "HS256", typ: "JWT" });
  const payload = encodeJwtPart({ sub: userId, iat: now, exp: now + 900 });
  const input = `${header}.${payload}`;
  const key = await crypto.subtle.importKey("raw", enc.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return `${input}.${b64url(new Uint8Array(await crypto.subtle.sign("HMAC", key, enc.encode(input))))}`;
}

async function verifyAccess(token: string, secret: string): Promise<string | null> {
  const parts = token.split(".");
  if (parts.length !== 3) return null;
  const key = await crypto.subtle.importKey("raw", enc.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["verify"]);
  const ok = await crypto.subtle.verify("HMAC", key, from64(parts[2]!.replace(/-/g, "+").replace(/_/g, "/")), enc.encode(`${parts[0]}.${parts[1]}`));
  if (!ok) return null;
  try {
    const payload = JSON.parse(dec.decode(from64(parts[1]!.replace(/-/g, "+").replace(/_/g, "/")))) as { sub?: string; exp?: number };
    if (!payload.sub || !payload.exp || payload.exp < Math.floor(Date.now() / 1000)) return null;
    return payload.sub;
  } catch { return null; }
}

async function publicUser(db: D1Database, id: string) {
  const row = await db.prepare("SELECT id, email, display_name, cefr_level, learning_goal, locale, audio_sample_consent, consent_policy_version FROM users WHERE id = ?").bind(id).first<Record<string, unknown>>();
  if (!row) return null;
  return { ...row, audio_sample_consent: Boolean(row.audio_sample_consent) };
}

async function owner(request: Request, env: Env): Promise<string | null> {
  const auth = request.headers.get("Authorization") ?? "";
  if (!auth.startsWith("Bearer ")) return null;
  const id = await verifyAccess(auth.slice(7), env.JWT_SECRET);
  return id && await publicUser(env.DB, id) ? id : null;
}

async function readJson(request: Request): Promise<Record<string, unknown> | null> {
  try {
    const body = await request.json<unknown>();
    return body && typeof body === "object" && !Array.isArray(body) ? body as Record<string, unknown> : null;
  } catch { return null; }
}

async function refreshCookie(request: Request, env: Env, userId: string, family: string): Promise<string> {
  const raw = b64url(crypto.getRandomValues(new Uint8Array(36)));
  const now = Math.floor(Date.now() / 1000);
  await env.DB.prepare("INSERT INTO cloud_sessions (id, user_id, family_id, token_hash, expires_at, created_at) VALUES (?, ?, ?, ?, ?, ?)")
    .bind(crypto.randomUUID(), userId, family, await sha256(raw), now + 2592000, now).run();
  const secure = new URL(request.url).protocol === "https:" ? "; Secure" : "";
  return `fluent_refresh=${raw}; HttpOnly; SameSite=None; Path=/; Max-Age=2592000${secure}`;
}

async function issue(request: Request, env: Env, userId: string, family?: string) {
  const sessionFamily = family ?? crypto.randomUUID();
  const cookie = await refreshCookie(request, env, userId, sessionFamily);
  return json({ access_token: await signAccess(userId, env.JWT_SECRET), token_type: "bearer", user: await publicUser(env.DB, userId) }, { headers: { "Set-Cookie": cookie } });
}

type SrsCardRow = {
  id: string;
  next_review_at: number;
  repetitions: number;
  entry_id: string;
  lemma: string;
  ipa: string | null;
  definition: string;
  audio_url: string | null;
};

function srsCard(row: SrsCardRow) {
  const now = Math.floor(Date.now() / 1000);
  const audio = row.audio_url && /^https?:\/\//.test(row.audio_url) ? row.audio_url : null;
  return {
    id: row.id,
    entry: { id: row.entry_id, term: row.lemma, phonetic: row.ipa ?? "", meaning: row.definition, examples: [], synonyms: [], audio_url: audio },
    due: row.next_review_at <= now,
    reviews: Math.max(0, Math.min(1_000_000, Math.floor(row.repetitions))),
  };
}

type DictationDiff = { value: string; kind: "correct" | "missing" | "extra" | "mismatch" };

function dictationWords(value: string): string[] {
  return (value.toLowerCase().replace(/[’]/g, "'").match(/[a-z0-9]+(?:'[a-z0-9]+)*/g) ?? []);
}

function gradeDictation(reference: string, submitted: string) {
  const expected = dictationWords(reference);
  const actual = dictationWords(submitted);
  // LCS/Myers-equivalent token diff. This D1 prototype intentionally implements
  // the deterministic word diff only; it does not claim an ASR model score.
  const rows = expected.length + 1;
  const cols = actual.length + 1;
  const dp = Array.from({ length: rows }, () => new Uint16Array(cols));
  for (let i = 1; i < rows; i++) {
    for (let j = 1; j < cols; j++) {
      dp[i]![j] = expected[i - 1] === actual[j - 1]
        ? (dp[i - 1]![j - 1]! + 1)
        : Math.max(dp[i - 1]![j]!, dp[i]![j - 1]!);
    }
  }
  const parts: DictationDiff[] = [];
  const add = (kind: DictationDiff["kind"], value: string[]) => {
    if (!value.length) return;
    const text = value.join(" ").slice(0, 400);
    const last = parts[parts.length - 1];
    if (last && last.kind === kind) last.value = `${last.value} ${text}`.slice(0, 400);
    else if (parts.length < 600) parts.push({ value: text, kind });
  };
  let i = expected.length;
  let j = actual.length;
  const reverse: DictationDiff[] = [];
  while (i > 0 || j > 0) {
    if (i > 0 && j > 0 && expected[i - 1] === actual[j - 1]) {
      reverse.push({ value: expected[i - 1]!, kind: "correct" }); i--; j--;
    } else if (j > 0 && (i === 0 || dp[i]![j - 1]! >= dp[i - 1]![j]!)) {
      reverse.push({ value: actual[j - 1]!, kind: "extra" }); j--;
    } else {
      reverse.push({ value: expected[i - 1]!, kind: "missing" }); i--;
    }
  }
  reverse.reverse();
  for (const part of reverse) add(part.kind, part.value.split(" "));
  const correct = dp[expected.length]![actual.length]!;
  const score = expected.length ? Math.round((100 * correct / expected.length) * 100) / 100 : (actual.length ? 0 : 100);
  const feedback: string[] = [];
  if (score < 100) feedback.push("Có từ chưa khớp; hãy nghe lại đoạn ngắn.");
  return { score, difference: parts.slice(0, 600), feedback: feedback.slice(0, 20) };
}

// P0 public health/data-ledger metadata. D1 has no dataset_evidence table in
// the free preview database, so this is the checked-in evidence snapshot.
const DATA_LEDGER = {
  confirmed_rows: 56_244_294_134,
  dataset_count: 31,
  cloud_rows_stored: 0,
  generated_at: "2027-01-01T07:53:02.068273Z",
  source: "Hugging Face datasets-server /size + Hub API (public metadata only)",
  group_rows: { text: 56_230_985_907, audio: 12_712_332, curriculum: 595_895 },
  audio_hours: {
    measured_hours: 1_066.6,
    measurements: [{
      dataset: "espnet/yodas3.1",
      estimated_hours: 1_066.6,
      rows_counted: 4_076_191,
      configs_counted: 88,
      configs_missing: 15,
    }],
    claimed_by_spec: {
      yodas_v3_hours: 1_100_000,
      total_audio_hours: 2_185_056,
      commercial_safe_audio_hours: 2_083_356,
    },
    caveat: "The YODAS datasets-server metadata exposes about 4.07M rows (~1.07k hours); the 1.1M-hour figure is the upstream paper claim, not what the public metadata shows.",
    note: "Estimated audio hours from public datasets-server statistics only; not a stored total.",
  },
} as const;

// Bounded in-memory per-user limiter for AI routes. Isolates are ephemeral;
// the limit resets when an isolate is recycled or after the 60s window.
const AI_RATE_LIMIT = 20;
const aiRateWindows = new Map<string, number[]>();
function isAiRoute(path: string): boolean {
  return ["/api/v1/chat/", "/api/v1/tutor/", "/api/v1/writing/", "/api/v1/speech/", "/api/v1/rag/", "/api/v1/voice/"]
    .some((prefix) => path.startsWith(prefix));
}
function checkAiRateLimit(userId: string): { ok: true } | { ok: false; retryAfter: number } {
  const now = Date.now();
  const cutoff = now - 60_000;
  let recent = aiRateWindows.get(userId) ?? [];
  recent = recent.filter((stamp) => stamp > cutoff);
  if (recent.length >= AI_RATE_LIMIT) {
    aiRateWindows.set(userId, recent);
    return { ok: false, retryAfter: Math.max(1, Math.ceil((recent[0]! + 60_000 - now) / 1000)) };
  }
  recent.push(now);
  aiRateWindows.set(userId, recent);
  // Opportunistic eviction keeps the map bounded under long-lived isolates.
  if (aiRateWindows.size > 2_000) {
    for (const [key, stamps] of aiRateWindows) {
      if (!stamps.length || stamps[stamps.length - 1]! <= cutoff) aiRateWindows.delete(key);
    }
  }
  return { ok: true };
}

const serviceNames = ["writing", "speech", "voice", "rag"] as const;
type GatewayService = typeof serviceNames[number];
const unavailable = (service: GatewayService, code = "not_configured") => ({
  available: false, service, code, message: `${service} service is unavailable`,
});
const serviceReadiness = (service: GatewayService) => ({
  available: false, service, capabilities: [{ name: service, available: false, state: "unconfigured" }],
});
const writingStats = {
  word_count: 0, sentence_count: 0, average_sentence_length: 0, type_token_ratio: 0,
  cefr_distribution: { A1: 0, A2: 0, B1: 0, B2: 0, C1: 0, C2: 0 }, repeated_words: [],
};

const QUESTIONS = [
  { id: "a1-greeting", level: "A1", prompt: "Which sentence is a greeting?", choices: ["Good morning.", "Yesterday was rainy.", "I finished the report."], answer: 0 },
  { id: "a2-routine", level: "A2", prompt: "She ___ to work by bus every day.", choices: ["go", "goes", "going"], answer: 1 },
  { id: "b1-connector", level: "B1", prompt: "I stayed home ___ it was raining.", choices: ["because", "because of", "unless"], answer: 0 },
  { id: "b2-mixed", level: "B2", prompt: "If I had known, I ___ earlier.", choices: ["would leave", "would have left", "had left"], answer: 1 },
  { id: "c1-register", level: "C1", prompt: "Which option best expresses a careful qualification?", choices: ["This proves it.", "This suggests a possible effect.", "It is totally all."], answer: 1 },
  { id: "c2-idiom", level: "C2", prompt: "The new evidence barely scratches the surface of the ___ issue.", choices: ["perennial", "routine", "carefree"], answer: 0 },
];

// --- Grounded AI tutor helpers (deterministic; mirrors apps/api fluent_api/ai_tutor.py) ---
type TutorToken = { surface: string; lower: string; start: number; end: number; kind: "word" | "number" | "punct" };
function tutorTokenize(text: string): TutorToken[] {
  const tokens: TutorToken[] = [];
  let position = 0;
  const pattern = /[A-Za-z0-9]+(?:['’][A-Za-z0-9]+)*|\s+|[^\w\s]/g;
  let match: RegExpExecArray | null;
  while ((match = pattern.exec(text)) !== null) {
    const chunk = match[0];
    if (/^\s+$/.test(chunk)) continue;
    let start = match.index;
    const end = start + chunk.length;
    if (start < position) start = position;
    position = end;
    const kind: TutorToken["kind"] = /^[A-Za-z0-9]/.test(chunk) ? (/^\d+$/.test(chunk) ? "number" : "word") : "punct";
    tokens.push({ surface: chunk, lower: chunk.toLowerCase().replace(/’/g, "'"), start, end, kind });
  }
  return tokens;
}
function tutorWords(text: string): TutorToken[] { return tutorTokenize(text).filter((token) => token.kind !== "punct"); }
function tutorStats(text: string) {
  const tokens = tutorWords(text);
  const sentences = text.split(/[.!?]+/).filter((part) => part.trim().length > 0);
  const lower = tokens.map((token) => token.lower);
  const unique = new Set(lower);
  const counts = new Map<string, number>();
  for (const word of lower) counts.set(word, (counts.get(word) ?? 0) + 1);
  const repeated = [...counts.entries()].filter(([word, count]) => count >= 3 && word.length > 3).sort((a, b) => b[1] - a[1]).slice(0, 12).map(([word]) => word);
  const buckets: [string, number][] = [["A1", 6], ["A2", 8], ["B1", 10], ["B2", 13], ["C1", 17], ["C2", 22]];
  const distribution: Record<string, number> = { A1: 0, A2: 0, B1: 0, B2: 0, C1: 0, C2: 0 };
  for (const word of lower) {
    const bucket = buckets.find(([, ceiling]) => word.length <= ceiling);
    if (bucket) distribution[bucket[0]] = (distribution[bucket[0]] ?? 0) + 1;
  }
  const total = lower.length || 1;
  for (const key of Object.keys(distribution)) distribution[key] = Math.round((distribution[key]! / total) * 10000) / 10000;
  return {
    word_count: tokens.length,
    sentence_count: sentences.length,
    average_sentence_length: Math.round((tokens.length / Math.max(1, sentences.length)) * 1000) / 1000,
    type_token_ratio: Math.round((unique.size / total) * 10000) / 10000,
    cefr_distribution: distribution,
    repeated_words: repeated,
  };
}
function tutorGrammar(text: string) {
  const matches: { start: number; end: number; rule: string; message_vi: string; replacements: string[]; evidence: string }[] = [];
  const front = "aeiou";
  const aAn = /\b(a|an|A|An)\s+([A-Za-z]+)\b/g;
  let match: RegExpExecArray | null;
  while ((match = aAn.exec(text)) !== null) {
    const article = match[1]!;
    const noun = match[2]!;
    const lowerArticle = article.toLowerCase();
    const first = noun[0]!.toLowerCase();
    const wrong = (lowerArticle === "a" && front.includes(first) && !/^(uni|use|one|euro)/.test(noun.toLowerCase())) ||
      (lowerArticle === "an" && !front.includes(first) && /[a-zA-Z]/.test(noun[0]!));
    if (wrong) {
      matches.push({ start: match.index, end: match.index + match[0].length, rule: "a_vs_an",
        message_vi: "Dùng \"an\" trước nguyên âm, \"a\" trước phụ âm.",
        replacements: [(lowerArticle === "a" ? "an" : "a") + " " + noun], evidence: match[0] });
    }
  }
  const third = /\b(he|she|it|He|She|It)\s+(do|have|go|like|want|need|know|say|make|take)\b/g;
  while ((match = third.exec(text)) !== null) {
    const subject = match[1]!;
    const verb = match[2]!;
    const fixed = verb === "have" ? "has" : verb === "do" ? "does" : verb === "go" ? "goes" : verb + "s";
    matches.push({ start: match.index, end: match.index + match[0].length, rule: "third_person_s",
      message_vi: "Ngôi thứ ba số ít (he/she/it) cần động từ thêm -s/-es.",
      replacements: [subject + " " + fixed], evidence: match[0] });
  }
  const capitalI = /(?<![A-Za-z])i(?![A-Za-z])/g;
  while ((match = capitalI.exec(text)) !== null) {
    matches.push({ start: match.index, end: match.index + 1, rule: "capital_i",
      message_vi: "Đại từ \"I\" luôn viết hoa.", replacements: ["I"], evidence: match[0] });
  }
  const spaces = /  +/g;
  while ((match = spaces.exec(text)) !== null) {
    matches.push({ start: match.index, end: match.index + match[0].length, rule: "double_space",
      message_vi: "Chỉ dùng một dấu cách giữa các từ.", replacements: [" "], evidence: match[0] });
  }
  const beforePunct = /\s+([,.;:!?])/g;
  while ((match = beforePunct.exec(text)) !== null) {
    matches.push({ start: match.index, end: match.index + match[0].length, rule: "space_before_punctuation",
      message_vi: "Không đặt dấu cách trước dấu câu.", replacements: [match[1]!], evidence: match[0] });
  }
  matches.sort((a, b) => a.start - b.start || a.end - b.end);
  return matches.slice(0, 40);
}
function tutorAnalyze(text: string, cefr: string | null) {
  const limit = ({ A1: 10, A2: 14, B1: 18, B2: 22, C1: 26, C2: 30 } as Record<string, number>)[cefr ?? "B1"] ?? 18;
  const spans: { kind: "sentence" | "word"; text: string; start: number; end: number; detail: Record<string, unknown> }[] = [];
  const sentencePattern = /[^.!?]+[.!?]?/g;
  let match: RegExpExecArray | null;
  while ((match = sentencePattern.exec(text)) !== null && spans.length < 6) {
    const raw = match[0];
    const trimmed = raw.trim();
    if (!trimmed) continue;
    const count = tutorWords(trimmed).length;
    if (count > limit) {
      const offset = raw.length - raw.replace(/^\s+/, "").length;
      spans.push({ kind: "sentence", text: trimmed.slice(0, 400), start: match.index + offset, end: match.index + offset + trimmed.length, detail: { words: count, limit } });
    }
  }
  const seen = new Set<string>();
  for (const token of tutorWords(text)) {
    const syllables = Math.max(1, (token.lower.match(/[aeiouy]+/g) ?? []).length);
    if (token.lower.length >= 9 && syllables >= 3 && !seen.has(token.lower)) {
      seen.add(token.lower);
      spans.push({ kind: "word", text: token.surface, start: token.start, end: token.end, detail: { syllables } });
    }
    if (seen.size >= 8) break;
  }
  return { spans: spans.slice(0, 12), grammar: tutorGrammar(text), stats: tutorStats(text), engine: "deterministic-rules-v1" };
}

function tutorFeedback(reference: string, submitted: string, sourceName: string) {
  const expected = tutorWords(reference).map((token) => token.lower);
  const actual = tutorWords(submitted).map((token) => token.lower);
  const rows = expected.length + 1;
  const cols = actual.length + 1;
  const dp = Array.from({ length: rows }, () => new Uint16Array(cols));
  for (let i = 1; i < rows; i++) {
    for (let j = 1; j < cols; j++) {
      dp[i]![j] = expected[i - 1] === actual[j - 1] ? dp[i - 1]![j - 1]! + 1 : Math.max(dp[i - 1]![j]!, dp[i]![j - 1]!);
    }
  }
  const difference: { value: string; kind: "correct" | "missing" | "extra" | "mismatch" }[] = [];
  let i = expected.length; let j = actual.length;
  while (i > 0 || j > 0) {
    if (i > 0 && j > 0 && expected[i - 1] === actual[j - 1]) { difference.push({ value: expected[i - 1]!, kind: "correct" }); i--; j--; }
    else if (i > 0 && j > 0 && dp[i]![j] === dp[i - 1]![j - 1]!) { difference.push({ value: actual[j - 1]!, kind: "mismatch" }); i--; j--; }
    else if (j > 0 && (i === 0 || dp[i]![j] === dp[i]![j - 1]!)) { difference.push({ value: actual[j - 1]!, kind: "extra" }); j--; }
    else { difference.push({ value: expected[i - 1]!, kind: "missing" }); i--; }
  }
  difference.reverse();
  const correct = difference.filter((part) => part.kind === "correct").length;
  const score = expected.length === 0 ? 0 : Math.round((correct / expected.length) * 10000) / 100;
  const feedback: string[] = [];
  if (score < 100) feedback.push(`Bạn khớp ${correct}/${expected.length} từ so với bản gốc.`);
  const phonemes: { type: string; message_vi: string; word: string }[] = [];
  for (let k = 0; k < Math.min(expected.length, 80); k++) {
    const target = expected[k] ?? "";
    const heard = actual[k] ?? "";
    if (target === heard) continue;
    if (target.endsWith("s") !== heard.endsWith("s") || target.endsWith("ed") !== heard.endsWith("ed") || target.endsWith("ing") !== heard.endsWith("ing")) {
      phonemes.push({ type: "ending", message_vi: "Chú ý âm cuối / -s, -ed, -ing bị nuốt.", word: target });
    }
    if (((target.includes("v") && heard.includes("w")) || (target.includes("w") && heard.includes("v"))) && phonemes.length < 24) {
      phonemes.push({ type: "phoneme", message_vi: "Phân biệt âm /v/ và /w/.", word: target });
    }
  }
  return { score, difference: difference.slice(0, 2000), feedback: feedback.slice(0, 24), phonemes: phonemes.slice(0, 24), reference: reference.slice(0, 4000), source_name: sourceName, engine: "deterministic-diff-v1" };
}

async function tutorSearch(db: D1Database, query: string, limit: number) {
  const terms = tutorWords(query).map((token) => token.lower).slice(0, 8);
  if (terms.length === 0) return { hits: [], engine: "catalog-keyword-v1" };
  const like = terms.map(() => "lemma LIKE ?").join(" OR ");
  const vocabRows = await db.prepare(`SELECT id, lemma, definition, cefr_level, source_name FROM vocab_entries WHERE commercial_safe = 1 AND license_tier = 'commercial_safe' AND (${like}) ORDER BY frequency_rank IS NULL, frequency_rank LIMIT ?`).bind(...terms.map((term) => `%${term}%`), limit).all<{ id: string; lemma: string; definition: string; cefr_level: string | null; source_name: string }>();
  const lessonLike = terms.map(() => "title LIKE ?").join(" OR ");
  const lessonRows = await db.prepare(`SELECT id, title, cefr_level, source_name FROM lessons WHERE commercial_safe = 1 AND license_tier = 'commercial_safe' AND (${lessonLike}) LIMIT ?`).bind(...terms.map((term) => `%${term}%`), limit).all<{ id: string; title: string; cefr_level: string | null; source_name: string }>();
  const score = (value: string) => Math.round((terms.filter((term) => value.toLowerCase().includes(term)).length / terms.length) * 1000) / 1000;
  const hits = [
    ...(vocabRows.results ?? []).map((row) => ({ kind: "vocabulary" as const, id: row.id, title: row.lemma, level: row.cefr_level, score: score(row.lemma), snippet: (row.definition ?? "").slice(0, 200), source_name: row.source_name })),
    ...(lessonRows.results ?? []).map((row) => ({ kind: "lesson" as const, id: row.id, title: row.title, level: row.cefr_level, score: score(row.title), snippet: row.title.slice(0, 200), source_name: row.source_name })),
  ];
  hits.sort((a, b) => b.score - a.score || a.kind.localeCompare(b.kind) || a.id.localeCompare(b.id));
  return { hits: hits.slice(0, limit), engine: "catalog-keyword-v1" };
}

function tutorDialogue(turn: number, level: string, topic: string, goal: string) {
  const scaffold = ({
    A1: "Use one short sentence with \"I am ...\".",
    A2: "Use \"I like ... because ...\".",
    B1: "Give one reason and one example.",
    B2: "Compare two ideas and say which you prefer.",
    C1: "Argue both sides, then state your position.",
    C2: "Use a concessive structure (\"while ... , ...\").",
  } as Record<string, string>)[level] ?? "Give one reason and one example.";
  const opener = `You are practising: ${topic || "daily English"}. The goal is: ${goal || "conversational fluency"}.`;
  const ask = ["In one sentence, what did you do yesterday?", "Why did that matter to you?", "Now tell it again, but mention a detail you left out."][turn % 3]!;
  return { reply: `${opener} ${ask} ${scaffold}`.slice(0, 500), scaffold, engine: "scripted:socratic-v1", available_llm: false };
}
// --- Phase 1 free tutor: Gemini + deterministic fallback. Secrets stay in headers. ---
type ChatHistory = { role: "user" | "assistant"; content: string };
type ChatInput = { message: string; history: ChatHistory[]; cefr: string; topic: string };
const GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent";
const CHAT_SYSTEM = "Bạn là gia sư tiếng Anh thân thiện cho người học Việt Nam. Trả lời ngắn gọn, ưu tiên tiếng Anh đơn giản phù hợp trình độ CEFR. Khi người học viết sai tiếng Anh, chỉ ra lỗi và giải thích ngắn gọn bằng tiếng Việt, rồi đưa câu sửa tự nhiên. Luôn kết thúc bằng một câu hỏi mở để giữ hội thoại. Không bịa nguồn hay điểm số, không xuất HTML hay mã nguy hiểm. Luôn trả lời bằng văn bản thuần.";

function chatInput(body: Record<string, unknown> | null): ChatInput | null {
  if (!body || Object.keys(body).some((key) => !["message", "history", "cefr", "topic"].includes(key))) return null;
  if (typeof body.message !== "string" || !body.message.trim() || body.message.trim().length > 4000) return null;
  if (body.cefr !== undefined && (typeof body.cefr !== "string" || !["A1", "A2", "B1", "B2", "C1", "C2"].includes(body.cefr))) return null;
  if (body.topic !== undefined && (typeof body.topic !== "string" || body.topic.trim().length > 120)) return null;
  const rawHistory = body.history ?? [];
  if (!Array.isArray(rawHistory) || rawHistory.length > 50) return null;
  const history: ChatHistory[] = [];
  for (const item of rawHistory) {
    if (!item || typeof item !== "object" || Array.isArray(item)) return null;
    const entry = item as Record<string, unknown>;
    if (Object.keys(entry).some((key) => !["role", "content"].includes(key))) return null;
    if ((entry.role !== "user" && entry.role !== "assistant") || typeof entry.content !== "string"
        || !entry.content.trim() || entry.content.trim().length > 4000) return null;
    history.push({ role: entry.role, content: entry.content.trim() });
  }
  return { message: body.message.trim(), history, cefr: typeof body.cefr === "string" ? body.cefr : "B1", topic: typeof body.topic === "string" ? body.topic.trim() : "" };
}

function geminiAnswer(payload: unknown): string {
  if (!payload || typeof payload !== "object") return "";
  const candidates = (payload as { candidates?: unknown }).candidates;
  if (!Array.isArray(candidates)) return "";
  const text = candidates.map((candidate) => {
    if (!candidate || typeof candidate !== "object") return "";
    const content = (candidate as { content?: unknown }).content;
    const parts = content && typeof content === "object" ? (content as { parts?: unknown }).parts : null;
    return Array.isArray(parts) ? parts.map((part) => {
      if (!part || typeof part !== "object") return "";
      const chunk = (part as { text?: unknown }).text;
      return typeof chunk === "string" ? chunk : "";
    }).join("") : "";
  }).join("").trim();
  return text.slice(0, 8000);
}

function chatContext(cefr: string, topic: string): string {
  return `${CHAT_SYSTEM} Trình độ CEFR hiện tại: ${cefr}. Chủ đề buổi học: ${topic || "tiếng Anh hằng ngày"}.`;
}

async function fastApiGeminiChat(request: Request, input: ChatInput, history: ChatHistory[]): Promise<string> {
  // Cloudflare Workers in some colos (HK) are rejected by Gemini with 400
  // "User location is not supported" — FastAPI in Singapore can call it.
  const auth = request.headers.get("Authorization");
  if (!auth) return "";
  try {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 15000);
    const response = await fetch("https://fluent-ai-fastapi-free.onrender.com/api/v1/chat/nonstream", {
      method: "POST",
      headers: { Authorization: auth, "Content-Type": "application/json" },
      signal: controller.signal,
      body: JSON.stringify({ message: input.message, cefr: input.cefr, topic: input.topic, history: history.slice(-12) }),
    }).finally(() => clearTimeout(timer));
    if (!response.ok) { console.log("PROXY_HTTP", response.status, (await response.text()).slice(0,200)); return ""; }
    const data = await response.json() as {reply?: unknown};
    return typeof data.reply === "string" ? data.reply.slice(0, 8000) : "";
  } catch { return ""; }
}
async function geminiChat(env: Env, input: ChatInput, history: ChatHistory[]): Promise<string> {
  const key = (env.GOOGLE_API_KEY ?? "").trim();
  if (!key) return "";
  try {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 12000);
    const response = await fetch(GEMINI_URL, {
      method: "POST",
      headers: { "x-goog-api-key": key, "Content-Type": "application/json" },
      signal: controller.signal,
      body: JSON.stringify({
        systemInstruction: { parts: [{ text: chatContext(input.cefr, input.topic) }] },
        contents: [
          ...history.slice(-12).map((item) => ({ role: item.role === "user" ? "user" : "model", parts: [{ text: item.content }] })),
          { role: "user", parts: [{ text: input.message }] },
        ],
        generationConfig: { temperature: 0.7, maxOutputTokens: 320, candidateCount: 1 },
      }),
    }).finally(() => clearTimeout(timer));
    if (!response.ok) return "";
    return geminiAnswer(await response.json());
  } catch {
    // Network errors, aborts and provider outages all use the scripted tutor.
    return "";
  }
}

async function ensureTutorTable(db: D1Database): Promise<boolean> {
  try {
    await db.batch([
      db.prepare("CREATE TABLE IF NOT EXISTS tutor_messages (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, role TEXT NOT NULL CHECK (role IN ('user', 'assistant')), content TEXT NOT NULL, created_at INTEGER NOT NULL, expires_at INTEGER NOT NULL)"),
      db.prepare("CREATE INDEX IF NOT EXISTS ix_tutor_messages_owner_recent ON tutor_messages(user_id, created_at DESC)"),
    ]);

    return true;
  } catch {
    // An unmigrated database still must not break the tutor fallback.
    return false;
  }
}

async function chatHistory(db: D1Database, userId: string, now: number, supplied: ChatHistory[]): Promise<ChatHistory[]> {
  try {
    await db.prepare("DELETE FROM tutor_messages WHERE user_id = ? AND expires_at <= ?").bind(userId, now).run();
    const rows = await db.prepare("SELECT role, content FROM tutor_messages WHERE user_id = ? AND expires_at > ? ORDER BY created_at DESC, rowid DESC LIMIT 12").bind(userId, now).all<ChatHistory>();
    const stored = (rows.results ?? []).reverse();
    return stored.length ? stored.slice(-12) : supplied.slice(-12);
  } catch {
    return supplied.slice(-12);
  }
}

async function saveChatTurn(db: D1Database, userId: string, message: string, reply: string, now: number): Promise<void> {
  try {
    const expires = now + 24 * 60 * 60;
    await db.batch([
      db.prepare("INSERT INTO tutor_messages (id, user_id, role, content, created_at, expires_at) VALUES (?, ?, 'user', ?, ?, ?)").bind(crypto.randomUUID(), userId, message, now, expires),
      db.prepare("INSERT INTO tutor_messages (id, user_id, role, content, created_at, expires_at) VALUES (?, ?, 'assistant', ?, ?, ?)").bind(crypto.randomUUID(), userId, reply, now + 1, expires),
      db.prepare("DELETE FROM tutor_messages WHERE user_id = ? AND id NOT IN (SELECT id FROM tutor_messages WHERE user_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 50)").bind(userId, userId),
    ]);
  } catch {
    // History is bounded convenience data; a storage failure must not drop the reply.
  }
}

function chatChunks(text: string, size = 160): string[] {
  const chunks: string[] = [];
  let rest = text.trim();
  while (rest.length > 0) {
    if (rest.length <= size) { chunks.push(rest); break; }
    let cut = rest.lastIndexOf(" ", size);
    if (cut <= 0) cut = size;
    chunks.push(rest.slice(0, cut));
    rest = rest.slice(cut).trimStart();
  }
  return chunks.length ? chunks : [""];
}

function chatSse(text: string, engine: string, availableLlm: boolean): Response {
  const frames = chatChunks(text).map((delta) => `data: ${JSON.stringify({ delta })}\r\n`).join("\r\n");
  const body = `${frames}\r\ndata: ${JSON.stringify({ done: true, engine, available_llm: availableLlm })}\r\n\r\n`;
  return new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream; charset=utf-8", "Cache-Control": "no-cache, no-store", "X-Accel-Buffering": "no" } });
}

function scriptedChat(input: ChatInput, _history: ChatHistory[], turn: number): string {
  // Deterministic Socratic continuation; the learner's own message is never echoed
  // into the assistant turn as a fake correction or a fabricated model answer.
  return tutorDialogue(turn, input.cefr, input.topic, "").reply;
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const origin = request.headers.get("Origin");
    const allowed = origin === WEB_ORIGIN;
    const cors: Record<string, string> = allowed ? {
      "Access-Control-Allow-Origin": WEB_ORIGIN,
      "Access-Control-Allow-Credentials": "true",
      "Access-Control-Allow-Methods": "GET, POST, PATCH, DELETE, OPTIONS",
      "Access-Control-Allow-Headers": "Authorization, Content-Type",
      "Vary": "Origin",
    } : { "Vary": "Origin" };
    if (request.method === "OPTIONS") return new Response(null, { status: allowed ? 204 : 403, headers: cors });
    if (origin && !allowed) return json({ error: { code: "origin_not_allowed", message: "Origin not allowed" } }, { status: 403, headers: cors });
    const result = await this.handle(request, env);
    const headers = new Headers(result.headers);
    for (const [k, v] of Object.entries(cors)) headers.set(k, v);
    return new Response(result.body, { status: result.status, statusText: result.statusText, headers });
  },
  async handle(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);
    const path = url.pathname;
    const origin = request.headers.get("Origin");
    const allowed = origin === WEB_ORIGIN;
    const cors: Record<string, string> = allowed ? {
      "Access-Control-Allow-Origin": WEB_ORIGIN,
      "Access-Control-Allow-Credentials": "true",
      "Access-Control-Allow-Methods": "GET, POST, PATCH, DELETE, OPTIONS",
      "Access-Control-Allow-Headers": "Authorization, Content-Type",
      "Vary": "Origin",
    } : { "Vary": "Origin" };
    if (request.method === "OPTIONS") return new Response(null, { status: allowed ? 204 : 403, headers: cors });
    if (origin && !allowed) return json({ error: { code: "origin_not_allowed", message: "Origin not allowed" } }, { status: 403, headers: cors });
    const finish = (response: Response): Response => {
      const headers = new Headers(response.headers);
      for (const [key, value] of Object.entries(cors)) headers.set(key, value);
      return new Response(response.body, { status: response.status, statusText: response.statusText, headers });
    };
    try {
      if (request.method === "GET" && (path === "/healthz" || path === "/api/v1/healthz")) {
        const db = await env.DB.prepare("SELECT 1 AS ok").first<{ ok: number }>();
        return finish(json({ status: "ok", database: db?.ok === 1 ? "connected" : "unavailable", provider: "cloudflare-d1", api_surface: "prompt-1-minimal+reading-vocab" }));
      }
      if (request.method === "GET" && path === "/api/v1/data/ledger") {
        return finish(json(DATA_LEDGER));
      }
      if (request.method === "POST" && path === "/api/v1/auth/register") {
        const body = await readJson(request);
        const email = typeof body?.email === "string" ? normEmail(body.email) : "";
        const password = typeof body?.password === "string" ? body.password : "";
        const name = typeof body?.display_name === "string" ? body.display_name.trim().slice(0, 120) : "";
        const locale = body?.locale === "en" ? "en" : "vi";
        if (!isEmail(email) || password.length < 12 || password.length > 128 || !/[A-Z]/.test(password) || !/[a-z]/.test(password) || !/\d/.test(password) || !name) return json({ error: { code: "invalid_registration", message: "Invalid registration data" } }, { status: 422 });
        const existing = await env.DB.prepare("SELECT id FROM users WHERE email = ?").bind(email).first();
        if (existing) return json({ error: { code: "email_exists", message: "Email already registered" } }, { status: 409 });
        const id = crypto.randomUUID();
        const salt = crypto.getRandomValues(new Uint8Array(16));
        const passwordHash = await pbkdf2(password, salt);
        const now = Math.floor(Date.now() / 1000);
        await env.DB.prepare("INSERT INTO users (id, email, password_hash, display_name, locale, audio_sample_consent, consent_policy_version, consent_recorded_at, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)")
          .bind(id, email, passwordHash, name, locale, body?.audio_sample_consent === true ? 1 : 0, "privacy-v1", now, now, now).run();
        return issue(request, env, id);
      }
      if (request.method === "POST" && path === "/api/v1/auth/login") {
        const body = await readJson(request);
        const email = typeof body?.email === "string" ? normEmail(body.email) : "";
        const password = typeof body?.password === "string" ? body.password : "";
        const row = await env.DB.prepare("SELECT id, password_hash FROM users WHERE email = ?").bind(email).first<{ id: string; password_hash: string }>();
        // Run PBKDF2 even for unknown accounts to reduce timing-based account discovery.
        const candidate = row?.password_hash ?? `pbkdf2$sha256$100000$${b64(new Uint8Array(16))}$${b64(new Uint8Array(32))}`;
        const valid = await verifyPassword(password, candidate);
        if (!row || !valid) return json({ error: { code: "invalid_credentials", message: "Invalid credentials" } }, { status: 401 });
        return issue(request, env, row.id);
      }
      if (request.method === "POST" && path === "/api/v1/auth/refresh") {
        const cookie = request.headers.get("Cookie") ?? "";
        const raw = cookie.match(/(?:^|;\s*)fluent_refresh=([^;]+)/)?.[1];
        if (!raw) return json({ error: { code: "no_refresh", message: "Missing refresh token" } }, { status: 401 });
        const hash = await sha256(raw);
        const row = await env.DB.prepare("SELECT id, user_id, family_id, expires_at, revoked_at FROM cloud_sessions WHERE token_hash = ?").bind(hash).first<{ id: string; user_id: string; family_id: string; expires_at: number; revoked_at: number | null }>();
        if (!row) return json({ error: { code: "invalid_refresh", message: "Invalid refresh token" } }, { status: 401 });
        const now = Math.floor(Date.now() / 1000);
        if (row.revoked_at) {
          await env.DB.prepare("UPDATE cloud_sessions SET revoked_at = ? WHERE family_id = ? AND revoked_at IS NULL").bind(now, row.family_id).run();
          return json({ error: { code: "refresh_reuse", message: "Refresh token reused" } }, { status: 401 });
        }
        if (row.expires_at <= now) return json({ error: { code: "refresh_expired", message: "Refresh token expired" } }, { status: 401 });
        await env.DB.prepare("UPDATE cloud_sessions SET revoked_at = ? WHERE id = ?").bind(now, row.id).run();
        return issue(request, env, row.user_id, row.family_id);
      }
      if (request.method === "POST" && path === "/api/v1/auth/logout") {
        const raw = (request.headers.get("Cookie") ?? "").match(/(?:^|;\s*)fluent_refresh=([^;]+)/)?.[1];
        if (raw) await env.DB.prepare("UPDATE cloud_sessions SET revoked_at = ? WHERE token_hash = ?").bind(Math.floor(Date.now() / 1000), await sha256(raw)).run();
        return finish(new Response(null, { status: 204, headers: { "Set-Cookie": "fluent_refresh=; HttpOnly; SameSite=None; Path=/; Max-Age=0; Secure" } }));
      }
      const userId = await owner(request, env);
      if (userId && isAiRoute(path)) {
        const limit = checkAiRateLimit(userId);
        if (!limit.ok) {
          return finish(json({ error: { code: "rate_limited", message: "Too many AI requests; retry later" } }, {
            status: 429,
            headers: { "Retry-After": String(limit.retryAfter) },
          }));
        }
      }
      if (path.startsWith("/api/v1/privacy/") && !userId) {
        return json({ error: { code: "unauthenticated", message: "Authentication required" } }, { status: 401 });
      }
      if (path === "/api/v1/privacy/consent" && request.method === "GET") {
        if (!userId) return json({ error: { code: "unauthenticated", message: "Authentication required" } }, { status: 401 });
        const user = await env.DB.prepare("SELECT audio_sample_consent, consent_policy_version, consent_recorded_at FROM users WHERE id = ?").bind(userId).first<Record<string, unknown>>();
        return json({
          audio_sample_consent: Boolean(user?.audio_sample_consent), policy_version: user?.consent_policy_version ?? null,
          consent_recorded_at: user?.consent_recorded_at ?? null,
          history: [{ audio_sample_consent: Boolean(user?.audio_sample_consent),
            policy_version: user?.consent_policy_version ?? "privacy-v1",
            action: "current", created_at: user?.consent_recorded_at ?? 0 }],
        });
      }
      if (path === "/api/v1/privacy/consent" && request.method === "PATCH") {
        if (!userId) return json({ error: { code: "unauthenticated", message: "Authentication required" } }, { status: 401 });
        const body = await readJson(request);
        if (!body || Object.keys(body).some((key) => !["audio_sample_consent", "policy_version"].includes(key))
            || typeof body.audio_sample_consent !== "boolean"
            || (body.policy_version !== undefined && body.policy_version !== "privacy-v1")) {
          return json({ error: { code: "invalid_consent", message: "Invalid privacy consent" } }, { status: 422 });
        }
        const now = Math.floor(Date.now() / 1000);
        const consent = body.audio_sample_consent ? 1 : 0;
        await env.DB.prepare("UPDATE users SET audio_sample_consent = ?, consent_policy_version = ?, consent_recorded_at = ?, updated_at = ? WHERE id = ?").bind(consent, "privacy-v1", now, now, userId).run();
        return json({ audio_sample_consent: Boolean(consent), policy_version: "privacy-v1", action: "set", created_at: now });
      }
      if (path === "/api/v1/privacy/export" && request.method === "GET") {
        if (!userId) return json({ error: { code: "unauthenticated", message: "Authentication required" } }, { status: 401 });
        const account = await publicUser(env.DB, userId);
        const placements = await env.DB.prepare("SELECT status, answers FROM placement_attempts WHERE user_id = ? ORDER BY created_at").bind(userId).all<{ status: string; answers: string }>();
        const cards = await env.DB.prepare("SELECT vocab_entry_id, interval_days, repetitions FROM user_srs_cards WHERE user_id = ? ORDER BY vocab_entry_id").bind(userId).all<{ vocab_entry_id: string; interval_days: number; repetitions: number }>();
        const owner = account ? Object.fromEntries(Object.entries(account).filter(([key]) => key !== "password_hash")) : null;
        const payload = {
          schema_version: "fluent-export-v1", account: owner,
          owner_records: {
            placement_attempts: (placements.results ?? []).map((row) => ({ status: row.status, scoring_data: JSON.parse(row.answers || "{}") })),
            srs_cards: cards.results ?? [], documents: [], document_chunks: [], pronunciation_samples: [],
          },
          consent_history: [],
        };
        const response = new Response(JSON.stringify(payload), { status: 200, headers: { "Content-Type": "application/json; charset=utf-8", "Content-Disposition": 'attachment; filename="fluent-account.json"' } });
        return finish(response);
      }
      if (path === "/api/v1/privacy/account" && request.method === "DELETE") {
        if (!userId) return json({ error: { code: "unauthenticated", message: "Authentication required" } }, { status: 401 });
        const body = await readJson(request);
        if (body?.confirmation !== "DELETE MY DATA") return json({ error: { code: "invalid_confirmation", message: "Explicit deletion confirmation required" } }, { status: 422 });
        await env.DB.prepare("DELETE FROM user_srs_cards WHERE user_id = ?").bind(userId).run();
        await env.DB.prepare("DELETE FROM placement_attempts WHERE user_id = ?").bind(userId).run();
        await env.DB.prepare("DELETE FROM cloud_sessions WHERE user_id = ?").bind(userId).run();
        await env.DB.prepare("DELETE FROM users WHERE id = ?").bind(userId).run();
        return finish(json({ deleted: true, deleted_records: 1 }));
      }
      if (path === "/api/v1/dictation/grade" && request.method === "POST") {
        if (!userId) return json({ error: { code: "unauthenticated", message: "Authentication required" } }, { status: 401 });
        const body = await readJson(request);
        if (!body || typeof body.lesson_id !== "string" || typeof body.segment_id !== "string"
            || typeof body.text !== "string" || body.text.length > 8000 || !body.lesson_id.trim() || !body.segment_id.trim()) {
          return json({ error: { code: "invalid_dictation", message: "Invalid dictation request" } }, { status: 422 });
        }
        const segment = await env.DB.prepare("SELECT s.transcript, l.skill FROM lesson_segments s JOIN lessons l ON l.id = s.lesson_id WHERE s.lesson_id = ? AND s.id = ? AND l.commercial_safe = 1 AND l.license_tier = 'commercial_safe'").bind(body.lesson_id, body.segment_id).first<{ transcript: string; skill: string }>();
        if (!segment) return json({ error: { code: "not_found", message: "Commercial-safe lesson segment not found" } }, { status: 404 });
        // The D1 reading segments are lightweight rows; the standalone listening/
        // dictation transcription catalog is not present yet. Do not pretend
        // reading text is a listening exercise merely to return a score.
        if (segment.skill !== "listening") return json({ error: { code: "not_found", message: "Commercial-safe listening segment not found" } }, { status: 404 });
        return finish(json(gradeDictation(segment.transcript, body.text)));
      }
      if (path === "/api/v1/auth/me" && request.method === "GET") {
        if (!userId) return json({ error: { code: "unauthenticated", message: "Authentication required" } }, { status: 401 });
        return json(await publicUser(env.DB, userId));
      }
      if (path.startsWith("/api/v1/placement/") && !userId) return json({ error: { code: "unauthenticated", message: "Authentication required" } }, { status: 401 });
      if (path === "/api/v1/placement/current" && request.method === "GET") {
        let row = await env.DB.prepare("SELECT id, status, answers FROM placement_attempts WHERE user_id = ? AND status = 'active' ORDER BY created_at DESC LIMIT 1").bind(userId).first<{ id: string; status: string; answers: string }>();
        if (!row) {
          const id = crypto.randomUUID();
          await env.DB.prepare("INSERT INTO placement_attempts (id, user_id, status, answers, created_at) VALUES (?, ?, 'active', '{}', ?)").bind(id, userId, Math.floor(Date.now() / 1000)).run();
          row = { id, status: "active", answers: "{}" };
        }
        const answers = JSON.parse(row.answers || "{}") as Record<string, number>;
        const index = Math.min(Object.keys(answers).length, QUESTIONS.length - 1);
        const q = QUESTIONS[index]!;
        return json({ question: { id: q.id, level: q.level, prompt: q.prompt, choices: q.choices }, position: index + 1, total: QUESTIONS.length });
      }
      if ((path === "/api/v1/placement/answers" && request.method === "PATCH")
          || (path === "/api/v1/placement/submit" && request.method === "POST")) {
        const body = await readJson(request);
        const q = QUESTIONS.find((item) => item.id === body?.question_id);
        const choice = body?.choice;
        if (!q || !Number.isInteger(choice) || Number(choice) < 0 || Number(choice) >= q.choices.length) return json({ error: { code: "invalid_answer", message: "Invalid answer" } }, { status: 422 });
        let row = await env.DB.prepare("SELECT id, status, answers FROM placement_attempts WHERE user_id = ? AND status = 'active' ORDER BY created_at DESC LIMIT 1").bind(userId).first<{ id: string; status: string; answers: string }>();
        if (!row) {
          const id = crypto.randomUUID();
          await env.DB.prepare("INSERT INTO placement_attempts (id, user_id, status, answers, created_at) VALUES (?, ?, 'active', '{}', ?)").bind(id, userId, Math.floor(Date.now() / 1000)).run();
          row = { id, status: "active", answers: "{}" };
        }
        const answers = JSON.parse(row.answers || "{}") as Record<string, number>;
        answers[q.id] = Number(choice);
        if (body?.submit === true) {
          const correct = QUESTIONS.filter((item) => answers[item.id] === item.answer).length;
          let level = "A1";
          for (const item of QUESTIONS) if (answers[item.id] === item.answer) level = item.level;
          await env.DB.batch([
            env.DB.prepare("UPDATE placement_attempts SET status = 'submitted', answers = ? WHERE id = ?").bind(JSON.stringify(answers), row.id),
            env.DB.prepare("UPDATE users SET cefr_level = ?, updated_at = ? WHERE id = ?").bind(level, Math.floor(Date.now() / 1000), userId),
          ]);
          return json({ correct, total: QUESTIONS.length, cefr_level: level, demo_only: true });
        }
        await env.DB.prepare("UPDATE placement_attempts SET answers = ? WHERE id = ?").bind(JSON.stringify(answers), row.id).run();
        return json({ saved: true });
      }
      // Public commercial-safe reading catalog. These routes deliberately omit
      // credentials and never expose research-only content.
            if (request.method === "GET" && path === "/api/v1/reading") {
        const cefr = url.searchParams.get("cefr");
        const allowedCefr = cefr && ["A1", "A2", "B1", "B2", "C1", "C2"].includes(cefr) ? cefr : null;
        const limitParam = url.searchParams.get("limit");
        const limit = limitParam === null ? 50 : (/^\d{1,3}$/.test(limitParam) ? Math.min(100, Math.max(1, Number(limitParam))) : NaN);
        const offsetParam = url.searchParams.get("offset");
        const offset = offsetParam === null ? 0 : (/^\d{1,5}$/.test(offsetParam) ? Math.min(100000, Number(offsetParam)) : NaN);
        if (!Number.isInteger(limit) || !Number.isInteger(offset)) {
          return finish(json({ error: { code: "invalid_pagination", message: "Invalid limit or offset" } }, { status: 422 }));
        }
        const where = allowedCefr
          ? "skill = 'reading' AND commercial_safe = 1 AND license_tier = 'commercial_safe' AND cefr_level = ?"
          : "skill = 'reading' AND commercial_safe = 1 AND license_tier = 'commercial_safe'";
        const countStatement = allowedCefr
          ? env.DB.prepare(`SELECT COUNT(*) AS total FROM lessons WHERE ${where}`).bind(allowedCefr)
          : env.DB.prepare(`SELECT COUNT(*) AS total FROM lessons WHERE ${where}`);
        const totalRow = await countStatement.first<{ total: number }>();
        const listStatement = allowedCefr
          ? env.DB.prepare(`SELECT id, title, cefr_level AS level FROM lessons WHERE ${where} ORDER BY created_at DESC, id LIMIT ? OFFSET ?`).bind(allowedCefr, limit, offset)
          : env.DB.prepare(`SELECT id, title, cefr_level AS level FROM lessons WHERE ${where} ORDER BY created_at DESC, id LIMIT ? OFFSET ?`).bind(limit, offset);
        const result = await listStatement.all<{ id: string; title: string; level: string }>();
        return finish(json({
          items: (result.results ?? []).map((row) => ({ id: row.id, title: row.title, topic: row.title.slice(0, 120), level: row.level })),
          total: Number(totalRow?.total ?? 0), limit, offset,
        }));
      }
      if (request.method === "GET" && path.startsWith("/api/v1/reading/") && !path.endsWith("/questions")) {
        const lessonId = decodeURIComponent(path.slice("/api/v1/reading/".length));
        const lesson = await env.DB.prepare("SELECT id, title, cefr_level AS level FROM lessons WHERE id = ? AND skill = 'reading' AND commercial_safe = 1 AND license_tier = 'commercial_safe'").bind(lessonId).first<{ id: string; title: string; level: string }>();
        if (!lesson) return json({ error: { code: "not_found", message: "Reading text not found" } }, { status: 404 });
        const segments = await env.DB.prepare("SELECT transcript FROM lesson_segments WHERE lesson_id = ? ORDER BY start_ms, end_ms LIMIT 50").bind(lessonId).all<{ transcript: string }>();
        const sections = (segments.results ?? []).map((segment, segmentIndex) => {
          let paragraphIndex = 0;
          const paragraphs: Array<Array<{ id: string; text: string }>> = [];
          for (const paragraph of segment.transcript.split("\n")) {
            if (!paragraph.trim()) continue;
            const words = paragraph.trim().split(/\s+/).slice(0, 500);
            paragraphs.push(words.map((word, wordIndex) => ({ id: `s${segmentIndex}-p${paragraphIndex}-w${wordIndex}`, text: word.slice(0, 120) })));
            paragraphIndex += 1;
          }
          return { paragraphs };
        }).filter((section) => section.paragraphs.length > 0);
        if (sections.length === 0) return json({ error: { code: "not_found", message: "Reading text not found" } }, { status: 404 });
        return finish(json({ id: lesson.id, title: lesson.title, level: lesson.level, topic: lesson.title.slice(0, 120), sections: sections.slice(0, 12), known_vocab_percent: null }));
      }
      if (request.method === "GET" && path.startsWith("/api/v1/reading/") && path.endsWith("/questions")) {
        const lessonId = decodeURIComponent(path.slice("/api/v1/reading/".length, -"/questions".length));
        const exists = await env.DB.prepare("SELECT id FROM lessons WHERE id = ? AND skill = 'reading' AND commercial_safe = 1 AND license_tier = 'commercial_safe'").bind(lessonId).first<{ id: string }>();
        if (!exists) return json({ error: { code: "not_found", message: "Reading text not found" } }, { status: 404 });
        const rows = await env.DB.prepare("SELECT id, prompt, choices_json, answer FROM reading_questions WHERE lesson_id = ? AND commercial_safe = 1 AND license_tier = 'commercial_safe' AND ordinal BETWEEN 1 AND 20 ORDER BY ordinal, id LIMIT 20").bind(lessonId).all<{ id: string; prompt: string; choices_json: string; answer: number }>();
        const questions = (rows.results ?? []).flatMap((row) => {
          try {
            const choices: unknown = JSON.parse(row.choices_json);
            if (!Array.isArray(choices) || choices.length < 2 || choices.length > 8 || !Number.isInteger(row.answer) || row.answer < 0 || row.answer >= choices.length || !row.id || row.id.length > 120 || !row.prompt || row.prompt.length > 400) return [];
            const valid = choices.every((item: unknown) => {
              if (!item || typeof item !== "object") return false;
              const choice = item as { id?: unknown; text?: unknown; evidence_span_ids?: unknown };
              return typeof choice.id === "string" && choice.id.length > 0 && choice.id.length <= 120 && typeof choice.text === "string" && choice.text.length > 0 && choice.text.length <= 400 && Array.isArray(choice.evidence_span_ids) && choice.evidence_span_ids.length <= 8 && choice.evidence_span_ids.every((span: unknown) => typeof span === "string" && span.length <= 120);
            });
            return valid ? [{ id: row.id, prompt: row.prompt, choices, answer: row.answer }] : [];
          } catch { return []; }
        });
        return finish(json(questions));
      }
      if (request.method === "GET" && path === "/api/v1/lessons") {
        const skill = url.searchParams.get("skill") ?? "listening";
        const cefr = url.searchParams.get("cefr");
        const limitText = url.searchParams.get("limit") ?? "50";
        if (!/^[a-z]{1,16}$/.test(skill) || !/^\d{1,3}$/.test(limitText)
            || Number(limitText) < 1 || Number(limitText) > 100
            || (cefr !== null && !["A1", "A2", "B1", "B2", "C1", "C2"].includes(cefr))
            || (url.searchParams.get("commercial_safe") !== null && url.searchParams.get("commercial_safe") !== "true")) {
          return json({ error: { code: "invalid_lesson_filter", message: "Invalid lesson filter" } }, { status: 422 });
        }
        const statement = cefr
          ? env.DB.prepare("SELECT id, title, cefr_level AS level, stream_url AS audio_url FROM lessons WHERE skill = ? AND cefr_level = ? AND commercial_safe = 1 AND license_tier = 'commercial_safe' ORDER BY created_at DESC, id LIMIT ?").bind(skill, cefr, Number(limitText))
          : env.DB.prepare("SELECT id, title, cefr_level AS level, stream_url AS audio_url FROM lessons WHERE skill = ? AND commercial_safe = 1 AND license_tier = 'commercial_safe' ORDER BY created_at DESC, id LIMIT ?").bind(skill, Number(limitText));
        const result = await statement.all<{ id: string; title: string; level: string; audio_url: string }>();
        return json({ items: (result.results ?? []).filter((row) => /^https?:\/\//.test(row.audio_url)) });
      }
      if (request.method === "GET" && path.startsWith("/api/v1/lessons/")) {
        // Listening lessons are part of the same static-Pages API surface.
        // Return only commercial-safe rows, including segment timing for WaveSurfer.
        if (!userId) return json({ error: { code: "unauthenticated", message: "Authentication required" } }, { status: 401 });
        const lessonId = decodeURIComponent(path.slice("/api/v1/lessons/".length));
        if (!lessonId || lessonId.length > 120 || lessonId.includes("/")) return json({ error: { code: "invalid_lesson", message: "Invalid lesson identifier" } }, { status: 422 });
        const lesson = await env.DB.prepare("SELECT id, title, cefr_level AS level, stream_url AS audio_url, source_name FROM lessons WHERE id = ? AND skill = 'listening' AND commercial_safe = 1 AND license_tier = 'commercial_safe'").bind(lessonId).first<{ id: string; title: string; level: string; audio_url: string; source_name: string }>();
        if (!lesson || !/^https?:\/\//.test(lesson.audio_url)) return json({ error: { code: "not_found", message: "Playable commercial-safe lesson not found" } }, { status: 404 });
        const segments = await env.DB.prepare("SELECT id, start_ms, end_ms, transcript FROM lesson_segments WHERE lesson_id = ? ORDER BY start_ms, end_ms LIMIT 350").bind(lessonId).all<{ id: string; start_ms: number; end_ms: number; transcript: string }>();
        if (!(segments.results ?? []).length) return json({ error: { code: "not_found", message: "Playable lesson segments not found" } }, { status: 404 });
        return finish(json({ ...lesson, segments: segments.results ?? [] }));
      }
      if (request.method === "GET" && path.startsWith("/api/v1/services/") && path.endsWith("/readiness")) {
        if (!userId) return json({ error: { code: "unauthenticated", message: "Authentication required" } }, { status: 401 });
        const service = path.slice("/api/v1/services/".length, -"/readiness".length);
        if (!serviceNames.includes(service as GatewayService)) return json({ error: { code: "not_found", message: "Unknown service" } }, { status: 404 });
        return finish(json(serviceReadiness(service as GatewayService)));
      }
      if (path === "/api/v1/writing/quick-check" && request.method === "POST") {
        if (!userId) return json({ error: { code: "unauthenticated", message: "Authentication required" } }, { status: 401 });
        const body = await readJson(request);
        if (!body || typeof body.text !== "string" || !body.text.trim() || body.text.length > 20000
            || (body.language !== undefined && body.language !== "en-US" && body.language !== "en-GB")) {
          return json({ error: { code: "invalid_writing", message: "Invalid writing request" } }, { status: 422 });
        }
        const local = tutorAnalyze(body.text, null);
        return finish(json({
          matches: local.grammar.map((m) => ({
            offset: m.start, length: m.end - m.start, message: m.message_vi, short_message: m.rule,
            replacements: m.replacements, context: m.evidence.slice(0, 120), rule_id: `core.${m.rule}`,
            rule_description: m.rule.replace("_", " "), rule_type: "grammar", highlight_color: "orange",
          })),
          stats: local.stats,
          grammar: { available: true, code: "local_rules", message: "Checked by the core API deterministic rules (not LanguageTool)." },
        }));
      }
      if (path === "/api/v1/writing/deep-grade" && request.method === "POST") {
        if (!userId) return json({ error: { code: "unauthenticated", message: "Authentication required" } }, { status: 401 });
        const body = await readJson(request);
        if (!body || typeof body.text !== "string" || !body.text.trim() || body.text.length > 20000
            || typeof body.prompt !== "string" || !body.prompt.trim() || body.prompt.length > 8000
            || (body.standard !== undefined && body.standard !== "ielts" && body.standard !== "cefr")
            || (body.rubric !== undefined && !["TR", "CC", "LR", "GRA"].includes(String(body.rubric)))) {
          return json({ error: { code: "invalid_writing", message: "Invalid writing request" } }, { status: 422 });
        }
        return finish(json({ ...unavailable("writing"), grade: null }));
      }
      if (request.method === "POST" && (path === "/api/v1/speech/recognize" || path === "/api/v1/speech/feedback")) {
        if (!userId) return json({ error: { code: "unauthenticated", message: "Authentication required" } }, { status: 401 });
        const isFeedback = path === "/api/v1/speech/feedback";
        const unavailableSpeech = (code: string) => isFeedback
          ? { ...unavailable("speech", code), diff: [], coaching: [], engine: "none" }
          : { ...unavailable("speech", code), transcript: null, confidence: null, engine: "none" };
        const contentType = request.headers.get("Content-Type") ?? "";
        if (!contentType.toLowerCase().startsWith("multipart/form-data;")) {
          return finish(json(unavailableSpeech("invalid_content_type")));
        }
        const body = await request.formData();
        const audio = body.get("audio");
        if (audio instanceof File && audio.size > 10 * 1024 * 1024) return finish(json(unavailableSpeech("invalid_audio_size")));
        if (!(audio instanceof File) || !["audio/mpeg", "audio/wav", "audio/webm", "audio/ogg"].includes(audio.type) || audio.size < 1) {
          return finish(json(unavailableSpeech("invalid_audio_type")));
        }
        const reference = body.get("reference_text");
        if (isFeedback && (typeof reference !== "string" || !reference.trim() || reference.length > 2000)) {
          return finish(json(unavailableSpeech("invalid_request")));
        }
        const user = await env.DB.prepare("SELECT audio_sample_consent FROM users WHERE id = ?").bind(userId).first<{ audio_sample_consent: number }>();
        if (!user?.audio_sample_consent) return finish(json(unavailableSpeech("audio_consent_required")));
        // Raw audio is validated in memory only and never persisted to D1.
        return finish(json(unavailableSpeech("not_configured")));
      }
      if (request.method === "POST" && (path === "/api/v1/speech/evaluate" || path === "/api/v1/rag/search" || path === "/api/v1/voice/route")) {
        if (!userId) return json({ error: { code: "unauthenticated", message: "Authentication required" } }, { status: 401 });
        if (path === "/api/v1/speech/evaluate") {
          const contentType = request.headers.get("Content-Type") ?? "";
          if (!contentType.toLowerCase().startsWith("multipart/form-data;")) {
            return finish(json({ ...unavailable("speech", "invalid_content_type"), status: "unavailable", segment_id: "", words: [], coaching_vi: [] }));
          }
          const body = await request.formData();
          const audio = body.get("audio");
          const reference = body.get("reference_text");
          const segment = body.get("segment_id");
          if (!(audio instanceof File) || !["audio/mpeg", "audio/wav", "audio/webm", "audio/ogg"].includes(audio.type)
              || audio.size < 1 || audio.size > 10 * 1024 * 1024 || typeof reference !== "string"
              || !reference.trim() || reference.length > 2000 || typeof segment !== "string"
              || !segment.trim() || segment.length > 120) {
            return finish(json({ ...unavailable("speech", "invalid_audio"), status: "unavailable", segment_id: "", words: [], coaching_vi: [] }));
          }
          const user = await env.DB.prepare("SELECT audio_sample_consent FROM users WHERE id = ?").bind(userId).first<{ audio_sample_consent: number }>();
          if (!user?.audio_sample_consent) return finish(json({ ...unavailable("speech", "audio_consent_required"), status: "unavailable" }));
          return finish(json({ ...unavailable("speech", "model_unavailable"), status: "unavailable", segment_id: segment, words: [], coaching_vi: [] }));
        }
        const body = await readJson(request);
        if (path === "/api/v1/rag/search") {
          if (!body || typeof body.query !== "string" || !body.query.trim() || body.query.length > 800
              || body.scope !== "lesson_only" && body.scope !== "user_docs"
              || Object.keys(body).some((key) => !["query", "scope", "top_k"].includes(key))) {
            return json({ error: { code: "invalid_rag", message: "Invalid RAG search request" } }, { status: 422 });
          }
          return finish(json({ available: false, hits: [], service: "rag", code: "not_configured" }));
        }
        if (path === "/api/v1/voice/route") {
          if (!body || (body.platform !== undefined && !["ios", "android", "windows", "macos", "linux", "unknown"].includes(String(body.platform)))) {
            return json({ error: { code: "invalid_voice", message: "Invalid voice route request" } }, { status: 422 });
          }
          return finish(json({ available: false, service: "voice", code: "not_configured",
            branch: "unavailable", transport: null, model_download_bytes: 0, explicit_user_choice: false, fallback_chain: [], reason: "voice service is unavailable" }));
        }
      }
      if (request.method === "GET" && path.startsWith("/api/v1/video-studies/") && !path.endsWith("/notes")) {
        if (!userId) return json({ error: { code: "unauthenticated", message: "Authentication required" } }, { status: 401 });
        return json({ error: { code: "not_implemented", message: "Video study source is not configured" } }, { status: 501 });
      }
      if (request.method === "POST" && path.startsWith("/api/v1/video-studies/") && path.endsWith("/notes")) {
        if (!userId) return json({ error: { code: "unauthenticated", message: "Authentication required" } }, { status: 401 });
        return json({ error: { code: "not_implemented", message: "Video study source is not configured" } }, { status: 501 });
      }
      if (request.method === "POST" && path === "/api/v1/tutor/text/analyze") {
        if (!userId) return json({ error: { code: "unauthenticated", message: "Authentication required" } }, { status: 401 });
        const body = await readJson(request);
        const text = typeof body?.text === "string" ? body.text : "";
        if (!text.trim() || text.length > 8000) return json({ error: { code: "invalid_text", message: "Text must be 1-8000 characters" } }, { status: 422 });
        return finish(json(tutorAnalyze(text, typeof body?.cefr === "string" ? body.cefr : null)));
      }
      if (request.method === "POST" && path === "/api/v1/tutor/segment/feedback") {
        if (!userId) return json({ error: { code: "unauthenticated", message: "Authentication required" } }, { status: 401 });
        const body = await readJson(request);
        const lessonId = typeof body?.lesson_id === "string" ? body.lesson_id : "";
        const segmentId = typeof body?.segment_id === "string" ? body.segment_id : "";
        const transcript = typeof body?.transcript === "string" ? body.transcript : "";
        if (!lessonId || !segmentId || !transcript.trim() || transcript.length > 4000) return json({ error: { code: "invalid_request", message: "Invalid lesson, segment or transcript" } }, { status: 422 });
        const segment = await env.DB.prepare("SELECT l.source_name AS source_name, s.transcript AS transcript FROM lesson_segments s JOIN lessons l ON l.id = s.lesson_id WHERE s.id = ? AND s.lesson_id = ? AND l.commercial_safe = 1 AND l.license_tier = 'commercial_safe'").bind(segmentId, lessonId).first<{ source_name: string; transcript: string }>();
        if (!segment) return json({ error: { code: "not_found", message: "Commercial-safe lesson segment not found" } }, { status: 404 });
        return finish(json(tutorFeedback(segment.transcript, transcript, segment.source_name)));
      }
      if (request.method === "POST" && path === "/api/v1/tutor/catalog/search") {
        if (!userId) return json({ error: { code: "unauthenticated", message: "Authentication required" } }, { status: 401 });
        const body = await readJson(request);
        const query = typeof body?.query === "string" ? body.query : "";
        const limit = typeof body?.limit === "number" && Number.isInteger(body.limit) ? Math.min(10, Math.max(1, body.limit)) : 5;
        if (query.trim().length < 2 || query.length > 300) return json({ error: { code: "invalid_query", message: "Query must be 2-300 characters" } }, { status: 422 });
        return finish(json(await tutorSearch(env.DB, query, limit)));
      }
      // Chat owns its own routes; keep the speech/translation endpoints untouched.
      if (request.method === "POST" && path === "/api/v1/chat/stream") {
        if (!userId) return json({ error: { code: "unauthenticated", message: "Authentication required" } }, { status: 401 });
        const input = chatInput(await readJson(request));
        if (!input) return json({ error: { code: "invalid_chat", message: "Invalid chat request" } }, { status: 422 });
        const now = Math.floor(Date.now() / 1000);
        await ensureTutorTable(env.DB);
        const history = await chatHistory(env.DB, userId, now, input.history);
        const generated = (await geminiChat(env, input, history)) || (await fastApiGeminiChat(request, input, history));
        const engine = generated ? "llm:gemini-free" : "scripted:socratic-v1";
        const reply = generated || scriptedChat(input, history, history.filter((item) => item.role === "user").length);
        await saveChatTurn(env.DB, userId, input.message, reply, now);
        return finish(chatSse(reply, engine, Boolean(generated)));
      }
      if (request.method === "POST" && path === "/api/v1/tutor/dialogue/turn") {
        if (!userId) return json({ error: { code: "unauthenticated", message: "Authentication required" } }, { status: 401 });
        const body = await readJson(request);
        const turn = typeof body?.turn === "number" && Number.isInteger(body.turn) && body.turn >= 0 && body.turn <= 999 ? body.turn : 0;
        const cefr = typeof body?.cefr === "string" && ["A1", "A2", "B1", "B2", "C1", "C2"].includes(body.cefr) ? body.cefr : "B1";
        const topic = typeof body?.topic === "string" ? body.topic.slice(0, 120) : "";
        const goal = typeof body?.goal === "string" ? body.goal.slice(0, 200) : "";
        const scripted = tutorDialogue(turn, cefr, topic, goal);
        const generated = await geminiChat(env, {
          message: (goal || topic || `English conversation turn ${turn}`).slice(0, 4000),
          history: [], cefr, topic,
        }, []);
        return finish(json(generated
          ? { reply: generated.slice(0, 500), scaffold: scripted.scaffold, engine: "llm:gemini-free", available_llm: true }
          : scripted));
      }
      if (request.method === "GET" && path === "/api/v1/vocabulary/cards") {
        if (!userId) return json({ error: { code: "unauthenticated", message: "Authentication required" } }, { status: 401 });
        const dueParam = url.searchParams.get("due");
        const dueOnly = dueParam === null ? true : dueParam === "true" ? true : dueParam === "false" ? false : null;
        if (dueOnly === null) return json({ error: { code: "invalid_due_filter", message: "Invalid due filter" } }, { status: 422 });
        const limitParam = url.searchParams.get("limit");
        const limit = limitParam === null ? 100 : /^\d{1,4}$/.test(limitParam) ? Number(limitParam) : NaN;
        if (!Number.isInteger(limit) || limit < 1 || limit > 1000) return json({ error: { code: "invalid_limit", message: "Invalid card limit" } }, { status: 422 });
        const dueClause = dueOnly ? "AND c.next_review_at <= ?" : "";
        const statement = env.DB.prepare(`SELECT c.id, c.next_review_at, c.repetitions, v.id AS entry_id, v.lemma, v.ipa, v.definition, v.audio_url FROM user_srs_cards c JOIN vocab_entries v ON v.id = c.vocab_entry_id WHERE c.user_id = ? AND v.commercial_safe = 1 AND v.license_tier = 'commercial_safe' ${dueClause} ORDER BY c.next_review_at, c.id LIMIT ?`);
        const result = dueOnly
          ? await statement.bind(userId, Math.floor(Date.now() / 1000), limit).all<SrsCardRow>()
          : await statement.bind(userId, limit).all<SrsCardRow>();
        return finish(json({ cards: (result.results ?? []).map(srsCard) }));
      }
      if (request.method === "POST" && path === "/api/v1/vocabulary/cards") {
        if (!userId) return json({ error: { code: "unauthenticated", message: "Authentication required" } }, { status: 401 });
        const body = await readJson(request);
        const vocabEntryId = typeof body?.vocab_entry_id === "string" ? body.vocab_entry_id : "";
        if (!vocabEntryId || vocabEntryId.length > 120) return json({ error: { code: "invalid_vocabulary", message: "Invalid vocabulary identifier" } }, { status: 422 });
        const entry = await env.DB.prepare("SELECT id AS entry_id, lemma, ipa, definition, audio_url FROM vocab_entries WHERE id = ? AND commercial_safe = 1 AND license_tier = 'commercial_safe'").bind(vocabEntryId).first<Pick<SrsCardRow, "entry_id" | "lemma" | "ipa" | "definition" | "audio_url">>();
        if (!entry) return json({ error: { code: "not_found", message: "Commercial-safe vocabulary entry not found" } }, { status: 404 });
        const now = Math.floor(Date.now() / 1000);
        await env.DB.prepare("INSERT OR IGNORE INTO user_srs_cards (id, user_id, vocab_entry_id, interval_days, ease_factor, next_review_at, repetitions) VALUES (?, ?, ?, 0, 2.5, ?, 0)").bind(crypto.randomUUID(), userId, entry.entry_id, now).run();
        const row = await env.DB.prepare("SELECT id, next_review_at, repetitions FROM user_srs_cards WHERE user_id = ? AND vocab_entry_id = ?").bind(userId, entry.entry_id).first<{ id: string; next_review_at: number; repetitions: number }>();
        if (!row) return json({ error: { code: "temporarily_unavailable", message: "Cloud API unavailable" } }, { status: 503 });
        return finish(json(srsCard({ ...row, ...entry })));
      }
      if (request.method === "POST" && path.startsWith("/api/v1/vocabulary/cards/") && path.endsWith("/review")) {
        if (!userId) return json({ error: { code: "unauthenticated", message: "Authentication required" } }, { status: 401 });
        const cardId = decodeURIComponent(path.slice("/api/v1/vocabulary/cards/".length, -"/review".length));
        if (!cardId || cardId.length > 120 || cardId.includes("/")) return json({ error: { code: "invalid_card", message: "Invalid vocabulary card" } }, { status: 422 });
        const body = await readJson(request);
        if (body?.grade !== 1 && body?.grade !== 2 && body?.grade !== 3) return json({ error: { code: "invalid_grade", message: "Grade must be 1, 2, or 3" } }, { status: 422 });
        const current = await env.DB.prepare("SELECT id, interval_days, ease_factor, repetitions FROM user_srs_cards WHERE id = ? AND user_id = ?").bind(cardId, userId).first<{ id: string; interval_days: number; ease_factor: number; repetitions: number }>();
        if (!current) return json({ error: { code: "not_found", message: "Owner vocabulary card not found" } }, { status: 404 });
        const now = Math.floor(Date.now() / 1000);
        const ease = body.grade === 1 ? Math.max(1.3, current.ease_factor - 0.20) : body.grade === 3 ? Math.max(1.3, current.ease_factor + 0.10) : current.ease_factor;
        const intervalDays = body.grade === 1 ? 0 : Math.max(1, Math.round(Math.max(1, current.interval_days) * ease * (body.grade === 3 ? 1.5 : 1)));
        const nextReviewAt = body.grade === 1 ? now + 600 : now + intervalDays * 86400;
        await env.DB.prepare("UPDATE user_srs_cards SET interval_days = ?, ease_factor = ?, next_review_at = ?, repetitions = repetitions + 1 WHERE id = ? AND user_id = ?").bind(intervalDays, ease, nextReviewAt, cardId, userId).run();
        const row = await env.DB.prepare("SELECT c.id, c.next_review_at, c.repetitions, c.vocab_entry_id AS entry_id, v.lemma, v.ipa, v.definition, v.audio_url FROM user_srs_cards c JOIN vocab_entries v ON v.id = c.vocab_entry_id WHERE c.id = ? AND c.user_id = ? AND v.commercial_safe = 1 AND v.license_tier = 'commercial_safe'").bind(cardId, userId).first<SrsCardRow>();
        if (!row) return json({ error: { code: "not_found", message: "Owner vocabulary card not found" } }, { status: 404 });
        return finish(json(srsCard(row)));
      }
      if (request.method === "GET" && path.startsWith("/api/v1/vocabulary/")) {
        const term = decodeURIComponent(path.slice("/api/v1/vocabulary/".length)).trim().toLowerCase();
        if (!term || term.length > 120) return json({ error: { code: "invalid_vocabulary", message: "Invalid vocabulary identifier" } }, { status: 422 });
        const entry = await env.DB.prepare("SELECT id, lemma AS term, COALESCE(ipa, '') AS phonetic, definition AS meaning, audio_url FROM vocab_entries WHERE (id = ? OR lemma = ?) AND commercial_safe = 1 AND license_tier = 'commercial_safe' ORDER BY frequency_rank IS NULL, frequency_rank LIMIT 1").bind(term, term).first<{ id: string; term: string; phonetic: string; meaning: string; audio_url: string | null }>();
        if (!entry) return json({ error: { code: "not_found", message: "Commercial-safe vocabulary entry not found" } }, { status: 404 });
        return finish(json({ id: entry.id, term: entry.term, phonetic: entry.phonetic, meaning: entry.meaning, examples: [], synonyms: [], audio_url: entry.audio_url && /^https?:\/\//.test(entry.audio_url) ? entry.audio_url : null }));
      }
      return json({ error: { code: "not_found", message: "Route not found" } }, { status: 404 });
    } catch {
      return finish(json({ error: { code: "temporarily_unavailable", message: "Cloud API unavailable" } }, { status: 503 }));
    }
  },
};





