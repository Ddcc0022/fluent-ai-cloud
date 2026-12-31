"use client";
import { use } from "react";
import { useTranslations } from "next-intl";
import { Link, usePathname, useRouter } from "@/i18n/navigation";

/** Bilingual example boundary for exported dynamic paths; live lessons use host fallback. */
export default function LessonExampleBoundary({ params }: { params: Promise<{ lessonId: string }> }) {
  const { lessonId } = use(params);
  const t = useTranslations();
  const path = usePathname();
  const router = useRouter();
  const other = path.startsWith("/en/") ? "vi" : "en";
  return <main className="page-shell learn-page"><div className="learn-breadcrumb"><Link href="/learn/listening">← {t("listeningTitle")}</Link><span>/</span><span>{t("listeningTitle")}</span></div><section className="learn-surface example-boundary"><p className="learn-section-label">{t("preview")} · {lessonId}</p><h1>{t("lessonsUnavailable")}</h1><div role="status" className="learner-note"><strong>{t("lessonPlaybackNote")}</strong><p>{t("lessonsUnavailableCopy")}</p></div><div className="actions"><Link className="primary" href="/learn/listening">{t("listeningTitle")} <span aria-hidden="true">→</span></Link><Link className="secondary" href="/learn/reading">{t("readingTitlePage")}</Link><button type="button" className="learn-language" onClick={() => router.push(path, { locale: other })}>{t("languageSwitch")}</button></div></section></main>;
}
