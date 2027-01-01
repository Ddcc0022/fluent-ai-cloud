/** Browser speech capture for shadowing. Chrome/Edge only; never sends audio to the core API. */
export type SpeechRecognitionAlternative = { transcript: string; confidence: number };
export type SpeechRecognitionResultLike = { isFinal: boolean; length: number; [index: number]: SpeechRecognitionAlternative };
export interface SpeechRecognitionLike {
  lang: string; continuous: boolean; interimResults: boolean; maxAlternatives: number;
  start(): void; stop(): void; abort(): void;
  onresult: ((event: { resultIndex: number; results: ArrayLike<SpeechRecognitionResultLike> }) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
}
type Ctor = new () => SpeechRecognitionLike;

/** Returns the vendor-prefixed constructor when the browser exposes one, else null. */
export function speechRecognitionCtor(scope: unknown = globalThis): Ctor | null {
  const holder = scope as Record<string, unknown>;
  const ctor = (holder.SpeechRecognition ?? holder.webkitSpeechRecognition) as Ctor | undefined;
  return typeof ctor === "function" ? ctor : null;
}

export function isSpeechCaptureSupported(scope: unknown = globalThis): boolean {
  return speechRecognitionCtor(scope) !== null;
}

/** Collects finalised transcript fragments until stopped; returns the joined text. */
export function createTranscriptSession(recognition: SpeechRecognitionLike) {
  let finalText = "";
  let interim = "";
  let stopped = false;
  recognition.lang = "en-US";
  recognition.continuous = true;
  recognition.interimResults = true;
  recognition.maxAlternatives = 1;
  recognition.onresult = (event) => {
    interim = "";
    for (let i = event.resultIndex; i < event.results.length; i++) {
      const result = event.results[i];
      if (!result) continue;
      const text = result[0]?.transcript ?? "";
      if (result.isFinal) finalText += (finalText ? " " : "") + text.trim();
      else interim += text;
    }
  };
  return {
    start: () => recognition.start(),
    stop: () => { stopped = true; recognition.stop(); },
    abort: () => { stopped = true; recognition.abort(); },
    get text() { return (finalText + (interim ? " " + interim : "")).trim(); },
    get stopped() { return stopped; },
  };
}
