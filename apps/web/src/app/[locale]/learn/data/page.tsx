"use client";
import { useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import { StoreBadge } from "@/components/ui/primitives";
import { formatRows, useDataLedger } from "@/lib/data-ledger-api";

export default function DataLedgerPage() {
  const t = useTranslations();
  const ledger = useDataLedger();
  const data = ledger.state === "ready" ? ledger.data : null;
  return <main className="page-shell learn-page data-page">
    <div className="learn-breadcrumb"><Link href="/learn/listening">← {t("studioNav")}</Link><span>/</span><span>{t("dataTitle")}</span></div>
    <header className="learn-hero data-hero"><div><p className="eyebrow"><span className="eyebrow-dot" aria-hidden="true" />{t("dataEyebrow")}</p><h1>{t("dataTitle")}<br /><em>{t("dataAccent")}</em></h1><p>{t("dataLead")}</p></div><div className="learn-hero-art" aria-hidden="true"><span>DB</span><i /><i /><i /><i /></div></header>
    {ledger.state === "missing" && <section className="plus-panel"><p className="plus-note">{t("serviceMissingCopy")}</p></section>}
    {ledger.state === "loading" && <section className="plus-panel"><p className="plus-note" role="status">{t("dataLoading")}</p></section>}
    {ledger.state === "error" && <section className="plus-panel"><p className="error" role="alert">{t("dataError")}</p></section>}
    {data && <>
      <section className="plus-panel data-summary"><p className="learn-section-label">01 / {t("dataVerified")}</p><h2>{t("dataVerified")}</h2>
        <div className="plus-metrics">
          <div><span>{t("dataConfirmedRows")}</span><strong>{formatRows(data.confirmed_rows)}</strong></div>
          <div><span>{t("dataDatasets")}</span><strong>{data.dataset_count}</strong></div>
          <div><span>{t("dataStoredRows")}</span><strong>{data.cloud_rows_stored}</strong></div>
          <div><span>{t("dataCheckedAt")}</span><strong className="data-date">{data.generated_at.slice(0, 10)}</strong></div>
        </div>
        {data.group_rows && <div className="data-groups">{Object.entries(data.group_rows).map(([group, rows]) => <div key={group}><span>{group === "text" ? t("dataGroupText") : group === "audio" ? t("dataGroupAudio") : t("dataGroupCurriculum")}</span><strong>{formatRows(rows)}</strong></div>)}</div>}
        <p className="plus-note">{t("dataHonesty")}</p>
        <p className="plus-note">{t("dataSource")}: {data.source}</p>
      </section>
      <section className="plus-panel data-table"><p className="learn-section-label">02 / {t("dataTable")}</p><h2>{t("dataTable")}</h2>
        <ul className="data-dataset-list">{data.datasets.map((item) => <li key={item.key}>
          <div className="data-dataset-head"><strong>{item.repo_id}</strong><StoreBadge tone={item.rows === null ? "sun" : "mint"}>{item.rows === null ? t("dataUnverified") : formatRows(item.rows)}</StoreBadge></div>
          <p>{t("dataLicense")}: {item.license}{item.hub_gated ? ` · ${t("dataGated")}` : ""}</p>
          <small>{t("dataRevision")}: {item.hub_revision || "—"}</small>
        </li>)}</ul>
      </section>
    </>}
  </main>;
}
