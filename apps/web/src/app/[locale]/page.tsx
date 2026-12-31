import {getTranslations} from "next-intl/server";
import {Link} from "@/i18n/navigation";

export default async function Home({ params }: { params: Promise<{locale: string}> }) {
  const { locale } = await params;
  const t = await getTranslations({ locale });
  const skills = ["listen", "speak", "read", "write"] as const;
  return (
    <main className="mx-auto max-w-5xl px-5 py-12">
      <div className="card" style={{padding: "clamp(26px, 6vw, 64px)"}}>
        <p className="mb-4 inline-block rounded-full px-3 py-1 text-sm font-bold" style={{background: "#dff4ef", color: "var(--brand)"}}>
          {t("status")}
        </p>
        <h1 className="max-w-2xl text-4xl font-extrabold leading-tight md:text-6xl">{t("welcome")}</h1>
        <p className="mt-5 max-w-xl text-lg" style={{color: "var(--muted)"}}>{t("subtitle")}</p>
        <div className="mt-8 flex flex-wrap gap-3">
          <Link className="primary" href="/register">{t("signup")}</Link>
          <Link className="secondary" href="/placement">{t("placement")}</Link>
        </div>
        <div className="mt-12 grid gap-4 sm:grid-cols-4">
          {skills.map((skill, index) => (
            <div key={skill} className="rounded-2xl p-4" style={{background: "#f0f7f6"}}>
              <span style={{color: "var(--brand)"}}>0{index + 1}</span>
              <h2 className="mt-2 font-bold">{t(skill)}</h2>
              <p className="mt-2 text-sm" style={{color: "var(--muted)"}}>A1 — C2</p>
            </div>
          ))}
        </div>
      </div>
    </main>
  );
}
