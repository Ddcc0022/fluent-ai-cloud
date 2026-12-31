import { z } from "zod";

const boundedText = z.string().trim().min(1).max(20_000);
const serviceSchema = z.enum(["writing", "speech", "voice", "rag"]);
const serviceStateSchema = z.enum(["ready", "unavailable", "unconfigured", "checking", "error"]);

export const capabilitySchema = z.object({
  name: z.string().trim().min(1).max(120),
  available: z.boolean(),
  state: serviceStateSchema,
  message: z.string().max(500).optional(),
});
export const readinessSchema = z.object({
  available: z.boolean(),
  service: serviceSchema,
  capabilities: z.array(capabilitySchema).max(16),
  message: z.string().max(500).optional(),
});
export type Readiness = z.infer<typeof readinessSchema>;

const suggestionSchema = z.object({
  offset: z.number().int().min(0).max(20_000),
  length: z.number().int().min(1).max(20_000),
  message: z.string().max(600),
  rule_id: z.string().max(160),
  replacements: z.array(z.string().max(600)).max(10),
});
export type WritingSuggestion = z.infer<typeof suggestionSchema>;
export const writingQuickSchema = z.object({
  available: z.boolean(),
  code: z.string().max(80).optional(),
  message: z.string().max(500).optional(),
  matches: z.array(suggestionSchema).max(1_000),
  stats: z.object({
    word_count: z.number().int().min(0).max(25_000),
    sentence_count: z.number().int().min(0).max(25_000),
    average_sentence_length: z.number().min(0).max(25_000),
    type_token_ratio: z.number().min(0).max(1),
    cefr_distribution: z.partialRecord(z.enum(["A1", "A2", "B1", "B2", "C1", "C2"]), z.number().min(0).max(1)),
    repeated_words: z.array(z.string().max(100)).max(30).default([]),
  }),
  grammar: z.object({
    available: z.boolean(), code: z.string().optional(), message: z.string().optional(),
  }).optional(),
});
export type WritingQuickCheck = z.infer<typeof writingQuickSchema>;

const criterionSchema = z.object({
  band: z.number().min(0).max(9).optional(),
  level: z.string().regex(/^[ABC][12]$/).optional(),
  explanation_vi: z.string().max(2_000),
});
export const writingDeepSchema = z.object({
  available: z.boolean(), code: z.string().max(80).optional(), message: z.string().max(500).optional(),
  grade: z.object({
    scores: z.object({ TR: criterionSchema, CC: criterionSchema, LR: criterionSchema, GRA: criterionSchema }),
    sentence_revisions: z.array(z.object({
      original: z.string().max(3_000), explanation_vi: z.string().max(2_000), upgraded: z.string().max(3_000),
    })).max(80),
    sample_answer: z.string().max(8_000),
  }).optional(),
});
export type WritingDeepGrade = z.infer<typeof writingDeepSchema>;

export const shadowingResultSchema = z.object({
  status: z.enum(["scored", "unavailable"]),
  segment_id: z.string().min(1).max(120),
  words: z.array(z.object({
    text: z.string().max(80), ipa: z.string().max(120), start_s: z.number().min(0).max(30), end_s: z.number().min(0).max(30),
    score: z.number().min(0).max(100), status: z.enum(["assessed", "fallback"]), coaching_vi: z.string().max(500).optional(),
  })).max(300),
  scores: z.object({
    accuracy: z.number().min(0).max(100), fluency: z.number().min(0).max(100),
    completeness: z.number().min(0).max(100), stress: z.number().min(0).max(100), overall: z.number().min(0).max(100),
  }).optional(),
  wpm: z.number().min(0).max(1_000).optional(), intonation: z.number().min(0).max(100).optional(),
  pitch: z.object({ frame_hz: z.number().positive().max(1_000), points: z.array(z.object({
    t_s: z.number().max(30), reference_hz: z.number().positive().max(2_000).optional(), student_hz: z.number().positive().max(2_000).optional(),
  })).max(30_000) }).optional(),
  coaching_vi: z.array(z.string().max(600)).max(12).default([]),
}).refine((value) => value.status !== "scored" || Boolean(value.scores), { message: "Scored speech needs score values" });
export type ShadowingResult = z.infer<typeof shadowingResultSchema>;

export const documentsSchema = z.object({
  items: z.array(z.object({
    id: z.string().min(1).max(120), filename: z.string().min(1).max(255),
    mime_type: z.string().max(120), state: z.enum(["queued", "ingesting", "ready", "failed", "deleting"]),
  })).max(100),
});
export type DocumentList = z.infer<typeof documentsSchema>;
export const ragResultsSchema = z.object({
  available: z.boolean(),
  hits: z.array(z.object({
    document_id: z.string().min(1).max(120), chunk_id: z.string().min(1).max(120),
    content: boundedText, citation: z.object({ filename: z.string().max(255), page_number: z.number().int().min(1).optional(), heading: z.string().max(300).optional() }),
  })).max(5).default([]),
}).refine((value) => value.available || value.hits.length === 0, { message: "Unavailable retrieval cannot return hits" });
export type RagResults = z.infer<typeof ragResultsSchema>;

export const voiceReadinessSchema = z.object({
  status: z.enum(["planned", "unavailable", "ready"]),
  transport: z.enum(["webrtc", "browser_speech"]).optional(), model_download_bytes: z.number().int().min(0).max(10_000_000_000).default(0),
  session_ready: z.boolean().default(false),
  message: z.string().max(500).optional(),
  stages: z.array(z.object({ stage: z.string().max(32), state: z.enum(["available", "unavailable"]) })).max(16).optional(),
});
export type VoiceReadiness = z.infer<typeof voiceReadinessSchema>;

export const writingRequestSchema = z.object({
  prompt: z.string().trim().min(1).max(8_000), text: z.string().trim().min(1).max(20_000),
  standard: z.enum(["ielts", "cefr"]), rubric: z.enum(["TR", "CC", "LR", "GRA"]).default("TR"),
  language: z.enum(["en-US", "en-GB"]).default("en-US"),
});
export const documentQuerySchema = z.object({ query: z.string().trim().min(1).max(4_000) });
