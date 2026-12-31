"use client";
import { useTranslations } from "next-intl";
import { Link, usePathname } from "@/i18n/navigation";

export function AppNav({ locale }: { locale: string }) {
  const t = useTranslations();
  const pathname = usePathname();
  const other = locale === "vi" ? "en" : "vi";
  return (
    <header className="site-header">
      <Link href="/" className="brand" aria-label="Fluent AI home">
        <span className="brand-mark" aria-hidden="true">f</span>
        <span>fluent<span style={{ color: "var(--brand)" }}>.</span></span>
      </Link>
      <nav className="nav-links" aria-label="Main navigation">
        <Link href="/register">{t("signup")}</Link>
        <Link href="/login">{t("login")}</Link>
        <Link href="/placement">{t("placement")}</Link>
        <Link className="secondary" href={pathname} locale={other} aria-label={other === "en" ? "Switch to English" : "Chuyển sang tiếng Việt"}>
          {other === "en" ? "EN English" : "VI Tiếng Việt"}
        </Link>
      </nav>
    </header>
  );
}
