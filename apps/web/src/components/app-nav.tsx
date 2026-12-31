"use client";
import {useTranslations} from "next-intl";
import {Link,usePathname} from "@/i18n/navigation";

export function AppNav({ locale }: { locale: string }) {
  const t = useTranslations();
  const pathname = usePathname();
  const other = locale === "vi" ? "en" : "vi";
  return (
    <header className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-4 px-5 py-5">
      <Link href="/" className="text-xl font-extrabold tracking-tight">fluent<span style={{color: "var(--brand)"}}>.</span></Link>
      <nav className="flex flex-wrap items-center gap-3" aria-label="Main navigation">
        <Link href="/register">{t("signup")}</Link>
        <Link href="/login">{t("login")}</Link>
        <Link href="/placement">{t("placement")}</Link>
        <Link className="secondary" href={pathname} locale={other}>{other === "en" ? "English" : "Tiếng Việt"}</Link>
      </nav>
    </header>
  );
}
