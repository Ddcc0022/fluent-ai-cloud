import { getTranslations } from "next-intl/server";
import { Link } from "@/i18n/navigation";

export default async function Home({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const t = await getTranslations({ locale });
  const skills = ["listen", "speak", "read", "write"] as const;
  const levels = [
    ["A1", "A2", "B1", "B2", "C1", "C2"],
  ];
  return (
    <main className="page-shell">
      <section className="card hero" aria-labelledby="hero-heading">
        <div>
          <p className="eyebrow">{t("status")}</p>
          <h1 id="hero-heading" className="hero-title">{t("welcome")}</h1>
          <p className="hero-copy">{t("subtitle")}</p>
          <div className="actions">
            <Link className="primary" href="/register">{t("signup")}</Link>
            <Link className="secondary" href="/placement">{t("placement")}</Link>
          </div>
        </div>
        <div className="hero-art" aria-label={t("demo")}>
          <div className="art-card">
            <div className="art-top"><span>{t("placement")}</span><span>C1</span></div>
            <div className="art-level">CEFR</div>
            <div className="art-line" />
            <div className="art-line short" />
          </div>
        </div>
      </section>

      <div className="section-heading">
        <div><p className="eyebrow">{t("demo")}</p><h2>{t("welcome")}</h2></div>
      </div>
      <section className="skill-grid" aria-label="Four English skills">
        {skills.map((skill, index) => (
          <article key={skill} className="skill">
            <span className="skill-number">0{index + 1}</span>
            <h2>{t(skill)}</h2>
            <p>A1–C2 · {t("status")}</p>
          </article>
        ))}
      </section>
      <div className="section-heading">
        <div><h2>{t("placement")}</h2><p>{t("demo")}</p></div>
      </div>
      <section className="roadmap" aria-label="CEFR levels">
        {levels[0]?.map((level, index) => (
          <div className="level" key={level}>
            <strong>{level}</strong>
            <span>{index === 0 ? "Foundation" : index === 5 ? "Mastery" : "Growth"}</span>
          </div>
        ))}
      </section>
    </main>
  );
}
