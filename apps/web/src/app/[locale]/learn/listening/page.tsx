"use client";
import { Suspense } from "react";
import { useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";
import { Link } from "@/i18n/navigation";
import { ServiceNotice, StoreBadge } from "@/components/ui/primitives";
import { ListeningExperience } from "@/components/learn/listening-experience";
import { useLessonList, useListeningLesson } from "@/lib/studio-api";

const isLessonId = (value: string) => /^[A-Za-z0-9_-]{1,120}$/.test(value);

export default function ListeningLibrary() {
  return <Suspense fallback={<main className="page-shell learn-page"><p className="reading-muted">Loading the lesson library…</p></main>}><ListeningLibraryContent /></Suspense>;
}

function ListeningLibraryContent() {
  const t = useTranslations();
  const rawSelected = useSearchParams().get("lesson");
  const selected = rawSelected && isLessonId(rawSelected) ? rawSelected : null;
  const { result } = useLessonList();
  const selectedLesson = useListeningLesson(selected ?? "");
  const items = result.status === "ready" ? result.data.items : [];
  if (selected) return <main className="page-shell learn-page"><div className="learn-breadcrumb"><Link href="/learn/listening">← {t("listeningTitle")}</Link><span>/</span></div>
    {selectedLesson.result.status === "ready" ? <ListeningExperience lesson={selectedLesson.result.data} /> :
      <section className="learn-surface example-boundary"><p className="learn-section-label">{t("preview")}</p><h1>{t("lessonsUnavailable")}</h1><ServiceNotice eyebrow={t("preview")} title={t("lessonsUnavailable")}>{t("lessonsUnavailableCopy")}</ServiceNotice><Link href="/learn/listening">{t("back")} →</Link></section>}</main>;
  return <main className="page-shell learn-page">
    <header className="learn-hero"><div><p className="eyebrow"><span className="eyebrow-dot" aria-hidden="true" />{t("studioEyebrow")}</p><h1>{t("studioTitle")}<br /><em>{t("studioTitleAccent")}</em></h1><p>{t("studioLead")}</p></div><div className="learn-hero-art" aria-hidden="true"><span>Listen</span><i /><i /><i /><i /><i /></div></header>
    <section className="learn-library" aria-labelledby="library-title"><div className="learn-library-head"><div><p className="learn-section-label">01 / {t("lessonList")}</p><h2 id="library-title">{t("listen")}</h2></div><div className="learn-quicklinks"><Link href="/learn/chat">{t("chatTitle")} ↗</Link><Link href="/learn/dictation">{t("dictationTitlePage")} ↗</Link><Link href="/learn/shadowing">{t("speak")} ↗</Link><Link href="/vocab">{t("openDeck")} ↗</Link><Link href="/learn/video-embed">{t("openVideo")} ↗</Link></div></div>
      {result.status === "ready" && items.length > 0 ? <div className="lesson-cards">{items.map((item, index) => <article key={item.id} className="lesson-card"><div className="lesson-card-top"><StoreBadge tone={["mint", "coral", "sun", "lilac"][index % 4] as "mint" | "coral" | "sun" | "lilac"}>{item.level}</StoreBadge><span className="lesson-index">0{index + 1}</span></div><h3>{item.title}</h3><p>{item.audio_url.replace(/^https?:\/\//, "").split("/")[0]}</p><Link href={`/learn/listening?lesson=${encodeURIComponent(item.id)}`}>{t("openLesson")} <span aria-hidden="true">→</span></Link><Link href={`/learn/dictation?lesson=${encodeURIComponent(item.id)}`}>{t("openDictation")} <span aria-hidden="true">→</span></Link></article>)}</div> :
        <div className="learn-empty"><div className="learn-empty-dot" aria-hidden="true">♪</div><ServiceNotice eyebrow={t("preview")} title={t("lessonsUnavailable")}>{t("lessonsUnavailableCopy")}</ServiceNotice></div>}
    </section>
  </main>;
}
