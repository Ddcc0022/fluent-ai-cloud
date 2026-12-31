"use client";
import { use as usePromise, useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { useTranslations } from "next-intl";
import { useRouter } from "@/i18n/navigation";
import { useForm } from "react-hook-form";
import { AuthShell } from "@/components/auth-shell";
import { FormField, ServiceNotice } from "@/components/ui/primitives";
import { hasConfiguredApi, register, type RegisterRequest } from "@/lib/api";
import { registerSchema } from "@/lib/validation";
import { Link } from "@/i18n/navigation";

const registerFormOptions = {
  resolver: zodResolver(registerSchema),
  mode: "onSubmit" as const,
  defaultValues: { locale: "vi" as const, audio_sample_consent: false, display_name: "", email: "", password: "" },
};

export default function Register({ params }: { params?: Promise<{ locale?: string }> }) {
  const t = useTranslations();
  const router = useRouter();
  const [configured] = useState(hasConfiguredApi);
  const [requestError, setRequestError] = useState("");
  const resolvedParams = params ? usePromise(params) : undefined;
  const locale = resolvedParams?.locale === "en" ? "en" : "vi";
  const { register: field, handleSubmit, formState: { errors, isSubmitting } } = useForm<RegisterRequest>({
    ...registerFormOptions,
    defaultValues: { ...registerFormOptions.defaultValues, locale },
  });
  const submit = async (values: RegisterRequest) => {
    if (!configured) return;
    try {
      setRequestError("");
      await register({ ...values, locale });
      router.push("/placement");
    } catch { setRequestError(t("requestFailed")); }
  };
  return (
    <AuthShell eyebrow={t("formEyebrow")} title={t("registerTitle")} description={t("registerLead")}>
      {!configured && <ServiceNotice eyebrow={t("preview")} title={t("unavailableTitle")}>{t("unavailableLead")}</ServiceNotice>}
      <form className="auth-form" noValidate onSubmit={handleSubmit(submit)}>
        <FormField name="email" label={t("email")} hint={t("emailHint")} error={errors.email ? t("invalidEmail") : undefined}>
          <input id="email" {...field("email")} type="email" autoComplete="email" placeholder="you@example.com"
            aria-invalid={Boolean(errors.email)} aria-describedby={`email-hint${errors.email ? " email-error" : ""}`} />
        </FormField>
        <FormField name="display_name" label={t("name")} error={errors.display_name ? t("invalidName") : undefined}>
          <input id="display_name" {...field("display_name")} autoComplete="name" placeholder="Anna — or your own name"
            aria-invalid={Boolean(errors.display_name)} aria-describedby={errors.display_name ? "display_name-error" : undefined} />
        </FormField>
        <FormField name="password" label={t("password")} hint={t("passwordHint")} error={errors.password ? t("invalidPassword") : undefined}>
          <input id="password" {...field("password")} type="password" autoComplete="new-password" placeholder="••••••••••••"
            aria-invalid={Boolean(errors.password)} aria-describedby={`password-hint${errors.password ? " password-error" : ""}`} />
        </FormField>
        <label className="auth-consent"><input {...field("audio_sample_consent")} type="checkbox" /><span><strong>{t("consent")}</strong><small>{t("consentOptional")}</small></span></label>
        <input type="hidden" {...field("locale")} />
        {requestError && <p className="error" role="alert">{requestError}</p>}
        <button className="primary auth-submit" type="submit" disabled={isSubmitting || !configured}>
          {t("registerAction")}<span aria-hidden="true">→</span>
        </button>
        <p className="auth-secure"><span aria-hidden="true">✓</span>{t("formPrivacy")}</p>
        <p className="auth-switch">{t("haveAccount")} <Link href="/login">{t("login")}</Link></p>
      </form>
    </AuthShell>
  );
}
