import { z } from "zod";

const cefrSchema = z.enum(["A1", "A2", "B1", "B2", "C1", "C2"]);

export const tutorStatsSchema = z.object({
  word_count: z.number().int().min(0).max(25_000),
  sentence_count: z.number().int().min(0).max(25_000),
  average_sentence_length: z.number().min(0).max(25_000),
  type_token_ratio: z.number().min(0).max(1),
  cefr_distribution: z.record(z.string(), z.number().min(0).max(1)),
  repeated_words: z.array(z.string().max(100)).max(30),
});
export type TutorStats = z.infer<typeof tutorStatsSchema>;

export const tutorSpanSchema = z.object({
  kind: z.enum(["word", "sentence"]),
  text: z.string().max(400),
  start: z.number().int().min(0).max(20_000),
  end: z.number().int().min(1).max(20_000),
  detail: z.record(z.string(), z.unknown()).default({}),
});
export type TutorSpan = z.infer<typeof tutorSpanSchema>;

export const tutorGrammarSchema = z.object({
  start: z.number().int().min(0).max(20_000),
  end: z.number().int().min(1).max(20_000),
  rule: z.string().max(80),
  message_vi: z.string().max(400),
  replacements: z.array(z.string().max(200)).max(8),
  evidence: z.string().max(200),
});
export type TutorGrammarMatch = z.infer<typeof tutorGrammarSchema>;

export const tutorTextSchema = z.object({
  spans: z.array(tutorSpanSchema).max(24),
  grammar: z.array(tutorGrammarSchema).max(40),
  stats: tutorStatsSchema,
  engine: z.string().max(80),
});
export type TutorText = z.infer<typeof tutorTextSchema>;

export const tutorSegmentFeedbackSchema = z.object({
  score: z.number().min(0).max(100),
  difference: z.array(z.object({
    value: z.string().max(200),
    kind: z.enum(["correct", "missing", "extra", "mismatch"]),
  })).max(2000),
  feedback: z.array(z.string().max(400)).max(24),
  phonemes: z.array(z.object({
    type: z.string().max(40), message_vi: z.string().max(400), word: z.string().max(120),
  })).max(24),
  reference: z.string().max(4000),
  source_name: z.string().max(160),
  engine: z.string().max(80),
});
export type TutorSegmentFeedback = z.infer<typeof tutorSegmentFeedbackSchema>;

export const tutorHitSchema = z.object({
  kind: z.enum(["lesson", "vocabulary"]),
  id: z.string().min(1).max(120),
  title: z.string().max(200),
  level: z.string().max(8).nullable(),
  score: z.number().min(0).max(1),
  snippet: z.string().max(400),
  source_name: z.string().max(160),
});
export type TutorHit = z.infer<typeof tutorHitSchema>;

export const tutorSearchSchema = z.object({
  hits: z.array(tutorHitSchema).max(10),
  engine: z.string().max(80),
});
export type TutorSearch = z.infer<typeof tutorSearchSchema>;

export const tutorDialogueSchema = z.object({
  reply: z.string().max(500),
  scaffold: z.string().max(200),
  engine: z.string().max(80),
  available_llm: z.boolean(),
});
export type TutorDialogue = z.infer<typeof tutorDialogueSchema>;

export const tutorCefrSchema = cefrSchema;
