"use client";
import { Suspense, useEffect, useState } from "react";
import { useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";
import { Link, useRouter } from "@/i18n/navigation";
import { ServiceNotice, StoreBadge, StoreButton } from "@/components/ui/primitives";
import { ReadingStudio } from "@/components/learn/reading-studio";
import { readingListPagePath, useReadingList, useStudioResourceWhen } from "@/lib/studio-api";
import { readingListSchema } from "@/lib/studio-schemas";

const readingFilterTarget = (topic: string, level: string) => { const query = new URLSearchParams(); if (topic !== "any") query.set("topic", topic); if (level !== "current") query.set("cefr", level); return `/learn/reading${query.size ? `?${query.toString()}` : ""}`; };

export default function ReadingLibrary() {
  return <Suspense fallback={<main className="page-shell learn-page"><p className="reading-muted">Loading reading options…</p></main>}><ReadingLibraryContent /></Suspense>;
}

function ReadingLibraryContent() {
  const t = useTranslations();
  const router = useRouter();
  const params = useSearchParams();
  const selected = params.get("lesson");
  const topicParam = params.get("topic");
  const topic = topicParam && ["science", "travel", "culture"].includes(topicParam) ? topicParam : "any";
  const requestedLevel = params.get("cefr");
  const level = requestedLevel && ["A1", "A2", "B1", "B2", "C1", "C2"].includes(requestedLevel) ? requestedLevel : "current";
  const canonicalSelected = selected && /^[A-Za-z0-9_-]{1,120}$/.test(selected) ? selected : null;
  const { result } = useReadingList(topic, level);
  const firstItems = result.status === "ready" ? result.data.items : [];
  const total = result.status === "ready" ? result.data.total : undefined;
  const [extraItems, setExtraItems] = useState<typeof firstItems>([]);
  const [nextOffset, setNextOffset] = useState(50);
  const [wantMore, setWantMore] = useState(false);
  const pagePath = readingListPagePath(topic, level, nextOffset, 50);
  const nextPage = useStudioResourceWhen(wantMore, pagePath, readingListSchema, [topic, level, nextOffset]);
  useEffect(() => {
    const page = nextPage.result;
    if (!wantMore || page.status !== "ready") return;
    setExtraItems((prev) => [...prev, ...page.data.items]);
    setNextOffset((value) => value + 50);
    setWantMore(false);
  }, [wantMore, nextPage.result]);
  const items = [...firstItems, ...extraItems];
  const loadingMore = wantMore;
  function loadMore() { if (!wantMore) setWantMore(true); }
  if (canonicalSelected) return <main className="page-shell learn-page"><div className="learn-breadcrumb"><Link href="/learn/reading">← {t("readingTitlePage")}</Link><span>/</span><span>{t("readingTitle")}</span></div><ReadingStudio lessonId={canonicalSelected} level={level} topic={topic === "any" ? "Reading" : topic} /></main>;
  return <main className="page-shell learn-page">
    <header className="learn-hero"><div><p className="eyebrow"><span className="eyebrow-dot" aria-hidden="true" />{t("readingEyebrow")}</p><h1>{t("readingTitle")}<br /><em>{t("readingTitleAccent")}</em></h1><p>{t("readingLead")}</p></div><div className="learn-hero-art reading-art" aria-hidden="true"><span>Read</span><i /><i /><i /><i /></div></header>
    <section className="learn-surface reading-search"><p className="learn-section-label">01 / {t("readingTitlePage")}</p><h2>{t("readingSelect")}</h2>
      <ReadingFilters topic={topic} level={level} onSubmit={(values) => router.push(readingFilterTarget(values.topic, values.level))} />
      {result.status === "ready" && items.length > 0 ? <div className="lesson-cards">{items.map((item, index) => <article key={item.id} className="lesson-card"><div className="lesson-card-top"><StoreBadge tone={["mint", "coral", "sun", "lilac"][index % 4] as "mint" | "coral" | "sun" | "lilac"}>{item.level}</StoreBadge><span className="lesson-index">0{index + 1}</span></div><h3>{item.title}</h3><p>{item.topic}</p><Link href={`/learn/reading?lesson=${encodeURIComponent(item.id)}`}>{t("openReading")} <span aria-hidden="true">→</span></Link></article>)}</div> :
        <ServiceNotice eyebrow={t("preview")} title={t("readingMissing")}>{t("readingMissingCopy")}</ServiceNotice>}
      {result.status === "ready" && items.length > 0 && (total === undefined || items.length < total) && <div className="reading-more"><StoreButton variant="secondary" disabled={loadingMore} onClick={loadMore}>{loadingMore ? t("serviceChecking") : t("readingLoadMore")}</StoreButton>{total !== undefined && <span>{t("readingShown")}: {items.length} / {total}</span>}</div>}
    </section>
  </main>;
}

function ReadingFilters({ topic, level, onSubmit }: { topic: string; level: string; onSubmit: (values: { topic: string; level: string }) => void }) {
  const t = useTranslations();
  const [nextTopic, setNextTopic] = useState(topic);
  const [nextLevel, setNextLevel] = useState(level);
  return <form className="reading-filters" aria-label={t("readingFilters")} onSubmit={(event) => { event.preventDefault(); onSubmit({ topic: nextTopic, level: nextLevel }); }}>
    <label>{t("readingTopic")}<select value={nextTopic} onChange={(event) => setNextTopic(event.target.value)}><option value="any">Any</option><option value="science">Science</option><option value="travel">Travel</option><option value="culture">Culture</option></select></label>
    <label>{t("level")}<select value={nextLevel} onChange={(event) => setNextLevel(event.target.value)}><option value="current">Current</option>{["A1", "A2", "B1", "B2", "C1", "C2"].map((value) => <option key={value}>{value}</option>)}</select></label>
    <StoreButton type="submit" variant="secondary">{t("readingSelect")}</StoreButton>
  </form>;
}
