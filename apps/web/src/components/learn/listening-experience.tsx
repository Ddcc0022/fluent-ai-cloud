"use client";
import { useEffect, useRef, useState } from "react";
import dynamic from "next/dynamic";
import { useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import { ServiceNotice, StoreButton } from "@/components/ui/primitives";
import { useListeningLesson } from "@/lib/studio-api";
import type { ListeningLesson } from "@/lib/studio-schemas";

// Official WaveSurfer v8 and its plugin chunks are requested only for validated audio.
const LessonPlayer = dynamic(() => import("./lesson-player").then(({ LessonPlayer: Player }) => Player), {
  ssr: false, loading: () => <div className="player-fallback" role="status"><strong>Loading the listening engine…</strong></div>,
});
export type PlayerStatus = "loading" | "ready" | "unavailable";

export function LectureWorkspace({ id }: { id: string }) {
  const t = useTranslations();
  const { result, reload } = useListeningLesson(id);
  return <main className="page-shell learn-page">
    <div className="learn-breadcrumb"><Link href="/learn/listening">← {t("listeningTitle")}</Link><span>/</span><span>{t("dictationTitlePage")}</span></div>
    {result.status === "ready" ? <ListeningExperience lesson={result.data} /> :
      <section className="learn-studio-empty"><p className="learn-section-label">01 / {t("studioNav")}</p><h1>{t("lessonsUnavailable")}</h1><ServiceNotice eyebrow={t("preview")} title={result.status === "missing" ? t("lessonsUnavailable") : t("requestFailed")}>{t("lessonsUnavailableCopy")}</ServiceNotice>
        <div className="actions"><StoreButton onClick={reload} variant="secondary">{t("placement")}</StoreButton><Link className="primary" href="/learn/listening">{t("back")}<span aria-hidden="true">→</span></Link></div></section>}
  </main>;
}

export function ListeningExperience({ lesson }: { lesson: ListeningLesson }) {
  const t = useTranslations();
  const panelRef = useRef<HTMLElement>(null);
  const [selectedId, setSelectedId] = useState(lesson.segments[0]!.id);
  const [speed, setSpeed] = useState(1);
  const [loop, setLoop] = useState(false);
  const [status, setStatus] = useState<PlayerStatus>("loading");
  const [draft, setDraft] = useState("");
  const [grading, setGrading] = useState(false);
  const [grade, setGrade] = useState<import("@/lib/studio-schemas").DictationGrade | null>(null);
  const [gradeMessage, setGradeMessage] = useState("");
  const segment = lesson.segments.find((item) => item.id === selectedId) ?? lesson.segments[0]!;

  useEffect(() => { setSelectedId(lesson.segments[0]!.id); setDraft(""); setGrade(null); }, [lesson.id, lesson.segments]);
  async function gradeDraft() {
    if (!draft.trim()) return;
    setGrading(true); setGradeMessage("");
    const { gradeDictation } = await import("@/lib/studio-api");
    const result = await gradeDictation({ text: draft, lesson_id: lesson.id, segment_id: segment.id });
    setGrading(false);
    if (result.status === "ready") { setGrade(result.data); return; }
    setGrade(null); setGradeMessage(t("gradeUnavailableCopy"));
  }
  return <div className="learn-grid">
    <section className="learn-surface learn-player-surface" aria-label={t("lessonPlayback")}>
      <p className="learn-section-label">01 / {t("lessonPlayback")}</p>
      <h2 className="learn-panel-title">{lesson.title}</h2>
      <div className="learn-meta"><span>{lesson.level}</span><span>{t("lessonSource")}: {lesson.source_name}</span></div>
      {status === "unavailable" ? <div className="player-fallback" role="status"><strong>{t("audioUnavailable")}</strong><span>{t("audioMissingCopy")}</span></div> :
        <LessonPlayer lesson={lesson} selectedId={selectedId} onSelect={setSelectedId} onStatus={setStatus} speed={speed} onSpeed={setSpeed} loop={loop} onLoop={setLoop} onGraded={(result) => { setGrade(result); setGradeMessage(""); }} />}
      <div className="learn-player-help"><p>{t("lessonPlaybackNote")}</p><span className="shortcut-inline"><kbd>{t("shortcutSpace")}</kbd>{t("shortcutSpaceLabel")} <kbd>{t("shortcutTab")}</kbd>{t("shortcutTabLabel")} <kbd>{t("shortcutSeek")}</kbd>{t("shortcutSeekLabel")}</span></div>
      <div className="learn-transcript">
        <div className="learn-panel-label"><h3>{t("transcript")}</h3><p>{t("transcriptNote")}</p></div>
        <div className="segment-list">
          {lesson.segments.map((item, index) => <button key={item.id} className="segment-row" type="button" aria-pressed={selectedId === item.id} onClick={() => { setSelectedId(item.id); setDraft(""); setGrade(null); setGradeMessage(""); }}><span>{String(index + 1).padStart(2, "0")}</span><strong>{item.transcript}</strong></button>)}
        </div>
      </div>
    </section>
    <section className="learn-surface learn-dictation" ref={panelRef} aria-labelledby="dictation-heading">
      <p className="learn-section-label">02 / {t("dictationTitlePage")}</p>
      <h2 id="dictation-heading" className="learn-panel-title">{t("dictationTitle")}</h2>
      <form className="dictation-form" onSubmit={(event) => { event.preventDefault(); void gradeDraft(); }}>
        <label htmlFor="dictation-answer">{t("dictationLabel")}</label>
        <textarea id="dictation-answer" required value={draft} onChange={(event) => setDraft(event.target.value)} placeholder={t("dictationPlaceholder")} rows={5} />
        <div className="dictation-submit"><span>{draft.trim().split(/\s+/).filter(Boolean).length} words</span><button className="primary" type="submit" disabled={!draft.trim() || grading}>{grading ? t("grading") : t("gradeAction")}<span aria-hidden="true">→</span></button></div>
      </form>
      {gradeMessage && <div className="learn-result" role="alert"><strong>{t("gradeUnavailable")}</strong><p>{gradeMessage}</p></div>}
      {grade && <div className="learn-result" aria-live="polite">
        <div className="grade-score"><div><span>{t("gradeScore")}</span><strong>{Math.round(grade.score)}%</strong></div><div className="grade-track"><span style={{ width: `${grade.score}%` }} /></div></div>
        <div className="diff-heading"><h3>{t("diffTitle")}</h3><p>{t("diffNote")}</p></div>
        <div className="diff-words">{grade.difference.map((part, index) => <span key={index} data-kind={part.kind}>{part.value} <small>{t(`diff${part.kind === "correct" ? "Correct" : part.kind === "missing" ? "Missing" : part.kind === "extra" ? "Extra" : "Mismatch"}`)}</small></span>)}</div>
        {grade.feedback.length > 0 && <div className="grade-notes"><h3>{t("gradePhoneticTitle")}</h3>{grade.feedback.map((item, index) => <p key={index}>{item}</p>)}<small>{t("gradePhoneticNote")}</small></div>}
      </div>}
    </section>
  </div>;
}
