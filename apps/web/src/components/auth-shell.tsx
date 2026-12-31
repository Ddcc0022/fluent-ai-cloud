import type { ReactNode } from "react";
import { useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";

/** Shared desktop editorial panel and semantic heading for auth and studio forms. */
export function AuthShell({ eyebrow, title: pageTitle, description, children, studio = false }: {
  eyebrow: string; title: string; description: string; children: ReactNode; studio?: boolean;
}) {
  const t = useTranslations();
  return (
    <main className={`page-shell ${studio ? "placement-page" : "auth-page"}`}>
      <div className={studio ? "placement-layout" : "auth-layout"}>
        <section className="auth-intro" aria-labelledby="auth-intro-title">
          <p className="auth-eyebrow">{studio ? t("placementSample") : t("formEyebrow")}</p>
          <h2 id="auth-intro-title">
            {studio ? t("placementTitle") : t("authImageTitle")}<br />
            <em>{t("heroAccent")}</em>
          </h2>
          <p className="auth-intro-copy">{studio ? t("placementLead") : t("authImageLead")}</p>
          <div className="auth-postcard" aria-hidden="true">
            <div className="auth-postcard-heading"><span>01</span><span>Fluent.</span></div>
            <p>“{t("authImageNote")}”</p>
            <div className="auth-quote-line"><span /><span /><span /><span /></div>
            <div className="auth-postcard-art"><i /><i /><i /><i /><i /><i /><i /></div>
          </div>
          <ul className="auth-points">
            <li><span aria-hidden="true">✓</span>{t("authPointOne")}</li>
            <li><span aria-hidden="true">✓</span>{t("authPointTwo")}</li>
            <li><span aria-hidden="true">✓</span>{t("authPointThree")}</li>
          </ul>
          <Link href="/" className="auth-back"><span aria-hidden="true">←</span>{studio ? t("placementBack") : t("back")}</Link>
        </section>
        <section className={studio ? "placement-card" : "auth-card"} aria-labelledby="auth-page-title">
          <p className="auth-card-eyebrow">{eyebrow}</p>
          <h1 id="auth-page-title">{pageTitle}</h1>
          <p className="auth-card-lead">{description}</p>
          {children}
        </section>
      </div>
    </main>
  );
}
