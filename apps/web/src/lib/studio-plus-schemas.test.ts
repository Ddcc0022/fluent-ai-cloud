import { describe, expect, it } from "vitest";
import { ragResultsSchema, readinessSchema, shadowingResultSchema, writingDeepSchema, writingQuickSchema } from "./studio-plus-schemas";

describe("Prompt 5–8 gateway response boundaries", () => {
  it("keeps configured and unavailable service states distinct", () => {
    expect(readinessSchema.parse({ service: "speech", available: false, capabilities: [{ name: "evaluator", available: false, state: "unconfigured" }] }).capabilities[0]?.state).toBe("unconfigured");
    expect(readinessSchema.safeParse({ service: "speech", available: "yes", capabilities: [] }).success).toBe(false);
  });

  it("checks offsets and guards writing statistics before rendering feedback", () => {
    const check = { grammar: { available: true }, stats: { word_count: 12, sentence_count: 2, average_sentence_length: 6, type_token_ratio: .7, cefr_distribution: { A2: .5 }, repeated_words: [] }, matches: [{ offset: 0, length: 5, message: "Check spelling", rule_id: "SPELL", replacements: ["there"] }] };
    expect(writingQuickSchema.safeParse(check).success).toBe(true);
    expect(writingQuickSchema.safeParse({ ...check, stats: { ...check.stats, type_token_ratio: 1.4 } }).success).toBe(false);
    expect(writingQuickSchema.safeParse({ ...check, matches: [{ ...check.matches[0], length: 0 }] }).success).toBe(false);
    expect(writingQuickSchema.safeParse({ available: false, service: "writing", code: "not_configured", message: "Writing service is unavailable" }).success).toBe(false);
  });

  it("requires real four-criterion data only when deep grading is available", () => {
    expect(writingDeepSchema.safeParse({ available: false, code: "model_unavailable", message: "Not configured" }).success).toBe(true);
    const unavailable = writingDeepSchema.safeParse({
      available: false, service: "writing", code: "not_configured", message: "Writing service is unavailable", grade: null,
    });
    expect(unavailable.success).toBe(true);
    if (unavailable.success) expect(unavailable.data.grade).toBeNull();
    expect(writingDeepSchema.safeParse({ available: true, grade: { scores: {}, sentence_revisions: [], sample_answer: "Draft" } }).success).toBe(false);
  });

  it("never accepts speech scores from a not-yet-scored response", () => {
    expect(shadowingResultSchema.safeParse({ status: "unavailable", segment_id: "s1", words: [], coaching_vi: [] }).success).toBe(true);
    expect(shadowingResultSchema.safeParse({ status: "scored", segment_id: "s1", words: [], coaching_vi: [] }).success).toBe(false);
    expect(shadowingResultSchema.safeParse({ status: "scored", segment_id: "s1", words: [], coaching_vi: [], scores: { accuracy: 90, fluency: 91, completeness: 95, stress: 89, overall: 91 } }).success).toBe(true);
  });

  it("refuses citations when retrieval is explicitly unavailable", () => {
    const hit = { document_id: "d1", chunk_id: "c1", content: "A cited paragraph.", citation: { filename: "My notes.pdf" } };
    expect(ragResultsSchema.parse({ available: true, hits: [hit] }).hits).toHaveLength(1);
    expect(ragResultsSchema.safeParse({ available: false, hits: [hit] }).success).toBe(false);
    expect(ragResultsSchema.safeParse({ available: true, hits: Array.from({ length: 6 }, () => hit) }).success).toBe(false);
  });
});
