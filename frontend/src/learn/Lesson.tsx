// The untimed lesson that opens each part (reference_intro), and the same lesson inside the reference drawer.
//
// Each step has a short caption and, usually, a scene that explains by moving: Step and Replay work on the same
// input, and reduced motion shows the result first with stills on demand. Nothing waits for an animation.
// What is recorded (analysis contract): lesson_motion per animated step at confirmation, lesson_replay per explicit
// replay. Automatic play, restores and re-renders are not actions.

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import type { EventLogger } from "../events";
import { Spinner } from "../icons";
import type { TopicReference } from "../types";
import { useMotion } from "../visuals/motion";
import SceneView from "../visuals/Scene";
import type { LessonStep, MotionRecord } from "../visuals/types";
import { StatementText } from "../steps/RichText";
import type { Transition } from "../steps/Journey";

interface CardProps {
  step: LessonStep;
  index: number;
  count: number;
  context: "lesson" | "reference";
  autoPlay: boolean;
  startAtEnd?: boolean;
  onPlayedThrough?: () => void;
  onSkip?: () => void;
  onReplay: () => void;
}

export function LessonCard({ step, index, count, context, autoPlay, startAtEnd, onPlayedThrough, onSkip, onReplay }: CardProps) {
  return (
    <article className="lesson-card" aria-labelledby={`lesson-${context}-${step.id}`}>
      <p className="lesson-count">Step {index + 1} of {count}</p>
      <h2 id={`lesson-${context}-${step.id}`}>{step.title}</h2>
      <p className="lesson-text">{step.text}</p>
      {step.visual && (
        <div className="stage">
          <SceneView key={step.id} scene={step.visual} mode="explain" play={step.play} flip={step.flip} variant={step.variant}
            inset={step.inset} autoPlay={autoPlay} startAtEnd={startAtEnd} size={context === "lesson" ? "large" : "medium"}
            onPlayedThrough={onPlayedThrough} onSkip={onSkip} onReplay={onReplay} />
        </div>
      )}
    </article>
  );
}

export function QuickReference({ reference }: { reference: TopicReference }) {
  return (
    <div className="quick-reference">
      {reference.sections.map((section, i) => (
        <section key={section.title} className="reference-item">
          <span className="reference-index" aria-hidden="true">{i + 1}</span>
          <div>
            <h3>{section.title}</h3>
            <StatementText text={section.body} />
          </div>
        </section>
      ))}
    </div>
  );
}

interface LessonProps {
  title: string;
  domain?: string;
  part: number;
  lesson: LessonStep[];
  reference: TopicReference;
  stepIndex: number;
  logger: EventLogger;
  transition: Transition;
  onStart: (lessonMotion: Record<string, MotionRecord>) => Promise<void>;
}

/** reference_intro: the lesson steps one at a time, then the quick reference and the start of the first check. */
export default function Lesson({ title, domain, part, lesson, reference, stepIndex, logger, transition, onStart }: LessonProps) {
  const { reduced } = useMotion();
  const pages = lesson.length + 1; // the steps, then the quick reference
  const [page, setPage] = useState(0);
  const [visited, setVisited] = useState(() => new Set([0]));
  const [busy, setBusy] = useState(false);
  const motion = useRef<Record<string, MotionRecord>>({});
  const heading = useRef<HTMLDivElement>(null);
  const current = page < lesson.length ? lesson[page] : null;

  // A step that animates is "static" under reduced motion, unless it already played through.
  useEffect(() => {
    if (current?.play && reduced && motion.current[current.id] !== "played") motion.current[current.id] = "static";
  }, [current, reduced]);

  const leave = useCallback(() => {
    if (current?.play && !motion.current[current.id]) motion.current[current.id] = "skipped";
  }, [current]);

  function go(next: number) {
    leave();
    setPage(next);
    setVisited((old) => new Set(old).add(next));
  }

  useLayoutEffect(() => {
    heading.current?.focus({ preventScroll: true });
  }, [page]);

  return (
    <section className="lesson" data-domain={domain}>
      <header className="lesson-head">
        <p className="kicker"><span>Part {part}</span><span>Lesson</span><span>Untimed</span></p>
        <h1>{title}</h1>
        <p className="lede">{lesson.length} short steps and a quick reference. Take your time: nothing is timed until you start the first check.</p>
      </header>
      <div className="lesson-layout">
        <nav className="lesson-nav" aria-label="Lesson steps">
          <ol>
            {lesson.map((step, i) => (
              <li key={step.id}>
                <button type="button" aria-current={page === i ? "step" : undefined}
                  className={visited.has(i) ? "seen" : undefined} onClick={() => go(i)}>
                  <span className="nav-index" aria-hidden="true">{i + 1}</span>{step.title}
                </button>
              </li>
            ))}
            <li>
              <button type="button" aria-current={page === lesson.length ? "step" : undefined}
                className={`summary${visited.has(lesson.length) ? " seen" : ""}`} onClick={() => go(lesson.length)}>
                <span className="nav-index" aria-hidden="true">✓</span>Quick reference
              </button>
            </li>
          </ol>
        </nav>
        <div className="lesson-main" ref={heading} tabIndex={-1} aria-live="polite">
          {current ? (
            <LessonCard key={current.id} step={current} index={page} count={lesson.length} context="lesson"
              autoPlay={!reduced}
              onPlayedThrough={() => {
                motion.current[current.id] = "played";
              }}
              onSkip={() => {
                if (motion.current[current.id] !== "played" && !reduced) motion.current[current.id] = "skipped";
              }}
              onReplay={() => {
                logger.log("lesson_replay", stepIndex, { step: current.id, context: "lesson" });
                void logger.flush();
              }} />
          ) : (
            <article className="lesson-card summary">
              <p className="lesson-count">Quick reference</p>
              <h2>{reference.title}</h2>
              <p className="lesson-text">This stays one click away under <strong>Reference</strong> at the top, on every page of this part, including both checks.</p>
              <QuickReference reference={reference} />
              <div className="ready">
                <div>
                  <h3>Ready for the first check?</h3>
                  <p>Eight questions on your own, on two pages of four. Each page has two minutes. Nobody expects you to know everything yet.</p>
                </div>
                <button type="button" className="primary large" disabled={busy} aria-busy={busy} aria-describedby="lesson-next"
                  onClick={() => {
                    setBusy(true);
                    void onStart({ ...motion.current });
                  }}>
                  {busy && <Spinner />}{transition.label}
                </button>
                <p id="lesson-next" className="transition-detail">{transition.detail}</p>
              </div>
            </article>
          )}
          <footer className="lesson-footer">
            <button type="button" className="secondary" disabled={page === 0} onClick={() => go(page - 1)}>Back</button>
            <span className="lesson-dots" aria-hidden="true">
              {Array.from({ length: pages }, (_, i) => <span key={i} className={i === page ? "on" : visited.has(i) ? "seen" : undefined} />)}
            </span>
            {page < lesson.length && (
              <button type="button" className="primary" onClick={() => go(page + 1)}>
                {page === lesson.length - 1 ? "Quick reference" : "Next step"}
              </button>
            )}
          </footer>
        </div>
      </div>
    </section>
  );
}
