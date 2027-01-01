"use client";
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";
import { Link } from "@/i18n/navigation";
import { ServiceNotice, StoreBadge, StoreButton } from "@/components/ui/primitives";
import { StudioPlusPage } from "@/components/learn/studio-plus-ui";
import { gradeDictation, useLessonList, useListeningLesson } from "@/lib/studio-api";
import type { DictationGrade, LessonList, ListeningLesson } from "@/lib/studio-schemas";

const RATES = [0.5, 0.75, 1, 1.25, 1.5] as const;
const isLessonId = (value: string) => /^[A-Za-z0-9_-]{1,120}$/.test(value);
function firstWordOf(transcript: string): string {
  const match = transcript.trim().match(/[A-Za-z][A-Za-z']*/);
  return match ? match[0] : "";
}
function fmtSeconds(seconds: number) { return `${Math.floor(seconds / 60)}:${Math.floor(seconds % 60).toString().padStart(2, "0")}`; }

function diffLabelKey(kind: DictationGrade["difference"][number]["kind"]): "diffCorrect" | "diffMissing" | "diffExtra" | "diffMismatch" {
  if (kind === "correct") return "diffCorrect";
  if (kind === "missing") return "diffMissing";
  if (kind === "extra") return "diffExtra";
  return "diffMismatch";
}

export default function DictationPage() {
  return <Suspense fallback={<main className="page-shell learn-page"><p className="reading-muted">Loading dictation…</p></main>}><DictationContent /></Suspense>;
}

function DictationContent() {
  const t = useTranslations();
  const selected = useSearchParams().get("lesson");
  const requestedId = selected && isLessonId(selected) ? selected : null;
  const listQuery = useLessonList();
  const [pickedId, setPickedId] = useState<string | null>(null);
  const lessonId = requestedId ?? pickedId ?? "";
  const lessonQuery = useListeningLesson(lessonId);
  const lessons: LessonList["items"] = listQuery.result.status === "ready" ? listQuery.result.data.items : [];
  const lesson = lessonQuery.result.status === "ready" ? lessonQuery.result.data : null;
  const lessonMissing = Boolean(lessonId) && lessonQuery.result.status === "missing";

  return <StudioPlusPage
    eyebrow={t("dictationEyebrow")} title={t("dictationHeroTitle")} accent={t("dictationHeroAccent")} intro={t("dictationHeroIntro")} tone="sky"
    aside={<DictationLessonPicker lessons={lessons} activeId={lessonId} onPick={setPickedId} loading={listQuery.result.status === "missing"} />}
  >
    {!lessonId && <section className="plus-panel">
      <p className="learn-section-label">01 / {t("lessonList")}</p>
      <h2>{t("dictationNoLessons")}</h2>
      <ServiceNotice eyebrow={t("preview")} title={t("lessonsUnavailable")}>{t("dictationNoLessonsCopy")}</ServiceNotice>
      <Link href="/learn/listening" className="plus-return">{t("listeningTitle")} →</Link>
    </section>}
    {lessonMissing && <section className="plus-panel">
      <p className="learn-section-label">01 / {t("lessonPlayback")}</p>
      <h2>{t("lessonsUnavailable")}</h2>
      <p className="plus-note">{t("dictationLessonMissing")}</p>
      <Link href="/learn/listening" className="plus-return">{t("listeningTitle")} →</Link>
    </section>}
    {lesson && <DictationStudio key={lesson.id} lesson={lesson} />}
  </StudioPlusPage>;
}

function DictationLessonPicker({ lessons, activeId, onPick, loading }: {
  lessons: LessonList["items"]; activeId: string; onPick: (id: string) => void; loading: boolean;
}) {
  const t = useTranslations();
  return <section className="plus-panel dictation-picker" aria-label={t("lessonList")}>
    <div className="plus-panel-head">
      <div><p className="learn-section-label">{t("lessonList")}</p><h2 className="dictation-aside-title">{t("listeningTitle")}</h2></div>
      <StoreBadge tone={lessons.length > 0 ? "mint" : "sun"}>{lessons.length}</StoreBadge>
    </div>
    {lessons.length === 0
      ? <p className="plus-note">{loading ? t("dictationLessonLoading") : t("dictationNoLessonsCopy")}</p>
      : <ul className="dictation-lesson-list">
        {lessons.map((item) => <li key={item.id}>
          <button type="button" className="dictation-lesson-btn" aria-pressed={item.id === activeId} onClick={() => onPick(item.id)}>
            <span className="dictation-lesson-level">{item.level}</span>
            <strong>{item.title}</strong>
          </button>
        </li>)}
      </ul>}
    <Link href="/learn/listening" className="plus-return">{t("listeningTitle")} →</Link>
  </section>;
}

export function DictationStudio({ lesson }: { lesson: ListeningLesson }) {
  const t = useTranslations();
  const audioRef = useRef<HTMLAudioElement>(null);
  const [index, setIndex] = useState(0);
  const [speed, setSpeed] = useState(1);
  const [loop, setLoop] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [audioError, setAudioError] = useState(false);
  const [draft, setDraft] = useState("");
  const [grading, setGrading] = useState(false);
  const [grade, setGrade] = useState<DictationGrade | null>(null);
  const [gradeError, setGradeError] = useState("");
  const [hint, setHint] = useState(false);
  const [scores, setScores] = useState<Record<string, number>>({});
  const [finished, setFinished] = useState(false);
  const segment = lesson.segments[Math.min(index, lesson.segments.length - 1)]!;
  const sessionAverage = useMemo(() => {
    const values = Object.values(scores);
    return values.length === 0 ? null : Math.round(values.reduce((sum, value) => sum + value, 0) / values.length);
  }, [scores]);

  useEffect(() => {
    const audio = audioRef.current;
    if (!audio) return;
    audio.playbackRate = speed;
    audio.loop = loop;
  }, [speed, loop]);

  const seek = useCallback((id: string) => {
    const target = lesson.segments.find((item) => item.id === id);
    const audio = audioRef.current;
    if (!target || !audio) return;
    try { audio.currentTime = target.start_ms / 1000; } catch { /* metadata not loaded yet */ }
  }, [lesson.segments]);

  useEffect(() => {
    const audio = audioRef.current;
    if (audio) try { audio.pause(); } catch { /* ignore */ }
    setPlaying(false);
  }, [lesson.id]);

  function startPlayback() {
    const audio = audioRef.current;
    if (!audio || audioError) return;
    void audio.play().then(() => setPlaying(true)).catch(() => { setAudioError(true); setPlaying(false); });
  }
  function onEnded() {
    setPlaying(false);
    // `audio.loop` replays the current sentence; otherwise advance to the next sentence.
    if (loop || !audioRef.current || index + 1 >= lesson.segments.length) {
      if (!loop && index + 1 >= lesson.segments.length) setFinished(true);
      return;
    }
    selectSegment(index + 1);
  }
  function togglePlayback() {
    const audio = audioRef.current;
    if (!audio || audioError) return;
    if (!audio.paused) { audio.pause(); setPlaying(false); return; }
    startPlayback();
  }
  function replay() {
    seek(segment.id);
    startPlayback();
  }
  function selectSegment(next: number) {
    if (next < 0 || next >= lesson.segments.length) return;
    setIndex(next); setDraft(""); setGrade(null); setGradeError(""); setHint(false); setFinished(false);
    seek(lesson.segments[next]!.id);
  }

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (target?.matches("textarea, input, select, [contenteditable='true']")) return;
      if (event.key === " ") { event.preventDefault(); togglePlayback(); }
      else if (event.key === "Tab" && !event.shiftKey) { event.preventDefault(); setLoop((value) => !value); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  async function checkDraft() {
    if (!draft.trim() || grading) return;
    setGrading(true); setGradeError("");
    const result = await gradeDictation({ text: draft, lesson_id: lesson.id, segment_id: segment.id });
    setGrading(false);
    if (result.status === "ready") {
      setGrade(result.data);
      setScores((current) => ({ ...current, [segment.id]: Math.max(current[segment.id] ?? 0, result.data.score) }));
      return;
    }
    setGrade(null);
    setGradeError(t("gradeUnavailableCopy"));
  }

  const wordCount = draft.trim() ? draft.trim().split(/\s+/).filter(Boolean).length : 0;
  const firstWord = firstWordOf(segment.transcript);

  return <div className="dictation-studio">
    <section className="plus-panel dictation-audio" aria-label={t("lessonPlayback")}>
        <div className="plus-panel-head">
        <div><p className="learn-section-label">01 / {t("lessonPlayback")}</p><h2>{lesson.title}</h2></div>
        <StoreBadge tone={finished ? "mint" : "sky"}>{finished ? t("dictationFinished") : `${lesson.level} · ${lesson.source_name}`}</StoreBadge>
      </div>
      <audio ref={audioRef} src={lesson.audio_url} preload="metadata" onEnded={onEnded} onPause={() => setPlaying(false)} onError={() => setAudioError(true)} />
      <div className="dictation-transport">
          <button type="button" className="play-button" aria-label={playing ? "Pause" : "Play"} aria-pressed={playing} onClick={togglePlayback} disabled={finished && !playing}>{playing ? "Ⅱ" : "▶"}</button>
          <button type="button" className="player-loop" aria-pressed={loop} onClick={() => setLoop((value) => !value)}>↻ {t("playbackLoop")}</button>
          <label className="dictation-rate">{t("playbackSpeed")}
            <select aria-label={t("playbackSpeed")} value={speed} onChange={(event) => setSpeed(Number(event.target.value))}>
              {RATES.map((rate) => <option key={rate} value={rate}>{rate}x</option>)}
            </select>
          </label>
          <span className="ui-numeric dictation-time">{fmtSeconds(segment.start_ms / 1000)}–{fmtSeconds(segment.end_ms / 1000)}</span>
          <button type="button" className="secondary dictation-replay" onClick={replay}>↺ {t("dictationReplay")}</button>
      </div>
      <p className="plus-note">{audioError ? `${t("audioUnavailable")}: ${t("audioMissingCopy")}` : t("dictationPlaybackTip")}</p>
      <div className="dictation-segments" role="tablist" aria-label={t("transcript")}>
        {lesson.segments.map((item, i) => <button key={item.id} type="button" role="tab" aria-selected={i === index} className="dictation-segment" data-active={i === index || undefined} onClick={() => selectSegment(i)}>
          <span className="ui-numeric">{String(i + 1).padStart(2, "0")}</span>
          <small className="ui-numeric">{fmtSeconds(item.start_ms / 1000)}</small>
          {scores[item.id] !== undefined && <em className="ui-numeric">{Math.round(scores[item.id]!)}%</em>}
        </button>)}
      </div>
    </section>

    <section className="plus-panel dictation-answer" aria-labelledby="dictation-answer-title">
      <div className="plus-panel-head">
        <div><p className="learn-section-label">02 / {t("dictationTitlePage")}</p><h2 id="dictation-answer-title">{t("dictationTitle")}</h2></div>
        {sessionAverage !== null && <StoreBadge tone="mint">{t("dictationSessionScore")}: {sessionAverage}%</StoreBadge>}
      </div>
      <p className="plus-note">{t("dictationStudyHint")}</p>
      <form className="dictation-form" onSubmit={(event) => { event.preventDefault(); void checkDraft(); }}>
        <label htmlFor="dictation-answer">{t("dictationTypeLabel")}</label>
        <textarea id="dictation-answer" required value={draft} maxLength={8000} rows={4} disabled={grading}
          placeholder={t("dictationTypePlaceholder")} onChange={(event) => { setDraft(event.target.value); setGrade(null); setGradeError(""); }} />
        <div className="dictation-submit">
          <span className="ui-numeric">{wordCount} {t("writingWords").toLowerCase()}</span>
          <div className="dictation-actions">
            <button type="button" className="dictation-link" aria-pressed={hint} onClick={() => setHint((value) => !value)}>{hint ? t("dictationHideHint") : t("dictationHint")}</button>
            <StoreButton type="button" variant="quiet" disabled={!draft} onClick={() => { setDraft(""); setGrade(null); setGradeError(""); }}>{t("dictationClear")}</StoreButton>
            <StoreButton type="submit" disabled={!draft.trim() || grading}>{grading ? t("dictationChecking") : t("dictationCheck")}</StoreButton>
          </div>
        </div>
      </form>
      {hint && <p className="plus-note dictation-answer-reveal"><strong>{t("dictationHint")}:</strong> {firstWord}…</p>}
      {gradeError && <p className="error" role="alert">{gradeError}</p>}
      {grade && <div className="learn-result dictation-result" aria-live="polite">
        <div className="grade-score">
          <div><span>{t("gradeScore")}</span><strong>{Math.round(grade.score)}<small>{t("dictationScoreBig")}</small></strong></div>
          <div className="grade-track" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(grade.score)}><span style={{ width: `${Math.max(0, Math.min(100, grade.score))}%` }} /></div>
        </div>
        <div className="diff-heading"><h3>{t("diffTitle")}</h3><p>{t("diffNote")}</p></div>
        <div className="diff-words" aria-label={t("dictationWordDiffTip")}>
          {grade.difference.map((part, i) => <span key={i} data-kind={part.kind}><span className="sr-only">{t(diffLabelKey(part.kind))}: </span>{part.value} <small>{t(diffLabelKey(part.kind))}</small></span>)}
        </div>
        {grade.feedback.length > 0 && <div className="grade-notes"><h3>{t("gradePhoneticTitle")}</h3>{grade.feedback.map((line, i) => <p key={i}>{line}</p>)}<small>{t("gradePhoneticNote")}</small></div>}
        <div className="dictation-result-actions">
          <StoreButton type="button" variant="secondary" onClick={() => { setDraft(""); setGrade(null); }}>{t("dictationTryAgain")}</StoreButton>
          {index < lesson.segments.length - 1 && <StoreButton type="button" onClick={() => selectSegment(index + 1)}>{t("dictationNextSentence")} →</StoreButton>}
        </div>
        <p className="plus-note dictation-answer-reveal">{t("dictationReveal")}: {segment.transcript}</p>
      </div>}
    </section>
  </div>;
}
