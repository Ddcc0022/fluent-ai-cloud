"use client";
import { useTranslations } from "next-intl";
import { ReadingFilterLinks } from "@/components/learn/reading-studio";


export default function ReadingLibrary() {
  const t = useTranslations();
  return <main className="page-shell learn-page">
    <header className="learn-hero"><div><p className="eyebrow"><span className="eyebrow-dot" aria-hidden="true" />{t("readingEyebrow")}</p><h1>{t("readingTitle")}<br /><em>{t("readingTitleAccent")}</em></h1><p>{t("readingLead")}</p></div><div className="learn-hero-art reading-art" aria-hidden="true"><span>Read</span><i /><i /><i /><i /></div></header>
    <section className="learn-surface reading-search"><p className="learn-section-label">01 / {t("readingTitlePage")}</p><h2>{t("readingSelect")}</h2><ReadingFilterLinks />
      <div className="learn-quicklinks"><a href="?topic=science&amp;level=B1">{t("readingTopic")}: Science ↗</a><a href="?topic=travel&amp;level=A2">{t("readingTopic")}: Travel ↗</a><a href="?topic=culture&amp;level=B2">{t("readingTopic")}: Culture ↗</a></div>
      <p className="reading-muted">{t("readingMissingCopy")}</p>
    </section>
  </main>;
}
