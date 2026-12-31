import { getTranslations } from "next-intl/server";
import { Link } from "@/i18n/navigation";

const skills = ["listen", "speak", "read", "write"] as const;
const skillTones = ["mint", "coral", "sky", "lilac"];
const levels = [
  { code: "A1", note: "foundation" },
  { code: "A2", note: "foundation" },
  { code: "B1", note: "growth" },
  { code: "B2", note: "growth" },
  { code: "C1", note: "mastery" },
  { code: "C2", note: "mastery" },
] as const;

function SkillPicture({ skill }: { skill: (typeof skills)[number] }) {
  if (skill === "listen") return <svg viewBox="0 0 76 76" fill="none" aria-hidden="true"><rect x="10" y="12" width="54" height="49" rx="15" fill="#fff" /><path d="M29 37c0-6 4-10 9-10s9 4 9 10v10c0 4-3 7-7 7h-3" stroke="currentColor" strokeWidth="3.3" strokeLinecap="round" /><path d="M29 37h6m10 0h-6m-8 9h12" stroke="currentColor" strokeWidth="2.7" strokeLinecap="round" /></svg>;
  if (skill === "speak") return <svg viewBox="0 0 76 76" fill="none" aria-hidden="true"><path d="M17 22a10 10 0 0 1 10-10h22a10 10 0 0 1 10 10v18a10 10 0 0 1-10 10H38l-12 9v-9a10 10 0 0 1-9-9V22Z" fill="#fff" /><path d="M32 35V29m10 10V23m-10 0v2" stroke="currentColor" strokeWidth="3.4" strokeLinecap="round" /></svg>;
  if (skill === "read") return <svg viewBox="0 0 76 76" fill="none" aria-hidden="true"><path d="M11 17c10-2 18 0 27 6 9-6 17-8 27-6v43c-10-2-18 0-27 6-9-6-17-8-27-6V17Z" fill="#fff" /><path d="M38 23v43M20 30c5-.5 9 .5 12 2m-12 7c5-.5 9 .5 12 2m12-9c3-1.5 7-2.5 12-2m-12 11c3-1.5 7-2.5 12-2" stroke="currentColor" strokeWidth="2.7" strokeLinecap="round" /></svg>;
  return <svg viewBox="0 0 76 76" fill="none" aria-hidden="true"><path d="m45 13 17 16L34 58 15 61l4-20 26-28Z" fill="#fff" /><path d="m38 21 15 15m-26 6 8 7M15 61l9-10" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" /></svg>;
}

export default async function Home({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const t = await getTranslations({ locale });
  return (
    <main className="page-shell home-shell">
      <section className="hero" aria-labelledby="hero-heading">
        <div className="hero-copy-column">
          <p className="eyebrow"><span className="eyebrow-dot" aria-hidden="true" />{t("status")}</p>
          <h1 id="hero-heading" className="hero-title">{t("heroTitle")}<br /><em>{t("heroAccent")}</em></h1>
          <p className="hero-copy">{t("heroLead")}</p>
          <div className="actions">
            <Link className="primary" href="/register">{t("heroStart")}<span aria-hidden="true">↗</span></Link>
            <Link className="secondary hero-secondary" href="/placement">{t("heroPlacement")}</Link>
          </div>
          <div className="hero-proof">
            <span><svg viewBox="0 0 16 16" aria-hidden="true"><path d="m3.2 8.2 3 3 6.5-6.5" /></svg>{t("secure")}</span>
            <span><svg viewBox="0 0 16 16" aria-hidden="true"><path d="m3.2 8.2 3 3 6.5-6.5" /></svg>{t("browser")}</span>
          </div>
        </div>
        <div className="hero-art" aria-hidden="true">
          <div className="art-spark art-spark-one">✦</div>
          <div className="art-spark art-spark-two">✦</div>
          <div className="art-panel art-panel-note">
            <span className="art-panel-icon"><svg viewBox="0 0 24 24" fill="none"><path d="M5 11v2m4-6v10m6-8v6m4-4v2" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" /></svg></span>
            <div><strong>03</strong><span>{t("listen")}</span></div>
          </div>
          <div className="art-panel art-panel-class">
            <div className="art-panel-top"><span>{t("goal")}</span><span>01 / 04</span></div>
            <div className="art-class-content">
              <span className="art-class-icon"><svg viewBox="0 0 36 36" fill="none"><path d="M8 22c0-7 4-11 10-11s10 4 10 11v5" stroke="currentColor" strokeWidth="3" strokeLinecap="round" /><path d="M15 21v6m6-6v6" stroke="currentColor" strokeWidth="3" strokeLinecap="round" /></svg></span>
              <div><strong>Speak<br />with feeling.</strong><span className="art-level-tag">B1 <i /></span></div>
            </div>
            <div className="art-wave"><span /><span /><span /><span /><span /><span /><span /><span /><span /><span /><span /><span /></div>
          </div>
          <div className="art-panel art-panel-word">
            <span className="art-word-icon">Aa</span>
            <div><strong>Curiosity</strong><span>/ˌkjʊəriˈɒsəti/ · {t("read")}</span></div>
            <span className="art-word-star">✦</span>
          </div>
          <div className="art-panel art-panel-score">
            <span className="art-score-ring"><strong>82</strong></span>
            <div><span>{t("speak")}</span><strong>Well on your way</strong></div>
          </div>
        </div>
      </section>

      <section className="home-section skills-section" aria-labelledby="skills-heading">
        <div className="section-heading">
          <div><p className="eyebrow">{t("sectionEyebrow")}</p><h2 id="skills-heading">{t("sectionTitle")}</h2></div>
          <p>{t("sectionLead")}</p>
        </div>
        <div className="skill-grid">
          {skills.map((skill, index) => (
            <article key={skill} className={`skill skill-${skillTones[index]}`}>
              <div className="skill-top"><span className="skill-number">0{index + 1}</span><span className="skill-art"><SkillPicture skill={skill} /></span></div>
              <h3>{t(skill)}</h3>
              <p>{t(`${skill}Desc` as `${typeof skill}Desc`)}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="home-section levels-section" aria-labelledby="levels-heading">
        <div className="levels-intro">
          <p className="eyebrow">{t("levelsEyebrow")}</p>
          <h2 id="levels-heading">{t("levelsTitle")}</h2>
          <p>{t("levelsLead")}</p>
        </div>
        <div className="roadmap">
          {levels.map((level, index) => (
            <div className="level" key={level.code} data-step={index + 1}>
              <div className="level-marker" aria-hidden="true"><span /></div>
              <strong>{level.code}</strong>
              <span>{t(level.note)}</span>
            </div>
          ))}
        </div>
      </section>

      <section className="cloud-panel" aria-labelledby="cloud-heading">
        <div>
          <p className="cloud-eyebrow">{t("cloudEyebrow")}</p>
          <h2 id="cloud-heading">{t("cloudTitle")}</h2>
          <p>{t("cloudLead")}</p>
        </div>
        <ul className="cloud-list">
          <li><span>01</span>{t("cloudPointOne")}</li>
          <li><span>02</span>{t("cloudPointTwo")}</li>
          <li><span>03</span>{t("cloudPointThree")}</li>
        </ul>
        <div className="cloud-orb" aria-hidden="true"><span>0<small>MB</small></span></div>
      </section>

      <footer className="home-footer">
        <div><strong>fluent<span>.</span></strong><p>{t("footerLead")}</p></div>
        <p>{t("footerNote")}</p>
      </footer>
    </main>
  );
}
