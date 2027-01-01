"use client";
import { useEffect, useRef, useState } from "react";
import { useTranslations } from "next-intl";
import { StoreBadge, StoreButton } from "@/components/ui/primitives";
import { createTranscriptSession, isSpeechCaptureSupported, speechRecognitionCtor, type SpeechRecognitionLike } from "@/lib/shadowing";
import { segmentFeedback } from "@/lib/tutor-api";
import type { TutorSegmentFeedback } from "@/lib/tutor-schemas";
import type { ListeningLesson } from "@/lib/studio-schemas";

export function ShadowingStudio({ lesson }: { lesson: ListeningLesson }) {
  const t = useTranslations();
  const [index, setIndex] = useState(0);
  const [listening, setListening] = useState(false);
  const [heard, setHeard] = useState("");
  const [feedback, setFeedback] = useState<TutorSegmentFeedback | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const sessionRef = useRef<ReturnType<typeof createTranscriptSession> | null>(null);
  const segment = lesson.segments[Math.min(index, lesson.segments.length - 1)];
  const supported = isSpeechCaptureSupported();

  useEffect(() => () => { sessionRef.current?.abort(); recognitionRef.current = null; }, []);

  function startListening() {
    const Ctor = speechRecognitionCtor();
    if (!Ctor || !segment) { setError(t("shadowingUnsupported")); return; }
    setError(""); setFeedback(null); setHeard("");
    let recognition: SpeechRecognitionLike;
    try { recognition = new Ctor(); } catch { setError(t("shadowingUnsupported")); return; }
    const session = createTranscriptSession(recognition);
    recognition.onend = () => { setListening(false); setHeard(session.text); };
    recognition.onerror = (event) => { if (event.error !== "aborted" && event.error !== "no-speech") setError(t("shadowingMicError")); };
    recognitionRef.current = recognition;
    sessionRef.current = session;
    try { session.start(); setListening(true); } catch { setError(t("shadowingMicError")); }
  }

  function stopListening() {
    sessionRef.current?.stop();
    setHeard(sessionRef.current?.text ?? "");
  }

  async function checkTranscript() {
    const transcript = (heard || sessionRef.current?.text || "").trim();
    if (!transcript || !segment) return;
    setBusy(true); setError("");
    const result = await segmentFeedback({ lesson_id: lesson.id, segment_id: segment.id, transcript });
    setBusy(false);
    if (result.state === "ready" && result.data) setFeedback(result.data);
    else setError(result.state === "signed-out" ? t("tutorSignedOut") : t("tutorError"));
  }

  if (!segment) return null;
  return <section className="plus-panel shadowing-capture">
    <div className="plus-panel-head"><div><p className="learn-section-label">02 / {t("shadowingMode")}</p><h2>{t("shadowingCaptureTitle")}</h2></div><StoreBadge tone={supported ? "mint" : "sun"}>{supported ? t("shadowingSupported") : t("shadowingUnsupported")}</StoreBadge></div>
    <div className="shadowing-segment-nav">
      <button type="button" disabled={index <= 0} onClick={() => { setIndex(index - 1); setFeedback(null); setHeard(""); }}>← {t("shadowingPrev")}</button>
      <span>{t("shadowingSegment")} {index + 1} / {lesson.segments.length}</span>
      <button type="button" disabled={index >= lesson.segments.length - 1} onClick={() => { setIndex(index + 1); setFeedback(null); setHeard(""); }}>{t("shadowingNext")} →</button>
    </div>
    <p className="shadowing-reference">{segment.transcript}</p>
    <div className="shadowing-controls">
      <StoreButton disabled={!supported || busy} onClick={() => (listening ? stopListening() : startListening())}>{listening ? t("shadowingStop") : t("shadowingRecord")}</StoreButton>
      <StoreButton variant="secondary" disabled={busy || listening || !(heard.trim())} onClick={() => void checkTranscript()}>{busy ? t("serviceChecking") : t("tutorCheckTranscript")}</StoreButton>
    </div>
    {heard && <p className="plus-note">{t("shadowingHeard")}: {heard}</p>}
    {error && <p className="error" role="alert">{error}</p>}
    {feedback && <div className="tutor-result">
      <div className="tutor-score"><strong>{Math.round(feedback.score)}</strong><span>{t("gradeScore")}</span></div>
      <div className="tutor-diff">{feedback.difference.map((part, i) => <span key={i} className={`diff-${part.kind}`}>{part.value}</span>)}</div>
      {feedback.feedback.length > 0 && <ul className="tutor-coaching">{feedback.feedback.map((line, i) => <li key={i}>{line}</li>)}</ul>}
      {feedback.phonemes.length > 0 && <ul className="tutor-phonemes">{feedback.phonemes.map((item, i) => <li key={i}><strong>{item.word}</strong> {item.message_vi}</li>)}</ul>}
      <p className="plus-note">{t("shadowingTranscriptNote")}</p>
    </div>}
  </section>;
}
