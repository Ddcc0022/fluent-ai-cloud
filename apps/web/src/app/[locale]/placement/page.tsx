"use client";
import {useTranslations} from "next-intl";
import {useEffect, useState} from "react";
import {z} from "zod";
import {authorizedFetch} from "@/lib/api";

const questionSchema = z.object({
  question: z.object({id: z.string(), level: z.string(), prompt: z.string(), choices: z.array(z.string())}),
  position: z.number(), total: z.number(),
});
const resultSchema = z.object({cefr_level: z.string(), correct: z.number(), total: z.number(), demo_only: z.boolean()});
type Question = z.infer<typeof questionSchema>;
type Result = z.infer<typeof resultSchema>;

export default function Placement() {
  const t = useTranslations();
  const [question, setQuestion] = useState<Question | null>(null);
  const [choice, setChoice] = useState(0);
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState("");
  async function load() {
    try {
      const response = await authorizedFetch("/api/v1/placement/current");
      if (!response.ok) throw new Error("loading");
      setQuestion(questionSchema.parse(await response.json()));
    } catch { setError(t("needLogin")); }
  }
  useEffect(() => { void load(); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  async function answer(submit: boolean) {
    if (!question) return;
    try {
      const response = await authorizedFetch("/api/v1/placement/answers", {
        method: "PATCH", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({question_id: question.question.id, choice, submit}),
      });
      if (!response.ok) throw new Error("saving");
      const data: unknown = await response.json();
      if (submit) setResult(resultSchema.parse(data));
      else { setChoice(0); await load(); }
    } catch { setError(t("loginFailed")); }
  }
  if (error) return <main className="page-shell auth-shell"><p role="alert" className="error">{error}</p></main>;
  if (result) return <main className="page-shell auth-shell"><section className="card"><h1 className="text-3xl font-extrabold">{t("result")}</h1><p className="mt-5 text-5xl font-black" style={{color:"var(--brand)"}}>{result.cefr_level}</p><p className="mt-2">{result.correct} / {result.total}</p><p className="mt-5 text-sm muted">{t("demo")}</p></section></main>;
  if (!question) return <main className="page-shell auth-shell"><p className="muted">{t("ready")}</p></main>;
  return (
    <main className="page-shell auth-shell">
      <section className="card">
        <p>{question.position} / {question.total} · {question.question.level}</p>
        <div className="my-4 h-2 rounded-full bg-slate-100"><div className="h-2 rounded-full" style={{background:"var(--brand)",width:`${100 * question.position / question.total}%`}} /></div>
        <h1 className="my-6 text-2xl font-bold">{question.question.prompt}</h1>
        <fieldset className="grid gap-3">
          <legend className="sr-only">{t("choose")}</legend>
          {question.question.choices.map((option, index) =>
            <label key={option} className="flex gap-3 rounded-xl border p-3"><input type="radio" name="answer" checked={choice === index} onChange={() => setChoice(index)} />{option}</label>
          )}
        </fieldset>
        <div className="mt-6 flex gap-3">
          <button className="secondary" onClick={() => void answer(false)}>{t("next")}</button>
          <button className="primary" onClick={() => void answer(true)}>{t("submit")}</button>
        </div>
      </section>
    </main>
  );
}
