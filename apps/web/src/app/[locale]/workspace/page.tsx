"use client";
import { useTranslations } from "next-intl";
import { ServiceReadinessPanel, StudioPlusPage } from "@/components/learn/studio-plus-ui";
import { StoreButton } from "@/components/ui/primitives";

export default function Workspace() {
  const t = useTranslations();
  return <StudioPlusPage eyebrow={t("workspaceEyebrow")} title={t("workspaceTitle")} accent={t("workspaceTitleAccent")} intro={t("workspaceIntro")} tone="sky" aside={<ServiceReadinessPanel service="rag" />}>
    <section className="plus-panel workspace-upload"><div className="plus-panel-head"><div><p className="learn-section-label">01 / {t("workspaceUpload")}</p><h2>{t("workspaceUploadMissing")}</h2></div></div><p>{t("workspaceUploadCopy")}</p><div className="upload-zone" role="status"><span aria-hidden="true">＋</span><strong>{t("workspaceUpload")}</strong><small>{t("workspaceKind")}: PDF · DOCX · PPTX · TXT · MP3 · WAV</small></div><StoreButton disabled>{t("workspaceUpload")}</StoreButton></section>
    <section className="plus-panel workspace-library"><div className="plus-panel-head"><div><p className="learn-section-label">02 / {t("workspaceLibrary")}</p><h2>{t("workspaceLibrary")}</h2></div></div><div className="doc-empty" role="status"><span aria-hidden="true">▤</span><div><strong>{t("workspaceLibraryMissing")}</strong><p>{t("workspaceLibraryCopy")}</p></div></div></section>
    <section className="plus-panel workspace-query"><p className="learn-section-label">03 / {t("workspaceRag")}</p><h2>{t("workspaceRag")}</h2><p className="plus-note">{t("workspaceRagHint")}</p><form onSubmit={(event) => event.preventDefault()}><label htmlFor="workspace-question">{t("workspaceQuery")}</label><div className="plus-search"><input id="workspace-question" maxLength={4000} placeholder={t("workspaceQueryPlaceholder")} disabled /><StoreButton type="submit" disabled>{t("workspaceSearch")}</StoreButton></div></form><p className="plus-note" role="status">{t("serviceBlockedCopy")}</p></section>
    <section className="plus-panel plus-privacy"><span aria-hidden="true">◇</span><div><h2>{t("workspacePrivacy")}</h2><p>{t("workspacePrivacyCopy")}</p></div></section>
  </StudioPlusPage>;
}
