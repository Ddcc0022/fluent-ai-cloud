"use client";
import { useState } from "react";
import { useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import { EmptyStage, StudioPlusPage } from "@/components/learn/studio-plus-ui";
import { StoreButton } from "@/components/ui/primitives";

export default function LocalCallPreview() {
  const t = useTranslations();
  const [consent, setConsent] = useState(false);
  return <StudioPlusPage eyebrow={t("callLocal")} title={t("callLocalTitle")} accent={t("callEyebrow")} intro={t("callLocalIntro")} tone="sun" aside={<section className="plus-panel"><p className="learn-section-label">{t("status")}</p><h2>{t("callLocalBlocked")}</h2><p className="plus-note">{t("callLocalCopy")}</p></section>}>
    <EmptyStage label={t("preview")} title={t("callLocalBlocked")} copy={t("callLocalBlockedCopy")} action={<Link className="primary" href="/call">{t("callLocalOff")} <span aria-hidden="true">→</span></Link>} />
    <section className="plus-panel call-consent"><h2>{t("callLocal")}</h2><label><input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} />{t("callLocalConsent")}</label><p className="plus-note">{t("callLocalIntro")}</p><StoreButton disabled>{t("callLocalTitle")}</StoreButton></section>
  </StudioPlusPage>;
}
