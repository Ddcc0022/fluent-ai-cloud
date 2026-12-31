"use client";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { z } from "zod";
import { AuthShell } from "@/components/auth-shell";
import { ServiceNotice, StoreButton, StoreMeter, StoreStep } from "@/components/ui/primitives";
import { Link } from "@/i18n/navigation";
import { authorizedFetch, hasConfiguredApi } from "@/lib/api";

const questionSchema = z.object({
  question: z.object({ id: z.string(), level: z.string(), prompt: z.string(), choices: z.array(z.string()) }),
  position: z.number(), total: z.number(),
});
const resultSchema = z.object({ cefr_level: z.string(), correct: z.number(), total: z.number(), demo_only: z.boolean() });
type Question = z.infer<typeof questionSchema>;
type Result = z.infer<typeof resultSchema>;
type State = "loading" | "sign-in" | "error" | "question" | "result";

export default function Placement() {
  const t = useTranslations();
  const [configured] = useState(hasConfiguredApi);
  const [state, setState] = useState<State>("sign-in");
  const [question, setQuestion] = useState<Question | null>(null);
  const [choice, setChoice] = useState(0);
  const [result, setResult] = useState<Result | null>(null);
  const [saving, setSaving] = useState(false);
  async function load() {
    if (!configured) { setState("sign-in"); return; }
    setState("loading");
    try {
      const response = await authorizedFetch("/api/v1/placement/current");
      if (response.status === 401 || response.status === 403) { setState("sign-in"); return; }
      if (!response.ok) throw new Error("loading");
      const next = questionSchema.parse(await response.json());
      setQuestion(next);
      setChoice(0);
      setState("question");
    } catch { setState(hasConfiguredApi() ? "error" : "sign-in"); }
  }
  useEffect(() => { if (configured) void load(); }, [configured]); // eslint-disable-line react-hooks/exhaustive-deps
  function answer() {
    if (!configured) { setState("sign-in"); return; }
    if (!question || saving || choice < 0 || choice >= question.question.choices.length) return;
    const selected = question;
    const chosen = choice;
    const submit = selected.position >= selected.total;
    void (async () => {
      setSaving(true);
      try {
        const response = await authorizedFetch("/api/v1/placement/answers", {
          method: "PATCH", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ question_id: selected.question.id, choice: chosen, submit }),
        });
        if (response.status === 401 || response.status === 403) { setState("sign-in"); return; }
        if (!response.ok) throw new Error("saving");
        const data: unknown = await response.json();
        if (submit) { setResult(resultSchema.parse(data)); setState("result"); }
        else await load();
      } catch { setState("error"); }
      finally { setSaving(false); }
    })();
  }

  const signIn = <Link className="secondary" href="/login">{t("placementSignIn")}</Link>;
  return (
    <AuthShell studio eyebrow={t("placementSample")} title={t("placementTitle")} description={t("placementLead")}>
      {state === "loading" && <div className="placement-state"><span className="loading-spinner" aria-hidden="true" /><h2>{t("placementLoading")}</h2><p>{t("placementCloud")}</p></div>}
      {state === "sign-in" && <div className="placement-state">
        {configured
          ? <ServiceNotice eyebrow={t("placementSample")} title={t("needLogin")}>{t("placementCloud")}</ServiceNotice>
          : <ServiceNotice eyebrow={t("preview")} title={t("unavailableTitle")}>{t("unavailableLead")}</ServiceNotice>}
        <div className="actions">{configured ? signIn : <StoreButton variant="secondary" disabled>{t("placementSignIn")}</StoreButton>}</div>
      </div>}
      {state === "error" && <div className="placement-state">
        <ServiceNotice eyebrow={t("placementSample")} title={t("requestFailed")}>{t("placementCloud")}</ServiceNotice>
        <StoreButton onClick={load}>{t("placement")}</StoreButton>
      </div>}
      {state === "question" && question && <>
        <StoreStep current={question.position} total={question.total} label={t("placementProgress")} />
        <div className="placement-question-meta"><span className="placement-level">{question.question.level}</span><span>{t("placementSample")}</span></div>
        <h2 className="placement-question">{question.question.prompt}</h2>
        <fieldset className="placement-options">
          <legend className="sr-only">{t("choose")}</legend>
          {question.question.choices.map((option, index) => (
            <label key={`${question.question.id}-${index}`} data-selected={choice === index || undefined}>
              <input type="radio" name="answer" checked={choice === index} onChange={() => setChoice(index)} />
              <span className="option-letter" aria-hidden="true">{String.fromCharCode(65 + index)}</span>
              <span>{option}</span>
            </label>
          ))}
        </fieldset>
        <div className="placement-actions">
          <span>{question.position} / {question.total}</span>
          <StoreButton disabled={saving || choice < 0 || choice >= question.question.choices.length} onClick={answer}>
            {question.position >= question.total ? t("submit") : t("next")}<span aria-hidden="true">→</span>
          </StoreButton>
        </div>
      </>}
      {state === "result" && result && <div className="placement-result">
        <p className="auth-card-eyebrow">{t("result")}</p><h2>{t("resultTitle")}</h2>
        <div className="result-level" aria-label={result.cefr_level}>{result.cefr_level}</div>
        <p>{t("resultLead")} · {result.correct} / {result.total}</p>
        <StoreMeter value={result.correct} maximum={result.total} tone="sun" label={`${t("result")} ${result.correct}/${result.total}`} />
        <ServiceNotice eyebrow={t("placementSample")} title={t("result")}>{t("resultDemo")}</ServiceNotice>
        <Link className="primary" href="/">{t("resultContinue")}<span aria-hidden="true">→</span></Link>
      </div>}
    </AuthShell>
  );
}
