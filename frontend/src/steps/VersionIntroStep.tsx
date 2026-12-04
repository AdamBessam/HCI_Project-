// The screen before each part (SPEC §3.2): what kind of help this part has (texts.json version_intro), a small
// static picture of the AI Tutor panel in this part, and Start. The three pictures have the same size and style and
// never name the version; they only show how the panel is used. The picture is decorative (the text says the same),
// so screen readers skip it.

import { useState } from "react";
import type { TutorTexts, Version } from "../types";
import { FormActions } from "./form";

interface Props {
  version: Version;
  text: string;
  tutorTexts: TutorTexts;
  button: string;
  onContinue: () => Promise<void>;
}

export default function VersionIntroStep({ version, text, tutorTexts, button, onContinue }: Props) {
  const [busy, setBusy] = useState(false);
  return (
    <section className="card narrow intro">
      <p className="lead">{text}</p>
      <figure className="illustration">
        <figcaption>{tutorTexts.illustration}</figcaption>
        <div className="mini-panel" aria-hidden="true">
          <p className="mini-title">{tutorTexts.title}</p>
          {version === "system" && <SystemPicture texts={tutorTexts} />}
          {version === "learner" && <LearnerPicture texts={tutorTexts} />}
          {version === "answer_first" && <ChatPicture texts={tutorTexts} />}
        </div>
      </figure>
      <FormActions
        buttonLabel={button}
        busy={busy}
        warning={null}
        onClick={() => {
          setBusy(true);
          void onContinue();
        }}
      />
    </section>
  );
}

/** A hint card: filled (shown) or dashed (not shown yet). */
function MiniCard({ level, texts, filled, newest = false }: { level: number; texts: TutorTexts; filled: boolean; newest?: boolean }) {
  const className = `mini-card${filled ? "" : " ghost"}${newest ? " newest" : ""}`;
  return (
    <div className={className}>
      <span className="mini-card-title">
        {texts.level.replace("{n}", String(level))} · {texts.level_labels[level]}
      </span>
      {filled && (
        <>
          <span className="mini-line" />
          <span className="mini-line short" />
        </>
      )}
    </div>
  );
}

/** system: one button; each click shows the next level, in order. */
function SystemPicture({ texts }: { texts: TutorTexts }) {
  return (
    <>
      <div className="mini-button primary">{texts.ask_button}</div>
      <MiniCard level={1} texts={texts} filled />
      <MiniCard level={2} texts={texts} filled newest />
      <MiniCard level={3} texts={texts} filled={false} />
      <MiniCard level={4} texts={texts} filled={false} />
    </>
  );
}

/** learner: the four levels; any one can be opened. */
function LearnerPicture({ texts }: { texts: TutorTexts }) {
  return (
    <>
      {[1, 2, 3, 4].map((level) => (
        <div key={level} className={level === 3 ? "mini-button shown" : "mini-button"}>
          {level} · {texts.level_labels[level]}
          {level === 3 && ` ✓ ${texts.shown}`}
        </div>
      ))}
      <MiniCard level={3} texts={texts} filled newest />
    </>
  );
}

/** answer_first: a chat. */
function ChatPicture({ texts }: { texts: TutorTexts }) {
  return (
    <>
      <div className="mini-bubble user">
        <span className="mini-line short" />
      </div>
      <div className="mini-bubble assistant">
        <span className="mini-line" />
        <span className="mini-line" />
        <span className="mini-line short" />
      </div>
      <div className="mini-bubble user">
        <span className="mini-line short" />
      </div>
      <div className="mini-input">{texts.chat.placeholder}</div>
    </>
  );
}
