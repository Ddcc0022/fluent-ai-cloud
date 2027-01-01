"use client";
import { Suspense, useEffect, useRef, useState } from "react";
import { useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";
import { Link, useRouter } from "@/i18n/navigation";
import { ServiceNotice, StoreBadge, StoreButton } from "@/components/ui/primitives";
import { ReadingStudio } from "@/components/learn/reading-studio";
import { readingListPagePath, useReadingList, useStudioResourceWhen } from "@/lib/studio-api";
import { readingListSchema } from "@/lib/studio-schemas";

const PAGE_SIZE = 50;
const LEVELS = ["A1", "A2", "B1", "B2", "C1", "C2"] as const;
/** Catalogue totals are only shown when the server returned a finite count. */
export function readingTotals(total: number | undefined, loaded: number) {
  const totalPages = total !== undefined ? Math.max(1, Math.ceil(total / PAGE_SIZE)) : undefined;
  const hasMore = total !== undefined ? loaded < total : loaded > 0 && loaded % PAGE_SIZE === 0;
  return { totalPages, hasMore };
}

export const readingFilterTarget = (topic: string, level: string, q = "") => {
  const query = new URLSearchParams();
  if (q.trim()) query.set("q", q.trim().slice(0, 80));
  if (topic !== "any") query.set("topic", topic);
  if (level !== "current") query.set("cefr", level);
  return `/learn/reading${query.size ? `?${query.toString()}` : ""}`;
};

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
  const level = requestedLevel && LEVELS.includes(requestedLevel as typeof LEVELS[number]) ? requestedLevel : "current";
  const q = (params.get("q") ?? "").trim().slice(0, 80);
  const canonicalSelected = selected && /^[A-Za-z0-9_-]{1,120}$/.test(selected) ? selected : null;
  const { result, reload } = useReadingList(topic, level, q);
  // A fresh catalog query (filter/search change) resets the accumulated pages.
  const queryKey = `${topic}|${level}|${q}`;
  const firstKey = useRef(queryKey);
  const firstItems = result.status === "ready" ? result.data.items : [];
  const total = result.status === "ready" ? result.data.total : undefined;
  const [extraItems, setExtraItems] = useState<typeof firstItems>([]);
  const [nextOffset, setNextOffset] = useState(PAGE_SIZE);
  const [wantMore, setWantMore] = useState(false);
  const [extraError, setExtraError] = useState(false);
  useEffect(() => {
    if (firstKey.current === queryKey) return;
    firstKey.current = queryKey;
    setExtraItems([]);
    setNextOffset(PAGE_SIZE);
    setWantMore(false);
    setExtraError(false);
  }, [queryKey]);
  const pagePath = readingListPagePath(topic, level, nextOffset, PAGE_SIZE, q);
  const nextPage = useStudioResourceWhen(wantMore, pagePath, readingListSchema, [topic, level, q, nextOffset]);
  useEffect(() => {
    const page = nextPage.result;
    if (!wantMore) return;
    if (page.status === "ready") {
      setExtraItems((prev) => {
        const seen = new Set(prev.map((item) => item.id));
        return [...prev, ...page.data.items.filter((item) => !seen.has(item.id))];
      });
      setNextOffset((value) => value + PAGE_SIZE);
      setExtraError(false);
      setWantMore(false);
    } else if (page.status === "error" || page.status === "missing") {
      // Keep what is already shown; surface a retry instead of silently stopping.
      if (page.message !== "Loading" && page.message !== "Not loaded") { setExtraError(true); setWantMore(false); }
    }
  }, [wantMore, nextPage.result]);
  const items = [...firstItems, ...extraItems];
  const loadingMore = wantMore;
  const hasMore = total === undefined ? items.length > 0 && items.length % PAGE_SIZE === 0 : items.length < total;
  const loadMore = () => { if (!wantMore) { setExtraError(false); setWantMore(true); } };
  const jumpTo = (offset: number) => {
    setExtraItems([]); setNextOffset(Math.max(PAGE_SIZE, offset)); setWantMore(true);
  };
  if (canonicalSelected) return <main className="page-shell learn-page"><div className="learn-breadcrumb"><Link href="/learn/reading">← {t("readingTitlePage")}</Link><span>/</span><span>{t("readingTitle")}</span></div><ReadingStudio lessonId={canonicalSelected} level={level} topic={topic === "any" ? "Reading" : topic} /></main>;
  return <main className="page-shell learn-page">
    <header className="learn-hero"><div><p className="eyebrow"><span className="eyebrow-dot" aria-hidden="true" />{t("readingEyebrow")}</p><h1>{t("readingTitle")}<br /><em>{t("readingTitleAccent")}</em></h1><p>{t("readingLead")}</p></div><div className="learn-hero-art reading-art" aria-hidden="true"><span>Read</span><i /><i /><i /><i /></div></header>
    <section className="learn-surface reading-search"><p className="learn-section-label">01 / {t("readingTitlePage")}</p><h2>{t("readingSelect")}</h2>
      <ReadingFilters topic={topic} level={level} q={q} onSubmit={(values) => router.push(readingFilterTarget(values.topic, values.level, values.q))} />
      <div className="reading-library-meta" role="status" aria-live="polite">
        {result.status === "ready" && total !== undefined
          ? <p className="reading-count"><strong>{total}</strong> {t("readingTotalUnit")}</p>
          : result.status === "missing" && result.message === "Loading" ? <p className="reading-count">{t("readingLoading")}</p> : null}
        {items.length > 0 && <span className="reading-visible">{t("readingShown")}: {items.length} / {total ?? items.length}</span>}
        {q && <span className="reading-query-chip">{t("readingSearchLabel")}: “{q}” <button type="button" onClick={() => router.push(readingFilterTarget(topic, level))}>{t("readingClearSearch")}</button></span>}
      </div>
      {result.status === "ready" && items.length > 0 ? <div className="lesson-cards">{items.map((item, index) => <article key={item.id} className="lesson-card"><div className="lesson-card-top"><StoreBadge tone={["mint", "coral", "sun", "lilac"][index % 4] as "mint" | "coral" | "sun" | "lilac"}>{item.level}</StoreBadge><span className="lesson-index">{String(index + 1).padStart(2, "0")}</span></div><h3>{item.title}</h3><p>{item.topic}</p><Link href={`/learn/reading?lesson=${encodeURIComponent(item.id)}`}>{t("openReading")} <span aria-hidden="true">→</span></Link></article>)}</div> :
        result.status === "ready" && (q !== "" || topic !== "any" || level !== "current" || (total ?? 0) > 0) ? <div className="reading-empty" role="status">
          <div className="learn-empty-dot" aria-hidden="true">Aa</div>
          <h3>{t("readingEmptyTitle")}</h3>
          <p>{t("readingEmptyCopy")}</p>
          <StoreButton variant="secondary" onClick={() => router.push("/learn/reading")}>{t("readingResetFilters")}</StoreButton>
          <p className="plus-note">{t("readingMissingCopy")}</p>
        </div> :
        <ServiceNotice eyebrow={t("preview")} title={t("readingMissing")}>{t("readingMissingCopy")}</ServiceNotice>}
      {extraError && <p className="error" role="alert">{t("readingMoreFailed")} <button type="button" className="dictation-link" onClick={loadMore}>{t("readingRetry")}</button></p>}
      {result.status === "ready" && items.length > 0 && hasMore && <div className="reading-more">
        <StoreButton variant="secondary" disabled={loadingMore} onClick={loadMore}>{loadingMore ? t("serviceChecking") : t("readingLoadMore")}</StoreButton>
        {total !== undefined && <span>{t("readingShown")}: {items.length} / {total}</span>}
        {total !== undefined && total > PAGE_SIZE * 2 && <nav className="reading-pages" aria-label={t("readingPages")}>
          {Array.from({ length: Math.ceil(total / PAGE_SIZE) }, (_, page) => <button key={page} type="button" className="reading-page-btn" aria-current={items.length > (page + 1) * PAGE_SIZE ? "true" : page === 0 && items.length <= PAGE_SIZE ? "true" : undefined} disabled={loadingMore} onClick={() => jumpTo(page * PAGE_SIZE)}>{page + 1}</button>)}
        </nav>}
      </div>}
      {result.status === "ready" && items.length > 0 && !hasMore && <p className="reading-end" role="status">{t("readingAllShown")} · {items.length} / {total ?? items.length} <button type="button" className="dictation-link" onClick={() => { setExtraItems([]); reload(); }}>{t("readingBackToTop")}</button></p>}
    </section>
  </main>;
}

function ReadingFilters({ topic, level, q, onSubmit }: { topic: string; level: string; q: string; onSubmit: (values: { topic: string; level: string; q: string }) => void }) {
  const t = useTranslations();
  const [nextTopic, setNextTopic] = useState(topic);
  const [nextLevel, setNextLevel] = useState(level);
  const [nextQ, setNextQ] = useState(q);
  useEffect(() => { setNextQ(q); }, [q]);
  return <form className="reading-filters" aria-label={t("readingFilters")} onSubmit={(event) => { event.preventDefault(); onSubmit({ topic: nextTopic, level: nextLevel, q: nextQ }); }}>
    <label className="reading-filters-search">{t("readingSearchLabel")}
      <input type="search" value={nextQ} maxLength={80} placeholder={t("readingSearchPlaceholder")} onChange={(event) => setNextQ(event.target.value)} />
    </label>
    <label>{t("readingTopic")}<select value={nextTopic} onChange={(event) => setNextTopic(event.target.value)}><option value="any">{t("readingFilterAny")}</option><option value="science">Science</option><option value="travel">Travel</option><option value="culture">Culture</option></select></label>
    <label>{t("level")}<select value={nextLevel} onChange={(event) => setNextLevel(event.target.value)}><option value="current">{t("readingFilterAllLevels")}</option>{LEVELS.map((value) => <option key={value}>{value}</option>)}</select></label>
    <StoreButton type="submit" variant="secondary">{t("readingSearchSubmit")}</StoreButton>
  </form>;
}
