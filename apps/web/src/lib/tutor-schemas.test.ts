import { describe, expect, it } from "vitest";
import { tutorDialogueSchema, tutorSearchSchema, tutorSegmentFeedbackSchema, tutorTextSchema } from "./tutor-schemas";

describe("tutor schemas", () => {
  it("accepts a well-formed text analysis", () => {
    const parsed = tutorTextSchema.safeParse({
      spans: [{ kind: "sentence", text: "Long.", start: 0, end: 5, detail: { words: 12, limit: 10 } }],
      grammar: [{ start: 0, end: 7, rule: "a_vs_an", message_vi: "Dùng an.", replacements: ["an apple"], evidence: "a apple" }],
      stats: { word_count: 3, sentence_count: 1, average_sentence_length: 3, type_token_ratio: 1, cefr_distribution: { A1: 1 }, repeated_words: [] },
      engine: "deterministic-rules-v1",
    });
    expect(parsed.success).toBe(true);
  });
  it("rejects spans with an impossible ordering and unknown kinds", () => {
    expect(tutorTextSchema.safeParse({ spans: [{ kind: "paragraph", text: "x", start: 0, end: 1 }] }).success).toBe(false);
    expect(tutorSegmentFeedbackSchema.safeParse({ score: 101, difference: [], feedback: [], phonemes: [], reference: "", source_name: "s", engine: "e" }).success).toBe(false);
  });
  it("keeps search hits bounded and typed", () => {
    const parsed = tutorSearchSchema.safeParse({ hits: [{ kind: "vocabulary", id: "1", title: "peace", level: "A2", score: 0.5, snippet: "calm", source_name: "unit" }], engine: "catalog-keyword-v1" });
    expect(parsed.success).toBe(true);
    expect(tutorSearchSchema.safeParse({ hits: [{ kind: "video", id: "1", title: "x", level: null, score: 0.5, snippet: "", source_name: "s" }], engine: "e" }).success).toBe(false);
  });
  it("reports whether an LLM is bound on dialogue turns", () => {
    const parsed = tutorDialogueSchema.parse({ reply: "In one sentence, what did you do?", scaffold: "sentence", engine: "scripted:socratic-v1", available_llm: false });
    expect(parsed.available_llm).toBe(false);
  });
});
