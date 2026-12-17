// /kit: the content preview (rendering contract §5). It loads a topic bank from a file on this computer and shows
// its lesson, a check page, the tutor intro and practice in both tutor conditions with the real components.
// Nothing is sent to the server and nothing is stored: the file never leaves the browser, so no bank or answer key
// is ever bundled with the app. It is not a study session and logs nothing.

import { useEffect, useMemo, useRef, useState } from "react";
import { getTexts } from "../api";
import type { EventLogger } from "../events";
import type { QuizQuestion, RevealedHint, Texts, TopicReference } from "../types";
import { MotionProvider, useMotion } from "../visuals/motion";
import { targetsOf } from "../visuals/highlight";
import type { LessonStep, Scene } from "../visuals/types";
import Lesson from "./Lesson";
import Questions, { AnsweredMarks, SituationScene } from "./Questions";
import Tutor from "./Tutor";
import TutorIntro from "./TutorIntro";
import { StatementText } from "../steps/RichText";

interface BankOption { id: string; text: string; visual?: Scene }
interface BankItem { id: string; prompt: string; options: (BankOption | string)[]; correctOptionId?: string; answer?: string; visual?: Scene }
interface BankHint { level: number; title?: string; text: string; focus?: (number | string)[]; visual?: Scene }
interface BankExercise {
  id: string; title: string; prompt?: string; statement?: string; visual?: Scene; questions: BankItem[];
  hints: BankHint[] | Record<string, Omit<BankHint, "level">>;
}
interface Bank {
  schemaVersion?: number; id: string; title: string; accent?: string; reference: TopicReference; lesson: LessonStep[];
  forms: Record<string, BankItem[]>; training: BankExercise[];
}

const noLogger = { log() {}, flush: async () => {} } as unknown as EventLogger;
const VIEWS = [["lesson", "Lesson"], ["check", "Check page"], ["intro", "Tutor intro"], ["practice", "Practice"], ["checks", "Content checks"]] as const;
type View = (typeof VIEWS)[number][0];

function hintsOf(exercise: BankExercise): BankHint[] {
  const list = Array.isArray(exercise.hints)
    ? exercise.hints
    : Object.entries(exercise.hints).map(([level, hint]) => ({ ...hint, level: Number(level) }));
  return [...list].sort((a, b) => a.level - b.level);
}

/** Gears and pixels take one-based numbers ("w:2" and "c:3" mean 2 and 3); other kinds' targets wait for their renderer. */
function numericFocus(focus?: (number | string)[]): number[] | undefined {
  const numbers = (focus ?? []).map((f) => (typeof f === "number" ? f : Number(/^(?:w|c):(\d+)$/.exec(f)?.[1] ?? NaN)));
  return numbers.length && numbers.every(Number.isInteger) ? numbers : undefined;
}

function question(item: BankItem): QuizQuestion {
  const options = item.options.map((option, i) => (typeof option === "string" ? { id: "ABCD"[i], text: option } : option));
  return {
    id: item.id, prompt: item.prompt, options: options.map((o) => o.text ?? ""), option_ids: options.map((o) => o.id), visual: item.visual,
    option_visuals: options.some((o) => o.visual) ? options.map((o) => o.visual ?? null) : undefined,
  };
}

/** The contract's checks that can run in the browser. The validator script stays the reference. */
function check(bank: Bank): [boolean, string][] {
  const results: [boolean, string][] = [];
  const known = (scene?: Scene) => !scene || ["pixels", "runs", "gears"].includes(scene.kind);
  const ids = bank.lesson.map((step) => step.id);
  results.push([bank.lesson.length >= 1 && bank.lesson.length <= 12, `Lesson has ${bank.lesson.length} steps (1 to 12)`]);
  results.push([new Set(ids).size === ids.length && ids.every(Boolean), "Lesson step ids are present and unique"]);
  for (const [form, items] of Object.entries(bank.forms)) {
    results.push([items.length === 8, `Form ${form} has ${items.length} questions (8)`]);
    results.push([items.every((item) => item.options.length === 4), `Form ${form}: every question has 4 options`]);
    results.push([items.every((item) => item.correctOptionId ?? item.answer), `Form ${form}: every question has an answer key`]);
  }
  results.push([bank.training.length === 2, `${bank.training.length} practice exercises (2)`]);
  bank.training.forEach((exercise, i) => {
    const hints = hintsOf(exercise);
    results.push([hints.map((h) => h.level).join() === "1,2,3,4", `Exercise ${i + 1} has hint levels ${hints.map((h) => h.level).join(", ")} (1 to 4)`]);
    results.push([!!hints.find((h) => h.level === 3)?.visual, `Exercise ${i + 1}: level 3 has its own example picture`]);
  });
  for (const step of bank.lesson) {
    const links = [...step.text.matchAll(/\[\[([^\]|]+)/g)].map((m) => m[1].trim());
    if (!links.length) continue;
    if (!known(step.visual)) {
      results.push([true, `Step ${step.id}: links to ${links.join(", ")} (kind ${step.visual!.kind}, checked by its validator)`]);
      continue;
    }
    const targets = new Set(targetsOf(step.visual).map((t) => t.id));
    const missing = links.filter((link) => !targets.has(link));
    results.push([missing.length === 0, `Step ${step.id}: ${missing.length ? `unknown link targets ${missing.join(", ")}` : `${links.length} links resolve`}`]);
  }
  const kinds = new Set<string>();
  const visit = (scene?: Scene) => scene && kinds.add(scene.kind);
  bank.lesson.forEach((step) => visit(step.visual));
  Object.values(bank.forms).flat().forEach((item) => visit(item.visual));
  Object.values(bank.forms).flat().forEach((item) => item.options.forEach((o) => typeof o !== "string" && visit(o.visual)));
  bank.training.forEach((exercise) => {
    visit(exercise.visual);
    exercise.questions.forEach((item) => { visit(item.visual); item.options.forEach((o) => typeof o !== "string" && visit(o.visual)); });
    hintsOf(exercise).forEach((h) => visit(h.visual));
  });
  for (const kind of kinds) {
    results.push([known({ kind } as Scene), known({ kind } as Scene) ? `Scene kind ${kind} has a renderer` : `Scene kind ${kind} has no renderer in this build yet (placeholder shown)`]);
  }
  return results;
}

export default function KitApp() {
  return <MotionProvider><Kit /></MotionProvider>;
}

function Kit() {
  const [texts, setTexts] = useState<Texts | null>(null);
  const [bank, setBank] = useState<Bank | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<View>("lesson");
  const [policy, setPolicy] = useState<"system" | "learner">("system");
  const [form, setForm] = useState("X");
  const [page, setPage] = useState(1);
  const [exercise, setExercise] = useState(0);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  // Opened levels per "exercise|condition", as the server would keep them. Cleared with each new bank.
  const opened = useRef(new Map<string, Set<number>>());
  const { reduced, setReduced } = useMotion();

  useEffect(() => {
    getTexts().then(setTexts).catch(() => setError("Could not load the app's texts from the server."));
  }, []);

  async function load(file: File) {
    try {
      const data = JSON.parse(await file.text()) as Bank;
      if (!Array.isArray(data.lesson) || !data.forms || !Array.isArray(data.training)) throw new Error("not a topic bank");
      setBank(data);
      setError(null);
      setAnswers({});
      opened.current.clear();
      setForm(Object.keys(data.forms)[0] ?? "X");
    } catch (exc) {
      setError(`${file.name}: ${String(exc)}`);
    }
  }

  const domain = bank?.accent === "amber" ? "transmissions" : bank?.accent === "teal" ? "compression" : bank?.id;
  const checks = useMemo(() => (bank ? check(bank) : []), [bank]);
  const items = bank?.forms[form] ?? [];
  const shown = items.slice((page - 1) * 4, page * 4);
  const current = bank?.training[exercise];

  return (
    <div className="participant v2 kit" data-domain={domain}>
      <header className="site-header">
        <div className="site-header-inner">
          <p className="site-header-where">
            <span className="site-header-meta"><span className="site-header-part">Content preview</span><span className="site-header-step">not a study session · nothing is saved</span></span>
            <span className="site-header-topic">{bank?.title ?? "No bank loaded"}</span>
          </p>
          {bank && (
            <nav className="kit-views" aria-label="Preview views">
              {VIEWS.map(([id, label]) => (
                <button key={id} type="button" className={view === id ? "segment on" : "segment"} aria-pressed={view === id}
                  onClick={() => setView(id)}>{label}</button>
              ))}
            </nav>
          )}
          <div className="session-tools">
            <label className="switch inline">
              <input type="checkbox" checked={reduced} onChange={(event) => setReduced(event.target.checked)} />
              <span>Reduce motion</span>
            </label>
            <label className="tool-button file">
              Open a bank file…
              <input type="file" accept="application/json,.json" onChange={(event) => event.target.files?.[0] && void load(event.target.files[0])} />
            </label>
          </div>
        </div>
      </header>
      <main className="app kit-main">
        {error && <p className="banner" role="alert">{error}</p>}
        {!bank && (
          <section className="simple-page">
            <p className="kicker"><span>Content preview</span></p>
            <h1>See a topic in the real interface</h1>
            <p className="lede">Open a topic bank (JSON, rendering contract schema 2 or 3) from this computer. The file stays in this browser.
              Nothing is sent to the server or stored, and this page is not part of any session.</p>
            <ul className="facts">
              <li>Lesson: the steps with their animations and linked highlighting, as a participant sees them.</li>
              <li>Check page: four questions of a form, pictures in situation mode, no tutor.</li>
              <li>Practice: an exercise with the tutor, in either condition. The hints come from the file.</li>
              <li>Pictures of a kind this build can't draw yet show their data instead.</li>
            </ul>
          </section>
        )}
        {bank && texts && view === "lesson" && (
          <Lesson key={bank.id} title={bank.title} domain={domain} part={1} lesson={bank.lesson} reference={bank.reference}
            stepIndex={0} logger={noLogger} transition={{ label: "Start the first check", detail: "In the preview, this button does nothing." }}
            onStart={async () => {}} />
        )}
        {bank && view === "check" && (
          <div className="work assess">
            <section className="work-main">
              <header className="work-head">
                <div>
                  <p className="kicker"><span>First check</span><span>Form {form} · page {page} of 2</span><span>4 questions</span></p>
                  <h1>{bank.title}</h1>
                </div>
                <div className="kit-controls">
                  {Object.keys(bank.forms).map((name) => (
                    <button key={name} type="button" className={form === name ? "segment on" : "segment"} onClick={() => setForm(name)}>Form {name}</button>
                  ))}
                  {[1, 2].map((n) => (
                    <button key={n} type="button" className={page === n ? "segment on" : "segment"} onClick={() => setPage(n)}>Page {n}</button>
                  ))}
                </div>
              </header>
              <Questions questions={shown.map(question)} answers={shown.map((item) => answers[item.id] ?? "")} disabled={false}
                numberOffset={(page - 1) * 4} onChange={(index, value) => setAnswers((old) => ({ ...old, [shown[index].id]: value }))} />
              <footer className="work-foot">
                <AnsweredMarks answers={shown.map((item) => answers[item.id] ?? "")} />
                <span className="work-status">No timer and no saving in the preview.</span>
              </footer>
            </section>
          </div>
        )}
        {bank && texts && view === "intro" && (
          <>
            <PolicyToggle policy={policy} onChange={setPolicy} />
            <TutorIntro key={policy} mode={policy} part={1} policy={texts.version_intro[policy]} texts={texts.tutor}
              transition={{ label: "Start practice 1", detail: "In the preview, this button does nothing." }} onContinue={async () => {}} />
          </>
        )}
        {bank && texts && view === "practice" && current && (
          <>
            <div className="kit-controls bar">
              <PolicyToggle policy={policy} onChange={setPolicy} />
              {bank.training.map((ex, i) => (
                <button key={ex.id} type="button" className={exercise === i ? "segment on" : "segment"} onClick={() => setExercise(i)}>Exercise {i + 1}</button>
              ))}
            </div>
            <div className="work practice">
              <section className="work-main problem">
                <header className="work-head">
                  <div>
                    <p className="kicker"><span>Practice</span><span>Exercise {exercise + 1} of {bank.training.length}</span></p>
                    <h1>{current.title}</h1>
                  </div>
                </header>
                <div className="exercise-stem">
                  {(current.statement ?? current.prompt) && <StatementText text={current.statement ?? current.prompt!} />}
                  {current.visual && <SituationScene scene={current.visual} />}
                </div>
                <Questions questions={current.questions.map(question)} answers={current.questions.map((item) => answers[item.id] ?? "")}
                  disabled={false} onChange={(index, value) => setAnswers((old) => ({ ...old, [current.questions[index].id]: value }))} />
              </section>
              <Tutor key={`${policy}-${exercise}`} token="" stepIndex={0} answers={[]}
                tutor={{ mode: policy, revealed: [], cooldown: { available_at_ms: null, remaining_ms: 0 } }}
                exerciseScene={current.visual} onRevisit={() => {}} texts={texts.tutor} errorText="" disabled={false}
                reveal={async (level) => {
                  // The Tutor only offers levels the condition allows (in order: the next one; freely: any), so
                  // a request opens exactly that level, as on the server.
                  const key = `${current.id}|${policy}`;
                  const levels = opened.current.get(key) ?? new Set<number>();
                  levels.add(level);
                  opened.current.set(key, levels);
                  return hintsOf(current).filter((hint) => levels.has(hint.level)).map((hint): RevealedHint => ({
                    level: hint.level, text: hint.text, visual: hint.visual,
                    focus: numericFocus(hint.focus),
                  }));
                }} />
            </div>
          </>
        )}
        {bank && view === "checks" && (
          <section className="simple-page">
            <p className="kicker"><span>Content checks</span><span>{bank.id}</span></p>
            <h1>What this bank already meets</h1>
            <p className="lede">The checks the browser can run. <code>scripts/validate_content.py</code> stays the reference before integration.</p>
            <ul className="kit-checks">
              {checks.map(([ok, text], i) => <li key={i} className={ok ? "ok" : "fail"}><span aria-hidden="true">{ok ? "✓" : "✕"}</span> {text}</li>)}
            </ul>
          </section>
        )}
      </main>
    </div>
  );
}

function PolicyToggle({ policy, onChange }: { policy: "system" | "learner"; onChange: (policy: "system" | "learner") => void }) {
  return (
    <div className="segmented" role="radiogroup" aria-label="Tutor condition">
      <button type="button" role="radio" aria-checked={policy === "system"} className={policy === "system" ? "segment on" : "segment"}
        onClick={() => onChange("system")}>Hints in order</button>
      <button type="button" role="radio" aria-checked={policy === "learner"} className={policy === "learner" ? "segment on" : "segment"}
        onClick={() => onChange("learner")}>Any level</button>
    </div>
  );
}
