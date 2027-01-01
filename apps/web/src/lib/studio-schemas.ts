import { z } from "zod";

const boundedText = z.string().trim().min(1).max(400);
const mediaUrl = z.url().refine((value) => {
  // A media element must fetch a direct source, not execute page content.
  try {
    const protocol = new URL(value).protocol;
    return protocol === "https:" || protocol === "http:";
  } catch { return false; }
}, "Media URL must use HTTP(S)");

export const transcriptSegmentSchema = z.object({
  id: z.string().min(1).max(120),
  start_ms: z.number().int().nonnegative(),
  end_ms: z.number().int().positive(),
  transcript: boundedText,
}).refine(({ start_ms, end_ms }) => end_ms > start_ms);

export const listeningLessonSchema = z.object({
  id: z.string().min(1).max(120),
  title: boundedText,
  level: z.enum(["A1", "A2", "B1", "B2", "C1", "C2"]),
  audio_url: mediaUrl,
  source_name: z.string().min(1).max(200),
  segments: z.array(transcriptSegmentSchema).min(1).max(350),
});
export type ListeningLesson = z.infer<typeof listeningLessonSchema>;

export const lessonListSchema = z.object({ items: z.array(z.object({
  id: z.string().min(1).max(120), title: boundedText,
  level: listeningLessonSchema.shape.level,
  audio_url: mediaUrl,
})).max(100) });
export type LessonList = z.infer<typeof lessonListSchema>;

export const dictationGradeSchema = z.object({
  score: z.number().min(0).max(100), feedback: z.array(z.string().max(600)).max(20),
  difference: z.array(z.object({
    value: z.string().max(400), kind: z.enum(["correct", "missing", "extra", "mismatch"]),
  })).max(600),
});
export type DictationGrade = z.infer<typeof dictationGradeSchema>;

const wordSpanSchema = z.object({ id: z.string().min(1).max(120), text: z.string().min(1).max(120) });
export const readingTextSchema = z.object({
  id: z.string().min(1).max(120), title: boundedText, level: listeningLessonSchema.shape.level,
  topic: z.string().min(1).max(120),
  sections: z.array(z.object({
    paragraphs: z.array(z.array(wordSpanSchema).min(1).max(500)).min(1).max(80),
  })).min(1).max(12),
  known_vocab_percent: z.number().min(0).max(100).nullable(),
});
export type ReadingText = z.infer<typeof readingTextSchema>;

export const readingQuestionSchema = z.object({
  id: z.string().min(1).max(120), prompt: boundedText, choices: z.array(z.object({
    id: z.string().min(1).max(120), text: boundedText, evidence_span_ids: z.array(z.string().max(120)).max(8),
  })).min(2).max(8), answer: z.number().int().min(0).max(7),
});
export type ReadingQuestion = z.infer<typeof readingQuestionSchema>;

export const readingListSchema = z.object({ items: z.array(z.object({
  id: z.string().min(1).max(120), title: boundedText, topic: z.string().max(120), level: readingTextSchema.shape.level,
})), total: z.number().int().min(0).max(10_000_000).optional(), limit: z.number().int().min(1).max(100).optional(), offset: z.number().int().min(0).max(100_000).optional() });

export const vocabularyEntrySchema = z.object({
  id: z.string().min(1).max(120), term: boundedText,
  phonetic: z.string().max(240), meaning: boundedText,
  examples: z.array(z.string().max(500)).max(8), synonyms: z.array(z.string().max(120)).max(16),
  audio_url: mediaUrl.nullable(),
});
export type VocabularyEntry = z.infer<typeof vocabularyEntrySchema>;

export const vocabularyCardSchema = z.object({
  id: z.string().min(1).max(120), entry: vocabularyEntrySchema, due: z.boolean(), reviews: z.number().int().nonnegative().max(1_000_000),
});
export type VocabularyCard = z.infer<typeof vocabularyCardSchema>;
export const vocabularyDeckSchema = z.object({ cards: z.array(vocabularyCardSchema).max(1000) });

export const videoStudySchema = z.object({
  id: z.string().min(1).max(120), title: boundedText,
  youtube_id: z.string().regex(/^[A-Za-z0-9_-]{11}$/),
});
export type VideoStudy = z.infer<typeof videoStudySchema>;

export const studyNoteSchema = z.object({
  at_seconds: z.number().min(0).max(86_400), text: boundedText,
});
export type StudyNote = z.infer<typeof studyNoteSchema>;
