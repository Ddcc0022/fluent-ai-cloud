"use client";
import { Suspense, useState } from "react";
import { useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";
import { Link } from "@/i18n/navigation";
import { EmptyStage, ServiceReadinessPanel, StudioPlusPage } from "@/components/learn/studio-plus-ui";
import { StoreBadge } from "@/components/ui/primitives";
import { ShadowingStudio } from "@/components/learn/shadowing-studio";
import { useListeningLesson } from "@/lib/studio-api";

const reference = "Clear words travel farther when you take a moment to listen.";

export default function ShadowingPage() {
  return <Suspense fallback={<main className="page-shell learn-page"><p className="reading-muted">Loading speaking practice…</p></main>}><ShadowingContent /></Suspense>;
}

function ShadowingContent() {
  const t = useTranslations();
  const selected = useSearchParams().get("lesson");
  const [mode, setMode] = useState<"echo" | "simultaneous">("echo");
  const lessonQuery = useListeningLesson(selected ?? "");
  const lesson = lessonQuery.result.status === "ready" ? lessonQuery.result.data : null;
  return <StudioPlusPage eyebrow={t("shadowingEyebrow")} title={t("shadowingTitle")} accent={t("shadowingTitleAccent")} intro={t("shadowingIntro")} tone="coral" aside={<ServiceReadinessPanel service="speech" />}>
    <section className="plus-panel shadowing-stage"><div className="plus-panel-head"><div><p className="learn-section-label">01 / {t("shadowingMode")}</p><h2>{t("shadowingAudio")}</h2></div><StoreBadge tone={selected ? "mint" : "sun"}>{selected ? t("lessonDetails") : t("serviceUnconfigured")}</StoreBadge></div>
      <div className="shadowing-modes"><button type="button" aria-pressed={mode === "echo"} onClick={() => setMode("echo")}><strong>01</strong>{t("shadowingEcho")}</button><button type="button" aria-pressed={mode === "simultaneous"} onClick={() => setMode("simultaneous")}><strong>02</strong>{t("shadowingSimultaneous")}</button></div>
      <div className="shadowing-sentence"><span>{selected ? `#${selected}` : t("shadowingChoose")}</span><p>{reference}</p></div>
      <div className="shadowing-transport"><button type="button" disabled aria-label={t("shadowingAudio")}>▶</button><div className="shadowing-wave" aria-hidden="true">{[1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20].map((n) => <i key={n} data-tall={n % 4 === 0 || undefined} />)}</div><span className="ui-numeric">0:00</span></div>
      <p className="plus-note">{t("shadowingAudioMissingCopy")}</p><Link href="/learn/listening?skill=listening" className="plus-return">{t("lessonList")} →</Link>
    </section>
    {lesson && <ShadowingStudio lesson={lesson} />}
    <div className="plus-two"><section className="plus-panel"><p className="learn-section-label">02 / {t("shadowingMic")}</p><h2>{t("shadowingMicMissing")}</h2><div className="mic-dot" aria-hidden="true" /><p className="plus-note">{t("shadowingMicCopy")}</p><button type="button" disabled className="plus-disabled-action">{t("shadowingMic")}</button></section>
      <section className="plus-panel"><p className="learn-section-label">03 / {t("shadowingPitch")}</p><h2>{t("shadowingPitchEmpty")}</h2><div className="pitch-placeholder" aria-hidden="true"><i /><i /><i /><i /><i /><i /><i /></div><p className="plus-note">{t("shadowingPitchEmpty")}</p></section></div>
    <EmptyStage label={t("shadowingEvaluate")} title={t("shadowingResultEmpty")} copy={t("shadowingResultEmptyCopy")} />
  </StudioPlusPage>;
}
