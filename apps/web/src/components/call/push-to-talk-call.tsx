"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import { useTranslations } from "next-intl";
import { StoreBadge, StoreButton } from "@/components/ui/primitives";
import { callDialogue, recognizeSpeech, type CallCefr } from "@/lib/call-speech-api";

type CallState = "idle" | "listening" | "thinking" | "speaking";
type Turn = { role: "user" | "ai"; text: string; availableLlm?: boolean; engine?: string };

const CEFR_LEVELS: CallCefr[] = ["A1", "A2", "B1", "B2", "C1", "C2"];
const MIN_RECORDING_MS = 3_000;
const MAX_RECORDING_MS = 10_000;

function bestMimeType(): string | undefined {
  if (typeof MediaRecorder === "undefined") return undefined;
  return ["audio/webm;codecs=opus", "audio/webm", "audio/ogg"].find((type) => MediaRecorder.isTypeSupported(type));
}

function newWords(turns: Turn[]): string[] {
  const seen = new Set<string>();
  const words: string[] = [];
  for (const turn of turns.filter((item) => item.role === "user")) {
    const tokens = turn.text.toLowerCase().match(/[a-z]{4,}(?:'[a-z]+)?/g) ?? [];
    for (const token of tokens) {
      if (token.length >= 4 && !seen.has(token)) { seen.add(token); words.push(token); }
    }
  }
  return words.slice(0, 12);
}

export function PushToTalkCall() {
  const t = useTranslations();
  const [status, setStatus] = useState<CallState>("idle");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [cefr, setCefr] = useState<CallCefr>("B1");
  const [topic, setTopic] = useState("");
  const [muted, setMuted] = useState(false);
  const [engineAsr, setEngineAsr] = useState("none");
  const [engineTts, setEngineTts] = useState("none");
  const [now, setNow] = useState(() => Date.now());
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [ended, setEnded] = useState(false);
  const [summary, setSummary] = useState<{ words: string[]; score: number | null; userOnlyWords?: boolean } | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const startedAtRef = useRef(0);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const mountedRef = useRef(true);

  const supported = useMemo(() => typeof window !== "undefined" && Boolean(navigator.mediaDevices?.getUserMedia) && typeof MediaRecorder !== "undefined", []);
  const listeningSupported = typeof speechSynthesis !== "undefined" && typeof window !== "undefined" && "SpeechSynthesisUtterance" in window;
  const statusLabel = status === "listening" ? t("callListening") : status === "thinking" ? t("callThinking") : status === "speaking" ? t("callSpeaking") : t("callIdle");
  const recordingSeconds = status === "listening" ? Math.max(0, Math.floor((now - startedAtRef.current) / 1000)) : 0;

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      if (timerRef.current) clearTimeout(timerRef.current);
      recorderRef.current?.stop();
      streamRef.current?.getTracks().forEach((track) => track.stop());
      if (typeof speechSynthesis !== "undefined") speechSynthesis.cancel();
    };
  }, []);

  function stopStream() {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
  }

  function speak(text: string) {
    if (muted || !listeningSupported || typeof speechSynthesis === "undefined") {
      setEngineTts("none");
      if (!listeningSupported) setNotice(t("callTtsUnavailable"));
      return;
    }
    speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = "en-US";
    utterance.rate = 0.95;
    utterance.onstart = () => { if (mountedRef.current) setStatus("speaking"); };
    utterance.onend = () => { if (mountedRef.current) setStatus("idle"); };
    utterance.onerror = () => { if (mountedRef.current) setStatus("idle"); };
    setEngineTts("browser-tts");
    speechSynthesis.speak(utterance);
  }

  async function sendBlob(blob: Blob) {
    const mime = blob.type || "audio/webm";
    const extension = mime.includes("ogg") ? "ogg" : mime.includes("wav") ? "wav" : "webm";
    setStatus("thinking"); setError(""); setNotice("");
    const recognized = await recognizeSpeech(blob, `call-audio.${extension}`);
    if (!mountedRef.current) return;
    if (recognized.state !== "ready" || !recognized.data) {
      setStatus("idle");
      setError(recognized.state === "signed-out" ? t("needLogin") : recognized.state === "unavailable" ? t("callSpeechUnavailable") : t("callError"));
      return;
    }
    const speech = recognized.data;
    setEngineAsr(speech.engine || "none");
    const transcript = speech.transcript?.trim() ?? "";
    if (!speech.available || !transcript) {
      setStatus("idle");
      setNotice(t("callSpeechUnavailable"));
      if (speech.code === "audio_consent_required") setNotice(`${speech.message ?? t("callSpeechUnavailable")} — ${t("callConsentHint")}`);
      return;
    }

    setTurns((current) => [...current, { role: "user", text: transcript }]);
    const dialogue = await callDialogue({ turn: turns.length, cefr, topic: topic.trim(), goal: topic.trim() });
    if (!mountedRef.current) return;
    if (dialogue.state !== "ready" || !dialogue.data) {
      setStatus("idle");
      setError(dialogue.state === "signed-out" ? t("needLogin") : t("tutorError"));
      return;
    }
    const aiTurn = dialogue.data;
    setTurns((current) => [...current, { role: "ai", text: aiTurn.reply, availableLlm: aiTurn.available_llm, engine: aiTurn.engine }]);
    setTurns((current) => current.slice(-40));
    speak(aiTurn.reply);
    setStatus("idle");
  }

  async function startRecording() {
    if (!supported || status !== "idle") return;
    setError(""); setNotice(""); setEnded(false); setSummary(null);
    if (typeof speechSynthesis !== "undefined") speechSynthesis.cancel();
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!mountedRef.current) { stream.getTracks().forEach((track) => track.stop()); return; }
      const mimeType = bestMimeType();
      const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      streamRef.current = stream;
      recorderRef.current = recorder;
      chunksRef.current = [];
      recorder.ondataavailable = (event) => { if (event.data.size > 0) chunksRef.current.push(event.data); };
      recorder.onstop = () => {
        if (timerRef.current) clearTimeout(timerRef.current);
        const duration = Date.now() - startedAtRef.current;
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType || "audio/webm" });
        chunksRef.current = [];
        stream.getTracks().forEach((track) => track.stop());
        streamRef.current = null;
        recorderRef.current = null;
        if (duration < MIN_RECORDING_MS || blob.size < 1) { setStatus("idle"); setError(t("callTooShort")); return; }
        void sendBlob(blob);
      };
      recorderRef.current.start();
      startedAtRef.current = Date.now();
      setNow(startedAtRef.current);
      setStatus("listening");
      const tick = setInterval(() => { if (mountedRef.current) setNow(Date.now()); }, 200);
      const previousOnStop = recorder.onstop;
      const clearTick = () => clearInterval(tick);
      recorder.onstop = () => { clearTick(); if (previousOnStop) previousOnStop.call(recorder, new Event("stop")); };
      timerRef.current = setTimeout(() => {
        if (recorderRef.current?.state === "recording" && Date.now() - startedAtRef.current >= MAX_RECORDING_MS) recorderRef.current.stop();
      }, MAX_RECORDING_MS);
    } catch {
      stopStream();
      setStatus("idle");
      setError(t("callMicError"));
    }
  }

  function stopRecording() {
    if (recorderRef.current?.state === "recording") recorderRef.current.stop();
  }

  function toggleMute() {
    const next = !muted;
    setMuted(next);
    if (next && typeof speechSynthesis !== "undefined") speechSynthesis.cancel();
    if (next) setStatus("idle");
  }

  async function endCall() {
    if (recorderRef.current?.state === "recording") recorderRef.current.stop();
    if (typeof speechSynthesis !== "undefined") speechSynthesis.cancel();
    setEnded(true); setStatus("idle");
    const userTurns = turns.filter((item) => item.role === "user").length;
    const words = newWords(turns);
    setSummary({ words, score: userTurns > 0 ? Math.min(100, userTurns * 20) : null });
    if (userTurns > 0 && listeningSupported) {
      // Feedback is optional and server-backed; a missing result is shown, never invented.
      setNotice(t("callSummaryScoreMethod"));
    }
  }

  return <section className="plus-panel call-push">
    <div className="plus-panel-head"><div><p className="learn-section-label">03 / {t("callPush")}</p><h2>{t("callPush")}</h2></div><StoreBadge tone={status === "idle" ? "mint" : "sun"}>{statusLabel}</StoreBadge></div>
    <p className="plus-note">{t("callConsentHint")}</p>
    <div className="call-settings">
      <div className="call-setting"><label htmlFor="call-cefr">{t("callCefr")}</label><select id="call-cefr" value={cefr} onChange={(event) => setCefr(event.target.value as CallCefr)}>{CEFR_LEVELS.map((level) => <option key={level} value={level}>{level}</option>)}</select></div>
      <div className="call-setting"><label htmlFor="call-topic">{t("callTopic")}</label><input id="call-topic" value={topic} onChange={(event) => setTopic(event.target.value)} placeholder={t("callTopicPlaceholder")} maxLength={120} /></div>
    </div>
    {status === "listening" && <div className="call-waveform" aria-label={`${t("callListening")} ${recordingSeconds}s / 10s`}>{Array.from({ length: 12 }, (_, index) => <i key={index} style={{ height: `${20 + ((index * 17 + recordingSeconds * 13) % 60)}%` }} />)}<span>{recordingSeconds}s / 10s</span></div>}
    <div className="call-actions">
      <StoreButton disabled={!supported || status === "thinking" || (status === "listening" ? false : ended)} onClick={() => (status === "listening" ? stopRecording() : void startRecording())}>{status === "listening" ? t("callStop") : t("callMic")}</StoreButton>
      <StoreButton variant="secondary" onClick={toggleMute}>{muted ? t("callUnmute") : t("callMute")}</StoreButton>
      <StoreButton variant="secondary" disabled={turns.length === 0 && status === "idle"} onClick={() => void endCall()}>{t("callEnd")}</StoreButton>
    </div>
    {!supported && <p className="error" role="alert">{t("callMicUnsupported")}</p>}
    {error && <p className="error" role="alert">{error}</p>}
    {notice && <p className="plus-note" role="status">{notice}</p>}
    <div className="call-transcript" aria-label={t("callTranscripts")}>
      {turns.length === 0 && <p className="plus-note">{t("callNoTranscript")}</p>}
      {turns.length > 0 && <table><thead><tr><th>{t("callTranscripts")}</th></tr></thead><tbody>
        {turns.map((turn, index) => <tr key={index} className={`call-turn call-turn-${turn.role}`}><th scope="row">{turn.role === "user" ? "User" : "AI"}</th><td>{turn.text}<small> {turn.engine ? `${t("callEngine")}: ${turn.engine}` : ""}{turn.availableLlm === false ? " · available_llm=false" : ""}</small></td></tr>)}
      </tbody></table>}
    </div>
    <div className="call-engines"><span>{t("callAsrEngine")}: {engineAsr}</span><span>{t("callTtsEngine")}: {engineTts}</span></div>
    {(ended || summary) && <section className="call-summary" aria-label={t("callSummary")}>
      <h3>{t("callSummary")}</h3>
      {summary && summary.words.length > 0 && <p><strong>{t("callSummaryVocab")}:</strong> {summary.words.join(", ")}</p>}
      {summary && summary.score !== null ? <p><strong>{t("callSummaryScore")}:</strong> {summary.score} · {t("callSummaryScoreMethod")}</p> : <p>{t("callSummaryEmpty")}</p>}
    </section>}
  </section>;
}
