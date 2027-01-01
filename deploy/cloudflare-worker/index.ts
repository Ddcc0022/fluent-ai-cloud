interface Env {
  DB: D1Database;
  JWT_SECRET: string;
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

const QUESTIONS = [
  { id: "a1-greeting", level: "A1", prompt: "Which sentence is a greeting?", choices: ["Good morning.", "Yesterday was rainy.", "I finished the report."], answer: 0 },
  { id: "a2-routine", level: "A2", prompt: "She ___ to work by bus every day.", choices: ["go", "goes", "going"], answer: 1 },
  { id: "b1-connector", level: "B1", prompt: "I stayed home ___ it was raining.", choices: ["because", "because of", "unless"], answer: 0 },
  { id: "b2-mixed", level: "B2", prompt: "If I had known, I ___ earlier.", choices: ["would leave", "would have left", "had left"], answer: 1 },
  { id: "c1-register", level: "C1", prompt: "Which option best expresses a careful qualification?", choices: ["This proves it.", "This suggests a possible effect.", "It is totally all."], answer: 1 },
  { id: "c2-idiom", level: "C2", prompt: "The new evidence barely scratches the surface of the ___ issue.", choices: ["perennial", "routine", "carefree"], answer: 0 },
];

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const origin = request.headers.get("Origin");
    const allowed = origin === WEB_ORIGIN;
    const cors: Record<string, string> = allowed ? {
      "Access-Control-Allow-Origin": WEB_ORIGIN,
      "Access-Control-Allow-Credentials": "true",
      "Access-Control-Allow-Methods": "GET, POST, PATCH, OPTIONS",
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
      "Access-Control-Allow-Methods": "GET, POST, PATCH, OPTIONS",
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
      if (request.method === "GET" && path === "/healthz") {
        const db = await env.DB.prepare("SELECT 1 AS ok").first<{ ok: number }>();
        return finish(json({ status: "ok", database: db?.ok === 1 ? "connected" : "unavailable", provider: "cloudflare-d1", api_surface: "prompt-1-minimal+reading-vocab" }));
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
      if (path === "/api/v1/placement/answers" && request.method === "PATCH") {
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
        const statement = allowedCefr
          ? env.DB.prepare("SELECT id, title, cefr_level AS level FROM lessons WHERE skill = 'reading' AND commercial_safe = 1 AND license_tier = 'commercial_safe' AND cefr_level = ? ORDER BY created_at DESC, id LIMIT 100").bind(allowedCefr)
          : env.DB.prepare("SELECT id, title, cefr_level AS level FROM lessons WHERE skill = 'reading' AND commercial_safe = 1 AND license_tier = 'commercial_safe' ORDER BY created_at DESC, id LIMIT 100");
        const result = await statement.all<{ id: string; title: string; level: string }>();
        return finish(json({ items: (result.results ?? []).map((row) => ({ id: row.id, title: row.title, topic: row.title.slice(0, 120), level: row.level })) }));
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





