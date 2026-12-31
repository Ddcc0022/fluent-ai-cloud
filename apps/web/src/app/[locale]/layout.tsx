import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { NextIntlClientProvider } from "next-intl";
import { getMessages, setRequestLocale } from "next-intl/server";
import "../globals.css";
import { AppNav } from "@/components/app-nav";

export const metadata: Metadata = { title: "Fluent AI", description: "Learn English in a cloud-only workspace" };
export function generateStaticParams() { return [{ locale: "vi" }, { locale: "en" }]; }

export default async function LocaleLayout({
  children, params,
}: { children: React.ReactNode; params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  if (locale !== "vi" && locale !== "en") notFound();
  setRequestLocale(locale);
  const messages = await getMessages();
  return (
    <html lang={locale}>
      <body><NextIntlClientProvider messages={messages}><AppNav locale={locale} />{children}</NextIntlClientProvider></body>
    </html>
  );
}
