"use client";
import {zodResolver} from "@hookform/resolvers/zod";
import {useTranslations} from "next-intl";
import {useRouter} from "@/i18n/navigation";
import {useState} from "react";
import {useForm} from "react-hook-form";
import {hasConfiguredApi, login} from "@/lib/api";
import {loginSchema} from "@/lib/validation";

export default function Login() {
  const t = useTranslations();
  const router = useRouter();
  const [error, setError] = useState(hasConfiguredApi() ? "" : "API is not deployed yet / API chưa được triển khai");
  const {register, handleSubmit, formState: {isSubmitting}} = useForm<{email: string; password: string}>({
    resolver: zodResolver(loginSchema), defaultValues: {email: "", password: ""},
  });
  const submit = async (values: {email: string; password: string}) => {
    try { await login(values.email, values.password); router.push("/placement"); }
    catch { setError(t("loginFailed")); }
  };
  return (
    <main className="page-shell auth-shell">
      <form className="card" onSubmit={handleSubmit(submit)}>
        <h1 className="text-3xl font-extrabold">{t("login")}</h1>
        <p className="form-note">{t("demo")}</p>
        <label className="field">{t("email")}<input {...register("email")} type="email" autoComplete="email" /></label>
        <label className="field">{t("password")}<input {...register("password")} type="password" autoComplete="current-password" /></label>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="primary mt-6" disabled={isSubmitting}>{t("login")}</button>
      </form>
    </main>
  );
}
