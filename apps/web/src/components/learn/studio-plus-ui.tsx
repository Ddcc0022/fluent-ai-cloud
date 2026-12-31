"use client";
import type { ReactNode } from "react";
import { useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import { ServiceNotice, StoreBadge } from "@/components/ui/primitives";
import { canCallCloud, useServiceReadiness } from "@/lib/studio-plus-api";
import type { Readiness } from "@/lib/studio-plus-schemas";

type Tone = "mint" | "coral" | "sky" | "lilac" | "sun";

export function StudioPlusPage({ eyebrow, title, accent, intro, tone, children, aside }: {
  eyebrow: string; title: string; accent: string; intro: string; tone: Tone; children: ReactNode; aside?: ReactNode;
}) {
  const t = useTranslations();
  return <main className={`page-shell learn-page plus-page plus-${tone}`}>
    <div className="learn-breadcrumb"><Link href="/learn/listening">← {t("studioNav")}</Link><span>/</span><span>{t("p58Nav")}</span></div>
    <header className="learn-hero plus-hero"><div><p className="eyebrow"><span className="eyebrow-dot" aria-hidden="true" />{eyebrow}</p><h1>{title}<br /><em>{accent}</em></h1><p>{intro}</p></div><div className="plus-art" aria-hidden="true"><span>{tone === "mint" ? "Aa" : tone === "sky" ? "≋" : tone === "coral" ? "✦" : "◉"}</span><i /><i /><i /><i /></div></header>
    <div className={`plus-layout ${aside ? "plus-layout-aside" : ""}`}><div className="plus-main">{children}</div>{aside && <aside className="plus-aside">{aside}</aside>}</div>
    <nav className="plus-links" aria-label={t("p58Nav")}><Link href="/learn/writing">{t("write")} ↗</Link><Link href="/learn/shadowing">{t("speak")} ↗</Link><Link href="/workspace">{t("workspaceLibrary")} ↗</Link><Link href="/call">{t("callEyebrow").toLowerCase()} ↗</Link></nav>
  </main>;
}

export function ServiceReadinessPanel({ service, onRetry }: { service: Readiness["service"]; onRetry?: () => void }) {
  const t = useTranslations();
  const configured = canCallCloud();
  const { result, reload } = useServiceReadiness(service);
  const label = result.state === "ready" && result.data?.available ? t("serviceReady") : result.state === "checking" ? t("serviceChecking") : result.data?.capabilities.some((item) => item.state === "unconfigured") ? t("serviceUnconfigured") : t("serviceUnavailable");
  const tone = result.state === "ready" && result.data?.available ? "mint" : "sun";
  return <section className="plus-panel service-panel" aria-label={t("serviceStatus")}>
    <div className="plus-panel-head"><div><p className="learn-section-label">{t("servicesEyebrow")}</p><h2>{t("serviceStatus")}</h2></div><StoreBadge tone={tone}>{label}</StoreBadge></div>
    {!configured && <ServiceNotice eyebrow={t("preview")} title={t("serviceMissing")}>{t("serviceMissingCopy")}</ServiceNotice>}
    {configured && result.state === "signed-out" && <ServiceNotice eyebrow={t("serviceStatus")} title={t("serviceSignedOut")}><Link href="/login">{t("login")} →</Link></ServiceNotice>}
    {configured && (result.state === "unavailable" || result.state === "error") && <ServiceNotice eyebrow={t("serviceStatus")} title={t("serviceUnavailable")}>{t("serviceBlockedCopy")}<button type="button" className="plus-text-button" onClick={() => { reload(); onRetry?.(); }}>{t("start")}</button></ServiceNotice>}
    {result.state === "ready" && result.data && result.data.capabilities.length > 0 && <ul className="capability-list">{result.data.capabilities.map((item) => <li key={item.name}><span>{item.name.replaceAll("_", " ")}</span><i data-ok={item.available || undefined}>{item.available ? t("serviceReady") : t("serviceBlocked")}</i></li>)}</ul>}
    {result.state === "ready" && !result.data?.available && <p className="plus-note">{t("serviceBlockedCopy")}</p>}
  </section>;
}

export function EmptyStage({ label, title, copy, action }: { label: string; title: string; copy: string; action?: ReactNode }) {
  return <section className="plus-panel plus-empty"><p className="learn-section-label">{label}</p><h2>{title}</h2><ServiceNotice eyebrow={label} title={title}>{copy}</ServiceNotice>{action && <div className="actions">{action}</div>}</section>;
}
