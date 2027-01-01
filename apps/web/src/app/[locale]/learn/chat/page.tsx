"use client";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import { StoreBadge, StoreButton } from "@/components/ui/primitives";
import {
  sendChatTurn, type ChatEngineInfo, type ChatOutcome,
} from "@/lib/chat-api";
import {
  CHAT_CEFR_LEVELS, CHAT_HISTORY_LIMIT,
  type ChatCefr, type ChatMessage,
} from "@/lib/chat-schemas";

const TOPICS = [
  { key: "chatTopicPresetDaily", value: "daily life" },
  { key: "chatTopicPresetTravel", value: "travel" },
  { key: "chatTopicPresetInterview", value: "job interview" },
] as const;

let nextMessageId = 0;
function messageId() {
  nextMessageId += 1;
  return `msg-${Date.now()}-${nextMessageId}`;
}

export default function ChatPage() {
  const t = useTranslations();
  const [cefr, setCefr] = useState<ChatCefr>("B1");
  const [topic, setTopic] = useState("");
  const [input, setInput] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [engine, setEngine] = useState<ChatEngineInfo | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const logRef = useRef<HTMLOListElement>(null);

  useEffect(() => {
    logRef.current?.scrollTo?.({ top: logRef.current.scrollHeight });
  }, [messages, busy]);

  const errorText = (state: ChatOutcome["state"]) =>
    state === "missing" ? t("chatMissingApi")
      : state === "signed-out" ? t("chatSignedOut")
      : state === "unavailable" ? t("chatUnavailable")
      : t("chatError");

  async function send(event?: FormEvent) {
    event?.preventDefault();
    const text = input.trim();
    if (!text || busy || text.length > 4000) return;
    const history = messages.filter((message) => message.content.trim().length > 0).map(({ role, content }) => ({ role, content })).slice(-CHAT_HISTORY_LIMIT);
    const userMessage: ChatMessage = { id: messageId(), role: "user", content: text };
    const assistantId = messageId();
    setMessages([...messages, userMessage, { id: assistantId, role: "assistant", content: "" }]);
    setInput("");
    setBusy(true);
    setError("");

    const outcome = await sendChatTurn(
      { message: text, history, cefr, topic },
      {
        onDelta: (partial) => setMessages((prev) => prev.map((message) => message.id === assistantId ? { ...message, content: partial } : message)),
        onEngine: (info) => setEngine(info),
      },
    );
    setBusy(false);
    if (outcome.state !== "ready") {
      // Remove the empty placeholder so no invented assistant answer is left behind.
      setMessages((prev) => prev.filter((message) => message.id !== assistantId));
      setError(errorText(outcome.state));
      return;
    }
    setEngine({ engine: outcome.engine, available_llm: outcome.available_llm, fallback: outcome.fallback });
    setMessages((prev) => prev.map((message) => message.id === assistantId
      ? { ...message, content: outcome.reply, engine: outcome.engine, available_llm: outcome.available_llm, fallback: outcome.fallback }
      : message));
  }

  function resetConversation() {
    if (busy) return;
    setMessages([]);
    setEngine(null);
    setError("");
  }

  return <main className="page-shell learn-page chat-page">
    <div className="learn-breadcrumb"><Link href="/learn/listening">← {t("studioNav")}</Link><span>/</span><span>{t("chatTitle")}</span></div>
    <header className="learn-hero chat-hero">
      <div>
        <p className="eyebrow"><span className="eyebrow-dot" aria-hidden="true" />{t("chatEyebrow")}</p>
        <h1>{t("chatTitle")}<br /><em>{t("chatAccent")}</em></h1>
        <p>{t("chatLead")}</p>
      </div>
      <div className="learn-hero-art" aria-hidden="true"><span>Chat</span><i /><i /><i /><i /></div>
    </header>

    <section className="plus-panel chat-panel" aria-label={t("chatTitle")}>
      <div className="chat-toolbar">
        <div className="chat-settings">
          <label className="chat-field" htmlFor="chat-cefr">
            <span>{t("chatLevel")}</span>
            <select id="chat-cefr" value={cefr} disabled={busy} onChange={(event) => setCefr(event.target.value as ChatCefr)}>
              {CHAT_CEFR_LEVELS.map((level) => <option key={level} value={level}>{level}</option>)}
            </select>
          </label>
          <label className="chat-field chat-topic-field" htmlFor="chat-topic">
            <span>{t("chatTopic")}</span>
            <input id="chat-topic" value={topic} maxLength={120} disabled={busy} placeholder={t("chatTopicPlaceholder")} onChange={(event) => setTopic(event.target.value)} />
          </label>
        </div>
        <div className="chat-presets" aria-label={t("chatTopic")}>
          {TOPICS.map((item) => <button key={item.value} type="button" className="tutor-tab" disabled={busy} aria-pressed={topic === item.value} onClick={() => setTopic(item.value)}>{t(item.key)}</button>)}
        </div>
      </div>

      <div className="chat-status" role="status" aria-live="polite">
        <StoreBadge tone={engine?.available_llm ? "mint" : "sun"}>{t("chatEngine")}: {engine?.engine ?? t("chatEnginePending")}</StoreBadge>
        <span className="chat-availability">{t("chatAvailableLlmLabel")}: <strong>{engine ? (engine.available_llm ? "true" : "false") : "—"}</strong></span>
        {engine && <span className="chat-availability">{engine.available_llm ? t("chatAvailableLlm") : t("chatNoLlm")}</span>}
        {engine?.fallback && <StoreBadge tone="coral">{t("chatFallbackBadge")}</StoreBadge>}
      </div>
      {engine?.fallback && <p className="plus-note" role="note">{t("chatFallbackNote")}</p>}

      <ol ref={logRef} className="chat-log" aria-label={t("chatHistory")} aria-live="polite">
        {messages.length === 0 && <li className="chat-empty">
          <span aria-hidden="true">✦</span>
          <strong>{t("chatEmptyTitle")}</strong>
          <p>{t("chatEmptyCopy")}</p>
        </li>}
        {messages.map((message) => <li key={message.id} className={`chat-message chat-message-${message.role}`}>
          <div className="chat-message-meta">
            <strong>{message.role === "user" ? t("chatYou") : t("chatAssistant")}</strong>
            {message.role === "assistant" && busy && message.content === "" && <span>{t("chatSending")}</span>}
          </div>
          <p className="chat-bubble">{message.content || (busy ? "…" : "")}</p>
          {message.role === "assistant" && message.engine && <small>
            {t("chatEngine")}: {message.engine} · {t("chatAvailableLlmLabel")}: {message.available_llm ? "true" : "false"}
          </small>}
        </li>)}
      </ol>

      {error && <p className="error" role="alert">{error}</p>}

      <form className="chat-composer" onSubmit={(event) => void send(event)}>
        <label className="chat-sr-only" htmlFor="chat-input">{t("chatInputLabel")}</label>
        <textarea id="chat-input" rows={3} maxLength={4000} disabled={busy} value={input}
          placeholder={t("chatInputPlaceholder")}
          onChange={(event) => setInput(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); void send(); }
          }} />
        <div className="chat-composer-foot">
          <span className="chat-counter">{input.length}/4000 {t("chatCharacterCount")}</span>
          <div className="chat-composer-actions">
            <StoreButton type="button" variant="secondary" disabled={busy || (messages.length === 0 && !engine)} onClick={resetConversation}>{t("chatClear")}</StoreButton>
            <StoreButton type="submit" disabled={busy || !input.trim()}>{busy ? t("chatSending") : t("chatSend")}</StoreButton>
          </div>
        </div>
      </form>
      <p className="plus-note">{t("chatNote")}</p>
    </section>
  </main>;
}
