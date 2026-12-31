"use client";
import {zodResolver} from "@hookform/resolvers/zod";
import {useTranslations} from "next-intl";
import {useRouter} from "@/i18n/navigation";
import {useState} from "react";
import {useForm} from "react-hook-form";
import {hasConfiguredApi, register, type RegisterRequest} from "@/lib/api";
import {registerSchema} from "@/lib/validation";

export default function Register({params}: {params?: {locale?: string}}) {
  const t = useTranslations();
  const router = useRouter();
  const [error, setError] = useState(hasConfiguredApi() ? "" : "API is not deployed yet / API chưa được triển khai");
  const locale = params?.locale === "en" ? "en" : "vi";
  const {register: field, handleSubmit, formState: {errors, isSubmitting}} = useForm<RegisterRequest>({
    resolver: zodResolver(registerSchema),
    defaultValues: {locale, audio_sample_consent: false, display_name: "", email: "", password: ""},
  });
  const submit = async (values: RegisterRequest) => {
    try {
      setError("");
      await register({...values, locale});
      router.push("/placement");
    } catch { setError(t("loginFailed")); }
  };
  return (
    <main className="page-shell auth-shell">
      <form className="card" onSubmit={handleSubmit(submit)}>
        <h1 className="text-3xl font-extrabold">{t("signup")}</h1>
        <p className="form-note">{t("demo")}</p>
        <label className="field">{t("email")}<input {...field("email")} type="email" autoComplete="email" />{errors.email && <span className="error">{errors.email.message}</span>}</label>
        <label className="field">{t("name")}<input {...field("display_name")} autoComplete="name" />{errors.display_name && <span className="error">{errors.display_name.message}</span>}</label>
        <label className="field">{t("password")}<input {...field("password")} type="password" autoComplete="new-password" />{errors.password && <span className="error">{errors.password.message}</span>}</label>
        <label className="flex items-start gap-2 text-sm"><input {...field("audio_sample_consent")} type="checkbox" /><span>{t("consent")}</span></label>
        <input type="hidden" {...field("locale")} />
        {error && <p className="error mt-4" role="alert">{error}</p>}
        <button className="primary mt-6" disabled={isSubmitting}>{t("signup")}</button>
      </form>
    </main>
  );
}
