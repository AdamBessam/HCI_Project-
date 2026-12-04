// Version 1 (answer_first) training steps: a free chat with the AI tutor (GPT-4o mini, SPEC §6.2).
// The server adds the problem and the participant's current blanks to every message, streams the reply,
// enforces the question limit (no counter is shown, on purpose) and logs every exchange.
// The chat starts empty for each problem. The timer keeps running while the tutor answers; when the
// problem ends, this component disappears and cancels a reply that is still coming.
// Look (SPEC §3.2): message bubbles, Markdown and code in the replies, a typing indicator, Send disabled while
// waiting, a text box that grows with the message; Enter sends, Shift+Enter makes a new line.

import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { HttpError, streamChat } from "../api";
import { Icon } from "../icons";
import type { ChatMessage, ChatState, TutorTexts } from "../types";
import { Markdown } from "./RichText";

const MAX_LENGTH = 1000; // characters per message (the server checks it too)
const MAX_INPUT_HEIGHT_PX = 160; // the text box grows up to about 6 lines, then scrolls

interface Props {
  token: string;
  stepIndex: number;
  chat: ChatState; // this problem's chat so far (restored after a refresh)
  texts: TutorTexts;
  getAnswers: () => string[]; // the participant's current blanks, sent with each message
  disabled: boolean; // true once the problem is being submitted
}

export default function ChatPanel({ token, stepIndex, chat, texts, getAnswers, disabled }: Props) {
  const [messages, setMessages] = useState<ChatMessage[]>(chat.messages);
  const [draft, setDraft] = useState("");
  const [waiting, setWaiting] = useState(false); // from Send until the reply is complete
  const [failed, setFailed] = useState(false);
  const [limitReached, setLimitReached] = useState(chat.limit_reached);
  const controller = useRef<AbortController | null>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  // Leaving the problem (Submit or timer) cancels a reply that is still coming.
  useEffect(() => () => controller.current?.abort(), []);

  // Keep the newest message in view.
  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight });
  }, [messages, waiting]);

  // The text box grows with the message.
  useEffect(() => {
    const input = inputRef.current;
    if (!input) return;
    input.style.height = "auto";
    input.style.height = `${Math.min(input.scrollHeight + 2, MAX_INPUT_HEIGHT_PX)}px`;
  }, [draft]);

  function appendToReply(piece: string) {
    setMessages((old) => {
      const last = old[old.length - 1];
      return [...old.slice(0, -1), { ...last, text: last.text + piece }];
    });
  }

  async function send(event?: FormEvent) {
    event?.preventDefault();
    const text = draft.trim();
    if (!text || waiting || disabled || limitReached) return;
    setDraft("");
    setFailed(false);
    setWaiting(true);
    setMessages((old) => [...old, { role: "user", text }, { role: "assistant", text: "" }]);
    const abort = new AbortController();
    controller.current = abort;

    try {
      await streamChat(
        token,
        { step_index: stepIndex, message: text, answers: getAnswers() },
        (chatEvent) => {
          if (chatEvent.type === "delta") appendToReply(chatEvent.text);
          else if (chatEvent.type === "done") setLimitReached(chatEvent.limit_reached);
          else if (chatEvent.type === "error") setFailed(true);
          else if (chatEvent.type === "limit") {
            setLimitReached(true);
            setMessages((old) => old.slice(0, -2)); // this message was not sent
          }
        },
        abort.signal,
      );
    } catch (error) {
      if (abort.signal.aborted) return; // the problem is over
      // 409: the problem was just submitted (e.g. by the timer); the next screen is coming.
      if (!(error instanceof HttpError && error.status === 409)) setFailed(true);
    }
    if (abort.signal.aborted) return;
    setWaiting(false);
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault(); // Enter sends, Shift+Enter makes a new line
      void send();
    }
  }

  const visible = messages.filter((message) => message.role === "user" || message.text !== "");

  return (
    <aside className="card tutor chat" aria-label={texts.title} data-area="chat">
      <h2 className="tutor-title">{texts.title}</h2>
      <div className="chat-messages" ref={listRef} aria-live="polite">
        {visible.length === 0 && <p className="empty-state">{texts.empty.answer_first}</p>}
        {visible.map((message, i) => (
          <div key={i} className={`chat-message ${message.role}`}>
            <p className="chat-author">{message.role === "user" ? texts.chat.you : texts.title}</p>
            <div className="bubble">
              {message.role === "user" ? <p className="chat-text">{message.text}</p> : <Markdown text={message.text} />}
            </div>
          </div>
        ))}
        {waiting && (
          <p className="chat-typing">
            <span className="typing-dots" aria-hidden="true">
              <span />
              <span />
              <span />
            </span>
            {texts.chat.typing}
          </p>
        )}
      </div>
      {failed && (
        <p className="tutor-error" role="alert">
          <Icon name="alert" size={16} /> {texts.chat.unavailable}
        </p>
      )}
      {limitReached && <p className="chat-limit">{texts.chat.limit_reached}</p>}
      <form className="chat-form" onSubmit={send}>
        <textarea
          ref={inputRef}
          value={draft}
          maxLength={MAX_LENGTH}
          rows={2}
          placeholder={texts.chat.placeholder}
          aria-label={texts.chat.placeholder}
          disabled={limitReached || disabled}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={onKeyDown}
        />
        <button type="submit" className="primary" disabled={waiting || disabled || limitReached || draft.trim() === ""}>
          {texts.chat.send_button}
        </button>
      </form>
    </aside>
  );
}
