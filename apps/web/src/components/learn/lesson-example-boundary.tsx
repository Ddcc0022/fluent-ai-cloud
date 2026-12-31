"use client";
import { use } from "react";
import { useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";

/** Bilingual example boundary for exported dynamic paths; live lessons use the query route. */
export default function LessonExampleBoundary({ params }: { params: Promise<{ lessonId: string }> }) {
  const { lessonId } = use(params);
  const t = useTranslations();
  return <main className="page-shell learn-page"><div className="learn-breadcrumb"><Link href="/learn/listening">← {t("listeningTitle")}</Link><span>/</span><span>{t("listeningTitle")}</span></div><section className="learn-surface example-boundary"><p className="learn-section-label">{t("preview")} · {lessonId}</p><h1>{t("lessonsUnavailable")}</h1><div role="status" className="learner-note"><strong>{t("lessonPlaybackNote")}</strong><p>{t("lessonsUnavailableCopy")}</p></div><div className="actions"><Link className="primary" href={`/learn/listening?lesson=${encodeURIComponent(lessonId)}`}>{t("openLesson")} <span aria-hidden="true">→</span></Link><Link className="secondary" href="/learn/listening">{t("listeningTitle")}</Link></div></section></main>;
}
