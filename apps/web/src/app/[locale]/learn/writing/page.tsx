"use client";
import { useState } from "react";
import { useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import { StoreButton, StoreMeter } from "@/components/ui/primitives";
import { EmptyStage, ServiceReadinessPanel, StudioPlusPage } from "@/components/learn/studio-plus-ui";
import { deepGradeWriting, quickCheckWriting, useServiceReadiness } from "@/lib/studio-plus-api";
import { hasConfiguredApi } from "@/lib/api";
import { checkWritingLocal } from "@/lib/local-rules";
import { writingRequestSchema, type WritingDeepGrade, type WritingQuickCheck } from "@/lib/studio-plus-schemas";

const criterionNames = ["TR", "CC", "LR", "GRA"] as const;

export default function WritingStudio() {
  const t = useTranslations();
  const readiness = useServiceReadiness("writing");
  const [prompt, setPrompt] = useState("");
  const [draft, setDraft] = useState("");
  const [language, setLanguage] = useState<"en-US" | "en-GB">("en-US");
  const [quick, setQuick] = useState<WritingQuickCheck | null>(null);
  const [deep, setDeep] = useState<WritingDeepGrade | null>(null);
  const [error, setError] = useState("");
  const [localEngine, setLocalEngine] = useState(false);
  const [busy, setBusy] = useState<"" | "quick" | "deep">("");
  async function quickCheck() {
    const parsed = writingRequestSchema.safeParse({ prompt: "Writing practice", text: draft, standard: "ielts", rubric: "TR", language });
    if (!parsed.success) { setError(t("writingQuickHint")); return; }
    setError(""); setBusy("quick"); setDeep(null); setLocalEngine(false);
    // Deterministic browser fallback: works even when the gateway reports grammar.available=false
    // (no LanguageTool / no configured API). The result is always labelled `local_rules`.
    const localFallback = (): WritingQuickCheck => {
      const local = checkWritingLocal(parsed.data.text);
      setLocalEngine(true);
      return {
        matches: local.matches.map((match) => ({
          offset: match.offset, length: match.length, message: match.message, rule_id: match.rule_id,
          replacements: match.replacements,
        })),
        stats: { ...local.stats, cefr_distribution: {}, repeated_words: [] },
        grammar: { available: true, code: "local_rules", message: local.message },
      };
    };
    const result = await quickCheckWriting(parsed.data.text, parsed.data.language);
    setBusy("");
    // Quick-check success: use the gateway answer; anything unavailable/unauthenticated
    // falls back to the same deterministic browser rules (always engine=local_rules).
    if (result.state === "ready" && result.data && result.data.grammar.available) {
      setQuick(result.data);
      if (result.data.grammar.code !== "local_rules") setError("");
    } else {
      setQuick(localFallback());
    }
  }
  async function deepGrade() {
    const parsed = writingRequestSchema.safeParse({ prompt, text: draft, standard: "ielts", rubric: "TR", language });
    if (!parsed.success || !readiness.canUse || draft.trim().split(/\s+/).length < 4) { setError(t("writingDeepFirst")); return; }
    setError(""); setBusy("deep");
    const result = await deepGradeWriting({ prompt: parsed.data.prompt, text: parsed.data.text, standard: parsed.data.standard, rubric: parsed.data.rubric });
    setBusy("");
    if (result.state === "ready" && result.data) { setDeep(result.data); if (!result.data.available) setError(t("writingDeepUnavailable")); } else { setDeep(null); setError(result.state === "signed-out" ? t("serviceSignedOut") : t("writingDeepUnavailable")); }
  }
  const quickReady = hasConfiguredApi(); // a configured API owns quick-check; without it the studio stays an honest preview
  const deepReady = readiness.canUse && readiness.result.data?.capabilities.some((item) => item.name === "deep_grade" && item.available);
  return <StudioPlusPage eyebrow={t("writingEyebrow")} title={t("writingTitle")} accent={t("writingTitleAccent")} intro={t("writingIntro")} tone="lilac" aside={<ServiceReadinessPanel service="writing" />}>
    <section className="plus-panel writing-editor">
      <div className="plus-panel-head"><div><p className="learn-section-label">01 / {t("writingDraft")}</p><h2>{t("writingDraft")}</h2></div><label className="plus-inline-field">{t("writingLanguage")}<select value={language} onChange={(event) => setLanguage(event.target.value as "en-US" | "en-GB")}><option value="en-US">English (US)</option><option value="en-GB">English (UK)</option></select></label></div>
      <label htmlFor="writing-prompt">{t("writingPrompt")}</label><input id="writing-prompt" value={prompt} maxLength={8000} onChange={(event) => setPrompt(event.target.value)} placeholder={t("writingPromptPlaceholder")} />
      <label htmlFor="writing-text">{t("writingDraft")}</label><textarea id="writing-text" value={draft} maxLength={20000} onChange={(event) => { setDraft(event.target.value); setQuick(null); setDeep(null); setError(""); setLocalEngine(false); }} placeholder={t("writingPlaceholder")} rows={10} />
      <div className="plus-form-meta"><span>{draft.trim() ? draft.trim().split(/\s+/).length : 0} {t("writingWords").toLowerCase()}</span><span>{draft.length} / 20,000</span></div>
      <div className="actions"><StoreButton disabled={busy !== "" || !quickReady || !draft.trim()} onClick={() => void quickCheck()}>{busy === "quick" ? t("serviceChecking") : t("writingQuick")}</StoreButton><StoreButton variant="secondary" disabled={busy !== "" || !deepReady || !draft.trim() || !prompt.trim()} onClick={() => void deepGrade()}>{busy === "deep" ? t("serviceChecking") : t("writingDeep")}</StoreButton></div>
      <p className="plus-note">{deepReady ? t("writingDeepHint") : t("writingDeepFirst")}</p>{error && <p className="error" role="alert">{error}</p>}
    </section>
    {quick && <section className="plus-panel plus-result"><p className="learn-section-label">02 / {t("writingStats")}</p><h2>{t("writingStats")}</h2>
      <div className="plus-metrics"><div><span>{t("writingWords")}</span><strong>{quick.stats.word_count}</strong></div><div><span>{t("writingSentences")}</span><strong>{quick.stats.sentence_count}</strong></div><div><span>{t("writingDiversity")}</span><strong>{Math.round(quick.stats.type_token_ratio * 100)}%</strong></div><div><span>{t("writingAverage")}</span><strong>{quick.stats.average_sentence_length.toFixed(1)}</strong></div></div>
      <StoreMeter value={quick.stats.type_token_ratio * 100} label={t("writingDiversity")} tone="lilac" />
      <h3>{t("writingGrammar")}</h3>{localEngine && <p className="plus-note">{t("writingLocalEngine")}</p>}{quick.matches.length === 0 ? <p className="plus-note">{t("writingNoProblems")}</p> : <ul className="writing-issues">{quick.matches.map((match, index) => {
        const current = draft.slice(match.offset, match.offset + match.length);
        const valid = match.offset + match.length <= draft.length && current.length === match.length;
        const replacement = match.replacements[0];
        return <li key={`${match.rule_id}-${index}`}><strong>{match.message}</strong><code>{valid ? current : match.offset}</code>{replacement && <span>{t("writingSuggestion")}: {replacement}</span>}<button type="button" disabled={!valid || !replacement} onClick={() => replacement && setDraft(draft.slice(0, match.offset) + replacement + draft.slice(match.offset + match.length))}>{valid && replacement ? t("next") : t("serviceBlocked")}</button></li>;
      })}</ul>}
    </section>}
    {deep?.available && deep.grade ? <section className="plus-panel plus-result"><p className="learn-section-label">03 / {t("writingCriteria")}</p><h2>{t("writingCriteria")}</h2><div className="writing-scores">{criterionNames.map((name) => <div key={name}><strong>{name}</strong><span>{deep.grade?.scores[name].band ?? deep.grade?.scores[name].level}</span><p>{deep.grade?.scores[name].explanation_vi}</p></div>)}</div>{deep.grade.sentence_revisions.length > 0 && <div className="writing-revisions"><h3>{t("writingSuggestion")}</h3>{deep.grade.sentence_revisions.map((revision, index) => <article key={index}><p>{revision.original}</p><p>{revision.upgraded}</p><small>{revision.explanation_vi}</small></article>)}</div>}</section> :
      <EmptyStage label={t("writingCriteria")} title={t("writingDeepUnavailable")} copy={t("writingNoGrade")} />}
    <Link href="/workspace" className="plus-return">{t("workspaceRag")} →</Link>
  </StudioPlusPage>;
}
