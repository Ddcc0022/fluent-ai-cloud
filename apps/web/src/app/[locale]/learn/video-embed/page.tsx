"use client";
import { useState } from "react";
import { useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import { ServiceNotice, StoreButton } from "@/components/ui/primitives";
import { saveStudyNote, useVideoStudy } from "@/lib/studio-api";
import { studyNoteSchema } from "@/lib/studio-schemas";
import { ytEmbedUrl } from "@/lib/embed-policy";

export default function VideoStudyPage() {
  const t = useTranslations();
  const { result } = useVideoStudy("current");
  const [seconds, setSeconds] = useState(0);
  const [note, setNote] = useState("");
  const [message, setMessage] = useState("");
  const [saving, setSaving] = useState(false);
  async function save() {
    if (result.status !== "ready") return;
    const parsed = studyNoteSchema.safeParse({ at_seconds: seconds, text: note.trim() });
    if (!parsed.success) { setMessage(t("requestFailed")); return; }
    setSaving(true); setMessage("");
    const saved = await saveStudyNote(result.data.id, parsed.data);
    setSaving(false); setMessage(saved.status === "ready" ? t("videoNoteSaved") : t("videoNoteUnavailable"));
  }
  const study = result.status === "ready" ? result.data : null;
  const embed = study ? ytEmbedUrl(study.youtube_id) : null;
  return <main className="page-shell learn-page">
    <header className="learn-hero"><div><p className="eyebrow"><span className="eyebrow-dot" aria-hidden="true" />{t("videoEyebrow")}</p><h1>{t("videoTitle")}<br /><em>{t("videoTitleAccent")}</em></h1><p>{t("videoLead")}</p></div><div className="learn-hero-art video-art" aria-hidden="true"><span>Play</span><i /><i /><i /><i /></div></header>
    <div className="video-layout"><section className="learn-surface"><p className="learn-section-label">01 / {t("videoTitlePage")}</p><h2>{study ? study.title : t("videoMissing")}</h2><p className="learn-meta">{t("videoConsent")}</p>
      {study && embed ? <iframe className="video-frame" src={embed} title={study.title || "YouTube"} loading="lazy" allow="fullscreen" referrerPolicy="strict-origin-when-cross-origin" /> : <ServiceNotice eyebrow={t("preview")} title={t("videoMissing")}>{t("videoMissingCopy")}</ServiceNotice>}
      <Link href="/learn/listening" className="word-deck-link">{t("listeningTitle")} <span aria-hidden="true">→</span></Link>
    </section><aside className="learn-surface video-notes"><p className="learn-section-label">02 / {t("videoNote")}</p><h2>{t("videoNote")}</h2>
      <form className="video-note-form" onSubmit={(event) => { event.preventDefault(); void save(); }}>
        <label htmlFor="study-timestamp">{t("videoTime")}</label><input id="study-timestamp" type="number" min={0} max={86400} value={seconds} onChange={(event) => setSeconds(Number(event.target.value))} required />
        <label htmlFor="study-note">{t("videoNote")}</label><textarea id="study-note" required maxLength={400} rows={5} value={note} onChange={(event) => setNote(event.target.value)} placeholder={t("videoNotePlaceholder")} />
        <StoreButton type="submit" disabled={saving || result.status !== "ready" || !note.trim()}>{t("videoAddNote")}</StoreButton>
      </form>{message && <p role="status">{message}</p>}
    </aside></div>
  </main>;
}
