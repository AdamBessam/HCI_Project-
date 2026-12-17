// The topic reference on every page of a part, assessments included (protocol: same placement and content in both
// conditions). A side panel that leaves the questions in view; the page clock keeps running while it is open.
// Opening and closing are logged as before (reference_opened / reference_closed).

import { useEffect, useRef, useState } from "react";
import type { EventLogger } from "../events";
import type { TopicReference } from "../types";
import type { LessonStep } from "../visuals/types";
import { LessonCard, QuickReference } from "./Lesson";

interface Props {
  open: boolean;
  onClose: () => void;
  reference: TopicReference;
  lesson?: LessonStep[];
  domain?: string;
  stepIndex: number;
  logger: EventLogger;
}

export default function ReferenceDrawer({ open, onClose, reference, lesson, domain, stepIndex, logger }: Props) {
  const [tab, setTab] = useState<"reference" | "lesson">("reference");
  const panel = useRef<HTMLElement>(null);
  const opener = useRef<Element | null>(null);

  const wasOpen = useRef(false);
  useEffect(() => {
    if (open === wasOpen.current) return;
    wasOpen.current = open;
    logger.log(open ? "reference_opened" : "reference_closed", stepIndex, {});
    void logger.flush();
    if (open) {
      opener.current = document.activeElement;
      panel.current?.focus({ preventScroll: true });
    } else if (opener.current instanceof HTMLElement) {
      opener.current.focus({ preventScroll: true });
    }
  }, [open, logger, stepIndex]);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  return (
    <aside id="reference-drawer" ref={panel} tabIndex={-1} className={`reference-drawer${open ? " open" : ""}`}
      aria-label={reference.title} hidden={!open} data-domain={domain}>
      <header className="drawer-head">
        <div>
          <p className="kicker">Reference · the timer keeps running</p>
          <h2>{reference.title}</h2>
        </div>
        <button type="button" className="icon-button" onClick={onClose} aria-label="Close the reference">
          <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2"
            strokeLinecap="round"><path d="M6 6l12 12M18 6 6 18" /></svg>
        </button>
      </header>
      {lesson && lesson.length > 0 && (
        <div className="segmented drawer-tabs" role="tablist" aria-label="Reference views">
          <button type="button" role="tab" aria-selected={tab === "reference"} className={tab === "reference" ? "segment on" : "segment"}
            onClick={() => setTab("reference")}>Quick reference</button>
          <button type="button" role="tab" aria-selected={tab === "lesson"} className={tab === "lesson" ? "segment on" : "segment"}
            onClick={() => setTab("lesson")}>Lesson steps</button>
        </div>
      )}
      <div className="drawer-body reference-content" role="region" aria-label={tab === "lesson" ? "Lesson steps" : reference.title}
        tabIndex={0}>
        {open && (tab === "reference" || !lesson?.length) && <QuickReference reference={reference} />}
        {open && tab === "lesson" && lesson?.map((step, i) => (
          <LessonCard key={step.id} step={step} index={i} count={lesson.length} context="reference" autoPlay={false} startAtEnd
            onReplay={() => {
              logger.log("lesson_replay", stepIndex, { step: step.id, context: "reference" });
              void logger.flush();
            }} />
        ))}
      </div>
    </aside>
  );
}
