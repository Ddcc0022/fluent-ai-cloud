"use client";
import { useState } from "react";
import { useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import { EmptyStage, ServiceReadinessPanel, StudioPlusPage } from "@/components/learn/studio-plus-ui";
import { PushToTalkCall } from "@/components/call/push-to-talk-call";
import { StoreBadge, StoreButton } from "@/components/ui/primitives";

export default function CallSetup() {
  const t = useTranslations();
  const [mode, setMode] = useState<"free" | "tutor" | "pronunciation">("free");
  const [speed, setSpeed] = useState<0.8 | 1>(1);
  const [captions, setCaptions] = useState(true);
  const [corrections, setCorrections] = useState(true);
  return <StudioPlusPage eyebrow={t("callEyebrow")} title={t("callTitle")} accent={t("callTitleAccent")} intro={t("callIntro")} tone="mint" aside={<ServiceReadinessPanel service="voice" />}>
    <section className="plus-panel call-controls"><p className="learn-section-label">01 / {t("callMode")}</p><h2>{t("callMode")}</h2>
      <fieldset className="choice-cards"><legend>{t("callMode")}</legend>
        {[["free", "01", t("callFree")], ["tutor", "02", t("callTutor")], ["pronunciation", "03", t("callPronunciation")]].map(([value, index, text]) => <label key={value} data-chosen={mode === value || undefined}><input type="radio" name="call-mode" value={value} checked={mode === value} onChange={() => setMode(value as "free" | "tutor" | "pronunciation")} /><strong>{index}</strong><span>{text}</span></label>)}
      </fieldset>
      <div className="call-setting"><label htmlFor="call-speed">{t("callSpeed")}</label><select id="call-speed" value={speed} onChange={(event) => setSpeed(Number(event.target.value) as 0.8 | 1)}><option value={0.8}>{t("callSlow")}</option><option value={1}>{t("callNormal")}</option></select></div>
      <div className="call-setting call-scope"><span>{t("callScope")}</span><strong>{t("callScopeEmpty")}</strong><Link href="/workspace">{t("workspaceLibrary")} →</Link></div>
      <div className="call-toggles"><label><input type="checkbox" checked={captions} onChange={(event) => setCaptions(event.target.checked)} />{t("callCaptions")}</label><label><input type="checkbox" checked={corrections} onChange={(event) => setCorrections(event.target.checked)} />{t("callCorrections")}</label></div>
    </section>
    <EmptyStage label={t("serviceStatus")} title={t("callMissing")} copy={t("callMissingCopy")} action={<StoreButton disabled>{t("callStart")}</StoreButton>} />
    <PushToTalkCall />
    <section className="plus-panel call-transport"><div><p className="learn-section-label">02 / {t("callLocal")}</p><h2>{t("callLocal")}</h2><p className="plus-note">{t("callLocalCopy")}</p></div><Link className="secondary" href="/call-local">{t("callLocalPreview")} <span aria-hidden="true">→</span></Link></section>
    <p className="plus-note">{t("callStartHint")}</p><StoreBadge tone="sun">{t("status")}</StoreBadge>
  </StudioPlusPage>;
}
