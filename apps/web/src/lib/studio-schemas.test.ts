import { describe, expect, it } from "vitest";
import { ytEmbedUrl } from "./embed-policy";
import {
  dictationGradeSchema, listeningLessonSchema, readingQuestionSchema, readingTextSchema,
  studyNoteSchema, videoStudySchema, vocabularyEntrySchema,
} from "./studio-schemas";

const connection = { id: "lesson-1", title: "A thoughtful pause", level: "B1", source_name: "Public language sample", audio_url: "https://audio.example.com/stream.mp3",
  segments: [{ id: "s1", start_ms: 0, end_ms: 2200, transcript: "There is still plenty of time." }],
};

describe("studio server contract guards", () => {
  it("accepts a bounded lesson and rejects an invalid transcript range or non-HTTP media source", () => {
    expect(listeningLessonSchema.safeParse(connection).success).toBe(true);
    expect(listeningLessonSchema.safeParse({ ...connection, audio_url: "javascript:alert(1)" }).success).toBe(false);
    expect(listeningLessonSchema.safeParse({ ...connection, segments: [{ ...connection.segments[0], end_ms: 0 }] }).success).toBe(false);
  });

  it("only builds an embed for a validated 11-character video ID", () => {
    expect(ytEmbedUrl("abcDEF_013x")).toBe("https://www.youtube-nocookie.com/embed/abcDEF_013x?rel=0&modestbranding=1&enablejsapi=1");
    expect(ytEmbedUrl("abcDEF_013x&autoplay=1")).toBeNull();
    expect(videoStudySchema.safeParse({ id: "v1", title: "One idea", youtube_id: "abcDEF_013x" }).success).toBe(true);
    expect(videoStudySchema.safeParse({ id: "v1", title: "One idea", youtube_id: "not-an-id" }).success).toBe(false);
  });

  it("validates text spans, lookup data and grades without accepting arbitrary objects", () => {
    expect(readingTextSchema.safeParse({ id: "r1", title: "A walk", level: "A2", topic: "travel", known_vocab_percent: 96,
      sections: [{ paragraphs: [[{ id: "w1", text: "A" }, { id: "w2", text: "walk." }]] }] }).success).toBe(true);
    expect(readingQuestionSchema.safeParse({ id: "q1", prompt: "Where?", choices: [{ id: "c1", text: "Outside", evidence_span_ids: ["w2"] }, { id: "c2", text: "Inside", evidence_span_ids: [] }], answer: 0 }).success).toBe(true);
    expect(vocabularyEntrySchema.safeParse({ id: "w1", term: "curiosity", phonetic: "/ˌkjʊəriˈɒsəti/", meaning: "Sự tò mò", examples: [], synonyms: [], audio_url: null }).success).toBe(true);
    expect(dictationGradeSchema.safeParse({ score: 91, feedback: ["Try again"], difference: [{ value: "there", kind: "mismatch" }] }).success).toBe(true);
    expect(dictationGradeSchema.safeParse({ score: 109, feedback: [], difference: [] }).success).toBe(false);
  });

  it("bounds a study note before sending it to the server", () => {
    expect(studyNoteSchema.safeParse({ at_seconds: 165, text: "Useful phrase" }).success).toBe(true);
    expect(studyNoteSchema.safeParse({ at_seconds: -1, text: "" }).success).toBe(false);
  });
});
