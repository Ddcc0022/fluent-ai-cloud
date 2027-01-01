"use client";
import { useTranslations } from "next-intl";
import { Link, usePathname } from "@/i18n/navigation";

export function AppNav({ locale }: { locale: string }) {
  const t = useTranslations();
  const pathname = usePathname();
  const other = locale === "vi" ? "en" : "vi";
  return (
    <header className="site-header">
      <Link href="/" className="brand" aria-label={t("homeLabel")}>
        <span className="brand-mark" aria-hidden="true">
          <svg width="24" height="25" viewBox="0 0 24 25" fill="none"><path d="M5 16.5C8.3 15.3 9.6 12 10.8 7.7c.8-2.9 2.8-4.1 5-3.6 1.7.4 2.8 2 2.5 3.6-.4 2-3 2.4-5.9 1.5" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" /></svg>
        </span>
        <span>fluent<span style={{ color: "var(--brand)" }}>.</span></span>
      </Link>
      <nav className="nav-links" aria-label={t("navLabel")}>
        <Link href="/learn/listening">{t("studioNav")}</Link>
        <Link href="/learn/dictation">{t("dictationTitlePage")}</Link>
        <Link href="/learn/shadowing">{t("speak")}</Link>
        <Link href="/learn/writing">{t("p58Nav")}</Link>
        <Link href="/learn/tutor">{t("tutorTitle")}</Link>
        <Link href="/learn/chat">{t("chatTitle")}</Link>
        <Link href="/learn/data">{t("dataTitle")}</Link>
        <Link href="/register">{t("signup")}</Link>
        <Link href="/login">{t("login")}</Link>
        <Link href="/placement">{t("placement")}</Link>
        <Link className="secondary" href={pathname} locale={other} aria-label={t("languageSwitch")}>
          <span className="language-code">{other.toUpperCase()}</span>
          {other === "en" ? "English" : "Tiếng Việt"}
        </Link>
      </nav>
    </header>
  );
}
