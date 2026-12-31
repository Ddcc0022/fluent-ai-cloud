"use client";
import { useState } from "react";
import { useTranslations } from "next-intl";
import { Link, useRouter } from "@/i18n/navigation";
import { ServiceNotice, StoreButton } from "@/components/ui/primitives";
import { lookupWord, saveReviewCard, useReadingText } from "@/lib/studio-api";
import type { ReadingText, VocabularyEntry } from "@/lib/studio-schemas";

type Word = ReadingText["sections"][number]["paragraphs"][number][number];

export function ReadingStudio({ lessonId, level, topic }: { lessonId: string; level: string; topic: string }) {
  const t = useTranslations();
  const { result: reading } = useReadingText(lessonId);
  const [word, setWord] = useState<Word | null>(null);
  const [entry, setEntry] = useState<VocabularyEntry | null>(null);
  const [lookupState, setLookupState] = useState<"idle" | "loading" | "missing" | "error">("idle");
  const [saveState, setSaveState] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const items = reading.status === "ready" ? reading.data.sections : [];
  async function openWord(selected: Word) {
    setWord(selected); setEntry(null); setLookupState("loading"); setSaveState("idle");
    const result = await lookupWord(selected.text);
    if (result.status === "ready") { setEntry(result.data); setLookupState("idle"); }
    else setLookupState(result.status);
  }
  async function saveEntry() {
    if (!entry) return;
    setSaveState("saving");
    const result = await saveReviewCard(entry.id);
    setSaveState(result.status === "ready" ? "saved" : "error");
  }
  return <div className="reading-layout">
    <section className="learn-surface reading-paper" aria-label={t("readingTitlePage")}>
      <div className="reading-paper-head"><p className="learn-section-label">01 / {t("readingTitlePage")}</p><h1>{reading.status === "ready" ? reading.data.title : t("readingMissing")}</h1>
        {reading.status === "ready" && <div className="learn-meta"><span>{reading.data.level}</span><span>{reading.data.topic}</span>{reading.data.known_vocab_percent !== null && <span>{t("readingKnown")}: {Math.round(reading.data.known_vocab_percent)}%</span>}</div>}
      </div>
      {reading.status === "ready" ? <div className="reading-text">{items.map((section, sectionIndex) => <div key={sectionIndex}>{section.paragraphs.map((paragraph, paragraphIndex) => <p key={paragraphIndex}>{paragraph.map((token) => <button type="button" className="read-word" key={token.id} data-low={token.id.toLowerCase().includes("unknown") || undefined} aria-pressed={word?.id === token.id} onClick={() => void openWord(token)}>{token.text} </button>)}</p>)}</div>)}</div> :
        <ServiceNotice eyebrow={t("preview")} title={reading.status === "error" ? t("requestFailed") : t("readingMissing")}>{t("readingMissingCopy")}</ServiceNotice>}
      <div className="reading-quiz"><h2>{t("readingQuizTitle")}</h2><ServiceNotice eyebrow={t("preview")} title={t("readingQuizMissing")}>{t("readingMissingCopy")}</ServiceNotice></div>
    </section>
    <aside className="learn-surface word-panel" aria-live="polite">
      <p className="learn-section-label">02 / {t("readingWordDetails")}</p><h2>{word?.text ?? t("readingTapWord")}</h2><p className="word-hint">{t("readingVocabularyHint")}</p>
      {word && lookupState === "loading" && <p role="status">{t("readingLoading")}</p>}
      {word && (lookupState === "missing" || lookupState === "error") && <ServiceNotice eyebrow={t("readingWordDetails")} title={t("readingWordUnavailable")}>{t("readingWordUnavailableCopy")}</ServiceNotice>}
      {entry && <div className="word-entry"><span className="word-phonetic">{entry.phonetic}</span><h3>{t("readingWordDetails")}</h3><p>{entry.meaning}</p>{entry.examples.length > 0 && <ul>{entry.examples.map((example, index) => <li key={index}>{example}</li>)}</ul>}
        <StoreButton onClick={() => void saveEntry()} disabled={saveState === "saving" || saveState === "saved"}>{saveState === "saving" ? t("readingSavingWord") : saveState === "saved" ? t("readingSavedWord") : t("readingSaveWord")}</StoreButton>{saveState === "error" && <p role="alert">{t("readingSaveFailed")}</p>}</div>}
      {!word && <div className="word-placeholder" aria-hidden="true"><span>Aa</span><i /><i /><i /></div>}
      <div className="word-filter"><span>{t("readingFilters")}</span><strong>{t("readingTopic")}: {topic}</strong><strong>{t("level")}: {level}</strong></div>
      <Link href="/vocab" className="word-deck-link">{t("openDeck")} <span aria-hidden="true">→</span></Link>
    </aside>
  </div>;
}

const readingFilterTarget = (topic: string, level: string) => { const query = new URLSearchParams({ topic }); if (level !== "current") query.set("cefr", level); return `/learn/reading?${query.toString()}`; };
export function ReadingFilterLinks() {
  const t = useTranslations();
  const router = useRouter();
  const [topic, setTopic] = useState("any");
  const [level, setLevel] = useState("current");
  return <form className="reading-filters" aria-label={t("readingFilters")} onSubmit={(event) => { event.preventDefault(); router.push(readingFilterTarget(topic, level)); }}>
    <label>{t("readingTopic")}<select value={topic} onChange={(event) => setTopic(event.target.value)}><option value="any">Any</option><option value="science">Science</option><option value="travel">Travel</option><option value="culture">Culture</option></select></label>
    <label>{t("level")}<select value={level} onChange={(event) => setLevel(event.target.value)}><option value="current">Current</option>{["A1", "A2", "B1", "B2", "C1", "C2"].map((value) => <option key={value}>{value}</option>)}</select></label>
    <StoreButton type="submit" variant="secondary">{t("readingSelect")}</StoreButton>
  </form>;
}
