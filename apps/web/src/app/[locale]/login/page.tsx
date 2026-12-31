"use client";
import { zodResolver } from "@hookform/resolvers/zod";
import { useTranslations } from "next-intl";
import { useRouter } from "@/i18n/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { AuthShell } from "@/components/auth-shell";
import { FormField, ServiceNotice } from "@/components/ui/primitives";
import { hasConfiguredApi, login } from "@/lib/api";
import { loginSchema, type LoginValues } from "@/lib/validation";
import { Link } from "@/i18n/navigation";

const loginFormOptions = {
  resolver: zodResolver(loginSchema),
  mode: "onSubmit" as const,
  defaultValues: { email: "", password: "" },
};

export default function Login() {
  const t = useTranslations();
  const router = useRouter();
  const [configured] = useState(hasConfiguredApi);
  const [requestError, setRequestError] = useState("");
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<LoginValues>(loginFormOptions);
  const submit = async (values: LoginValues) => {
    try {
      setRequestError("");
      await login(values.email, values.password);
      router.push("/placement");
    } catch { setRequestError(t("requestFailed")); }
  };
  return (
    <AuthShell eyebrow={t("formEyebrow")} title={t("loginTitle")} description={t("loginLead")}>
      {!configured && <ServiceNotice eyebrow={t("preview")} title={t("unavailableTitle")}>{t("unavailableLead")}</ServiceNotice>}
      <form className="auth-form" noValidate onSubmit={handleSubmit(submit)}>
        <FormField name="email" label={t("email")} error={errors.email ? t("invalidEmail") : undefined}>
          <input id="email" {...register("email")} type="email" autoComplete="email" placeholder="you@example.com"
            aria-invalid={Boolean(errors.email)} aria-describedby={errors.email ? "email-error" : undefined} />
        </FormField>
        <FormField name="password" label={t("password")} error={errors.password ? t("invalidPassword") : undefined}>
          <input id="password" {...register("password")} type="password" autoComplete="current-password" placeholder="••••••••••••"
            aria-invalid={Boolean(errors.password)} aria-describedby={errors.password ? "password-error" : undefined} />
        </FormField>
        {requestError && <p className="error" role="alert">{requestError}</p>}
        <button className="primary auth-submit" type="submit" disabled={isSubmitting || !configured}>
          {t("login")}<span aria-hidden="true">→</span>
        </button>
        <p className="auth-secure"><span aria-hidden="true">✓</span>{t("formSecure")}</p>
        <p className="auth-switch">{t("noAccount")} <Link href="/register">{t("signup")}</Link></p>
      </form>
    </AuthShell>
  );
}
