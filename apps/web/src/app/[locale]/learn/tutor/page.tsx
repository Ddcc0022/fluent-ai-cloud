"use client";
import { useState } from "react";
import { useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import { StoreBadge, StoreButton, StoreMeter } from "@/components/ui/primitives";
import { analyzeText, dialogueTurn, searchCatalog, segmentFeedback } from "@/lib/tutor-api";
import type { TutorDialogue, TutorGrammarMatch, TutorHit, TutorSegmentFeedback, TutorText } from "@/lib/tutor-schemas";

type Mode = "analyze" | "feedback" | "search" | "dialogue";
const LEVELS = ["A1", "A2", "B1", "B2", "C1", "C2"] as const;

export default function TutorPage() {
  const t = useTranslations();
  const [mode, setMode] = useState<Mode>("analyze");
  const [text, setText] = useState("");
  const [level, setLevel] = useState<(typeof LEVELS)[number]>("B1");
  const [lessonId, setLessonId] = useState("");
  const [segmentId, setSegmentId] = useState("");
  const [transcript, setTranscript] = useState("");
  const [query, setQuery] = useState("");
  const [topic, setTopic] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [analysis, setAnalysis] = useState<TutorText | null>(null);
  const [feedback, setFeedback] = useState<TutorSegmentFeedback | null>(null);
  const [hits, setHits] = useState<TutorHit[] | null>(null);
  const [turns, setTurns] = useState<TutorDialogue[]>([]);

  async function run(action: () => Promise<void>) {
    if (busy) return;
    setBusy(true); setError("");
    try { await action(); } finally { setBusy(false); }
  }

  const analyze = () => run(async () => {
    const result = await analyzeText(text, level);
    if (result.state === "ready" && result.data) setAnalysis(result.data);
    else { setAnalysis(null); setError(result.state === "signed-out" ? t("tutorSignedOut") : result.state === "missing" ? t("tutorMissingCopy") : t("tutorError")); }
  });
  const checkSegment = () => run(async () => {
    const result = await segmentFeedback({ lesson_id: lessonId, segment_id: segmentId, transcript });
    if (result.state === "ready" && result.data) setFeedback(result.data);
    else { setFeedback(null); setError(result.state === "signed-out" ? t("tutorSignedOut") : t("tutorError")); }
  });
  const search = () => run(async () => {
    const result = await searchCatalog(query, 5);
    if (result.state === "ready" && result.data) setHits(result.data.hits);
    else { setHits([]); setError(result.state === "signed-out" ? t("tutorSignedOut") : t("tutorError")); }
  });
  const nextTurn = () => run(async () => {
    const result = await dialogueTurn({ turn: turns.length, cefr: level, topic, goal: "" });
    if (result.state === "ready" && result.data) setTurns((prev) => [...prev, result.data as TutorDialogue]);
    else setError(result.state === "signed-out" ? t("tutorSignedOut") : t("tutorError"));
  });

  const applyFix = (match: TutorGrammarMatch) => {
    const replacement = match.replacements[0];
    if (!replacement || match.end > text.length) return;
    setText(text.slice(0, match.start) + replacement + text.slice(match.end));
    setAnalysis(null);
  };

  const modes: { id: Mode; label: string }[] = [
    { id: "analyze", label: t("tutorTabAnalyze") },
    { id: "feedback", label: t("tutorTabFeedback") },
    { id: "search", label: t("tutorTabSearch") },
    { id: "dialogue", label: t("tutorTabDialogue") },
  ];

  return <main className="page-shell learn-page tutor-page">
    <div className="learn-breadcrumb"><Link href="/learn/listening">← {t("studioNav")}</Link><span>/</span><span>{t("tutorTitle")}</span></div>
    <header className="learn-hero tutor-hero"><div><p className="eyebrow"><span className="eyebrow-dot" aria-hidden="true" />{t("tutorEyebrow")}</p><h1>{t("tutorTitle")}<br /><em>{t("tutorAccent")}</em></h1><p>{t("tutorLead")}</p></div><div className="learn-hero-art" aria-hidden="true"><span>AI</span><i /><i /><i /><i /></div></header>

    <nav className="tutor-tabs" aria-label={t("tutorTitle")}>{modes.map((item) => <button key={item.id} type="button" className={`tutor-tab ${mode === item.id ? "is-active" : ""}`} aria-pressed={mode === item.id} onClick={() => { setMode(item.id); setError(""); }}>{item.label}</button>)}</nav>

    {error && <p className="error" role="alert">{error}</p>}

    {mode === "analyze" && <section className="plus-panel tutor-panel">
      <div className="plus-panel-head"><div><p className="learn-section-label">01 / {t("tutorTabAnalyze")}</p><h2>{t("tutorAnalyzeTitle")}</h2></div><label className="plus-inline-field">{t("tutorLevel")}<select value={level} onChange={(event) => setLevel(event.target.value as (typeof LEVELS)[number])}>{LEVELS.map((item) => <option key={item} value={item}>{item}</option>)}</select></label></div>
      <label htmlFor="tutor-text">{t("tutorText")}</label>
      <textarea id="tutor-text" rows={8} maxLength={8000} value={text} onChange={(event) => { setText(event.target.value); setAnalysis(null); setError(""); }} placeholder={t("tutorTextPlaceholder")} />
      <div className="actions"><StoreButton disabled={busy || !text.trim()} onClick={() => void analyze()}>{busy ? t("serviceChecking") : t("tutorAnalyze")}</StoreButton></div>
      <p className="plus-note">{t("tutorDeterministicNote")}</p>
      {analysis && <div className="tutor-result">
        <div className="plus-metrics"><div><span>{t("writingWords")}</span><strong>{analysis.stats.word_count}</strong></div><div><span>{t("writingSentences")}</span><strong>{analysis.stats.sentence_count}</strong></div><div><span>{t("writingDiversity")}</span><strong>{Math.round(analysis.stats.type_token_ratio * 100)}%</strong></div><div><span>{t("writingAverage")}</span><strong>{analysis.stats.average_sentence_length.toFixed(1)}</strong></div></div>
        <StoreMeter value={analysis.stats.type_token_ratio * 100} label={t("writingDiversity")} tone="lilac" />
        <h3>{t("tutorGrammarTitle")}</h3>
        {analysis.grammar.length === 0 ? <p className="plus-note">{t("tutorGrammarClean")}</p> : <ul className="tutor-issues">{analysis.grammar.map((match, index) => <li key={`${match.rule}-${match.start}-${index}`}><div><StoreBadge tone="coral">{match.rule.replaceAll("_", " ")}</StoreBadge><strong>{match.message_vi}</strong></div><code>{match.evidence}</code>{match.replacements[0] && <button type="button" className="plus-text-button" onClick={() => applyFix(match)}>{t("tutorApplyFix")}: {match.replacements[0]}</button>}</li>)}</ul>}
        <h3>{t("tutorReadabilityTitle")}</h3>
        {analysis.spans.length === 0 ? <p className="plus-note">{t("tutorReadabilityClean")}</p> : <ul className="tutor-spans">{analysis.spans.map((span, index) => <li key={`${span.kind}-${span.start}-${index}`}><StoreBadge tone={span.kind === "sentence" ? "sun" : "sky"}>{span.kind === "sentence" ? t("tutorLongSentence") : t("tutorRareWord")}</StoreBadge><span>{span.text}</span></li>)}</ul>}
        <p className="plus-note">{t("tutorEngine")}: {analysis.engine}</p>
      </div>}
    </section>}

    {mode === "feedback" && <section className="plus-panel tutor-panel">
      <div className="plus-panel-head"><div><p className="learn-section-label">02 / {t("tutorTabFeedback")}</p><h2>{t("tutorFeedbackTitle")}</h2></div></div>
      <div className="tutor-grid-2">
        <div><label htmlFor="tutor-lesson">{t("tutorLessonId")}</label><input id="tutor-lesson" value={lessonId} maxLength={120} onChange={(event) => setLessonId(event.target.value)} placeholder="lesson-uuid" /></div>
        <div><label htmlFor="tutor-segment">{t("tutorSegmentId")}</label><input id="tutor-segment" value={segmentId} maxLength={120} onChange={(event) => setSegmentId(event.target.value)} placeholder="segment-uuid" /></div>
      </div>
      <label htmlFor="tutor-transcript">{t("tutorTranscript")}</label>
      <textarea id="tutor-transcript" rows={5} maxLength={4000} value={transcript} onChange={(event) => { setTranscript(event.target.value); setFeedback(null); setError(""); }} placeholder={t("tutorTranscriptPlaceholder")} />
      <div className="actions"><StoreButton disabled={busy || !lessonId.trim() || !segmentId.trim() || !transcript.trim()} onClick={() => void checkSegment()}>{busy ? t("serviceChecking") : t("tutorCheckTranscript")}</StoreButton></div>
      {feedback && <div className="tutor-result">
        <div className="tutor-score"><strong>{Math.round(feedback.score)}</strong><span>{t("gradeScore")}</span></div>
        <p className="plus-note">{t("tutorReference")}: {feedback.reference}</p>
        <div className="tutor-diff">{feedback.difference.map((part, index) => <span key={index} className={`diff-${part.kind}`}>{part.value}</span>)}</div>
        {feedback.feedback.length > 0 && <ul className="tutor-coaching">{feedback.feedback.map((line, index) => <li key={index}>{line}</li>)}</ul>}
        {feedback.phonemes.length > 0 && <ul className="tutor-phonemes">{feedback.phonemes.map((item, index) => <li key={index}><strong>{item.word}</strong> {item.message_vi}</li>)}</ul>}
        <p className="plus-note">{t("tutorEngine")}: {feedback.engine} · {feedback.source_name}</p>
      </div>}
    </section>}

    {mode === "search" && <section className="plus-panel tutor-panel">
      <div className="plus-panel-head"><div><p className="learn-section-label">03 / {t("tutorTabSearch")}</p><h2>{t("tutorSearchTitle")}</h2></div></div>
      <label htmlFor="tutor-query">{t("tutorQuery")}</label>
      <input id="tutor-query" value={query} maxLength={300} onChange={(event) => setQuery(event.target.value)} placeholder={t("tutorQueryPlaceholder")} />
      <div className="actions"><StoreButton disabled={busy || query.trim().length < 2} onClick={() => void search()}>{busy ? t("serviceChecking") : t("tutorSearch")}</StoreButton></div>
      {hits !== null && <div className="tutor-result">{hits.length === 0 ? <p className="plus-note">{t("tutorNoHits")}</p> : <ul className="tutor-hits">{hits.map((hit) => <li key={`${hit.kind}-${hit.id}`}><StoreBadge tone={hit.kind === "vocabulary" ? "sky" : "mint"}>{hit.kind}</StoreBadge><div><strong>{hit.title}</strong>{hit.level && <span> · {hit.level}</span>}<p>{hit.snippet}</p><small>{hit.source_name}</small></div></li>)}</ul>}</div>}
    </section>}

    {mode === "dialogue" && <section className="plus-panel tutor-panel">
      <div className="plus-panel-head"><div><p className="learn-section-label">04 / {t("tutorTabDialogue")}</p><h2>{t("tutorDialogueTitle")}</h2></div><label className="plus-inline-field">{t("tutorLevel")}<select value={level} onChange={(event) => setLevel(event.target.value as (typeof LEVELS)[number])}>{LEVELS.map((item) => <option key={item} value={item}>{item}</option>)}</select></label></div>
      <label htmlFor="tutor-topic">{t("tutorTopic")}</label>
      <input id="tutor-topic" value={topic} maxLength={120} onChange={(event) => setTopic(event.target.value)} placeholder={t("tutorTopicPlaceholder")} />
      <div className="actions"><StoreButton disabled={busy} onClick={() => void nextTurn()}>{busy ? t("serviceChecking") : t("tutorNextTurn")}</StoreButton></div>
      {turns.length > 0 && <ol className="tutor-turns">{turns.map((turn, index) => <li key={index}><StoreBadge tone={index % 2 ? "lilac" : "mint"}>{t("tutorTurn")} {index + 1}</StoreBadge><p>{turn.reply}</p><small>{turn.engine}</small></li>)}</ol>}
      <p className="plus-note">{t("tutorDialogueNote")}</p>
    </section>}
  </main>;
}
