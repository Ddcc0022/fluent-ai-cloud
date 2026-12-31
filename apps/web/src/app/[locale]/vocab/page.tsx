"use client";
import { useState } from "react";
import { useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import { ServiceNotice, StoreBadge, StoreButton, StoreMeter, StoreStep } from "@/components/ui/primitives";
import { reviewCard, useVocabularyDeck } from "@/lib/studio-api";
import type { VocabularyCard } from "@/lib/studio-schemas";

export default function VocabularyReview() {
  const t = useTranslations();
  const { result, reload } = useVocabularyDeck();
  const cards = result.status === "ready" ? result.data.cards : [];
  const [index, setIndex] = useState(0);
  const [revealed, setRevealed] = useState(false);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const current = cards[index];
  async function grade(value: 1 | 2 | 3) {
    if (!current || saving) return;
    setSaving(true); setMessage("");
    const response = await reviewCard(current.id, value);
    setSaving(false);
    if (response.status !== "ready") { setMessage(t("requestFailed")); return; }
    setRevealed(false);
    if (index + 1 >= cards.length) { setIndex(0); reload(); } else setIndex(index + 1);
  }
  return <main className="page-shell learn-page">
    <header className="learn-hero vocab-hero"><div><p className="eyebrow"><span className="eyebrow-dot" aria-hidden="true" />{t("vocabularyEyebrow")}</p><h1>{t("vocabularyTitle")}<br /><em>{t("vocabularyTitleAccent")}</em></h1><p>{t("vocabularyLead")}</p></div><div className="learn-hero-art" aria-hidden="true"><span>Aa</span><i /><i /><i /><i /><i /></div></header>
    <div className="vocab-layout">
      <section className="learn-surface vocab-deck" aria-labelledby="vocab-heading"><div className="vocab-deck-head"><div><p className="learn-section-label">01 / {t("reviewCard")}</p><h2 id="vocab-heading">{t("vocabularyCard")}</h2></div><Link href="/learn/reading">{t("readingTitlePage")} ↗</Link></div>
        {current ? <><StoreStep current={index + 1} total={cards.length} label={t("reviewCard")} />
          <div className="vocab-card"><StoreBadge tone="sun">{current.entry.phonetic || "—"}</StoreBadge><h2>{current.entry.term}</h2><p className="vocab-term-hint">{t("vocabularyReveal")}</p>
            {revealed ? <div className="vocab-definition"><h3>{t("readingWordDetails")}</h3><p>{current.entry.meaning}</p>{current.entry.examples.map((example, pos) => <p key={pos}>{example}</p>)}</div> : <button type="button" className="vocab-reveal" onClick={() => setRevealed(true)}>{t("vocabularyReveal")}</button>}
          </div>
          {revealed && <div className="vocab-review-actions"><StoreButton variant="quiet" disabled={saving} onClick={() => void grade(1)}>{t("vocabularyReview")}</StoreButton><StoreButton variant="secondary" disabled={saving} onClick={() => void grade(2)}>{t("vocabularyPractice")}</StoreButton><StoreButton disabled={saving} onClick={() => void grade(3)}>{t("next")} <span aria-hidden="true">→</span></StoreButton></div>}
          <p className="vocab-intervals">{t("vocabularyIntervals")}</p>{message && <p role="alert">{message}</p>}
        </> : <div className="vocab-empty"><ServiceNotice eyebrow={t("preview")} title={t("vocabularyMissing")}>{t("vocabularyMissingCopy")}</ServiceNotice><StoreButton variant="secondary" onClick={reload}>{t("placement")}</StoreButton></div>}
      </section>
      <aside className="learn-surface vocab-progress"><p className="learn-section-label">02 / {t("vocabularyEyebrow")}</p><h2>{t("vocabularyTitle")}</h2><p>{t("vocabularyLead")}</p><StoreMeter value={cards.length === 0 ? 0 : index + 1} maximum={Math.max(1, cards.length)} label={t("vocabularyCard")} /><div className="vocab-stat"><span>{cards.length}</span><small>{t("vocabularyCard")}</small></div><p className="learn-cloud-note">{t("status")} · {t("vocabularyIntervals")}</p></aside>
    </div>
  </main>;
}
