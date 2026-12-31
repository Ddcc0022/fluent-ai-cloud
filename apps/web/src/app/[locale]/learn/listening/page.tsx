"use client";
import { useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import { ServiceNotice, StoreBadge } from "@/components/ui/primitives";
import { useLessonList } from "@/lib/studio-api";

export default function ListeningLibrary() {
  const t = useTranslations();
  const { result } = useLessonList();
  const items = result.status === "ready" ? result.data.items : [];
  return <main className="page-shell learn-page">
    <header className="learn-hero"><div><p className="eyebrow"><span className="eyebrow-dot" aria-hidden="true" />{t("studioEyebrow")}</p><h1>{t("studioTitle")}<br /><em>{t("studioTitleAccent")}</em></h1><p>{t("studioLead")}</p></div><div className="learn-hero-art" aria-hidden="true"><span>Listen</span><i /><i /><i /><i /><i /></div></header>
    <section className="learn-library" aria-labelledby="library-title"><div className="learn-library-head"><div><p className="learn-section-label">01 / {t("lessonList")}</p><h2 id="library-title">{t("listen")}</h2></div><div className="learn-quicklinks"><Link href="/vocab">{t("openDeck")} ↗</Link><Link href="/learn/video-embed">{t("openVideo")} ↗</Link></div></div>
      {result.status === "ready" && items.length > 0 ? <div className="lesson-cards">{items.map((item, index) => <article key={item.id} className="lesson-card"><div className="lesson-card-top"><StoreBadge tone={["mint", "coral", "sun", "lilac"][index % 4] as "mint" | "coral" | "sun" | "lilac"}>{item.level}</StoreBadge><span className="lesson-index">0{index + 1}</span></div><h3>{item.title}</h3><p>{item.audio_url.replace(/^https?:\/\//, "").split("/")[0]}</p><Link href={`/learn/listening/${encodeURIComponent(item.id)}`}>{t("openLesson")} <span aria-hidden="true">→</span></Link></article>)}</div> :
        <div className="learn-empty"><div className="learn-empty-dot" aria-hidden="true">♪</div><ServiceNotice eyebrow={t("preview")} title={t("lessonsUnavailable")}>{t("lessonsUnavailableCopy")}</ServiceNotice></div>}
    </section>
  </main>;
}
