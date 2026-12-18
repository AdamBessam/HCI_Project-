// /kit: the content preview (rendering contract §5). It loads a topic bank from a file on this computer and shows
// its lesson, a check page, the tutor intro and practice in both tutor conditions with the real components.
// Local bitmap assets can also be loaded in-memory via object URLs. Nothing is sent to the server and nothing is
// stored: it is not a study session and logs nothing.

import { useEffect, useMemo, useRef, useState } from "react";
import { getTexts } from "../api";
import type { EventLogger } from "../events";
import type { QuizQuestion, RevealedHint, Texts, TopicReference } from "../types";
import { AssetProvider, domainAssetResolver } from "../visuals/assets";
import { MotionProvider, useMotion } from "../visuals/motion";
import { targetsOf } from "../visuals/highlight";
import type { FocusTarget, LessonStep, Play, Scene } from "../visuals/types";
import Lesson from "./Lesson";
import Questions, { AnsweredMarks, SituationScene } from "./Questions";
import SingleQuestion from "./SingleQuestion";
import Tutor from "./Tutor";
import TutorIntro from "./TutorIntro";
import { StatementText } from "../steps/RichText";

interface BankOption { id?: string; text?: string; visual?: Scene }
interface BankItem { id: string; prompt: string; options: (BankOption | string)[]; correctOptionId?: string; answer?: string; visual?: Scene }
interface BankHint {
  level: number;
  title?: string;
  text: string;
  focus?: FocusTarget[];
  visual?: Scene;
  play?: Play;
  options?: Record<string, unknown>;
}
interface BankExercise {
  id: string; title: string; prompt?: string; statement?: string; visual?: Scene; questions: BankItem[];
  hints: BankHint[] | Record<string, Omit<BankHint, "level">>;
}
interface Bank {
  schemaVersion?: number; id: string; title: string; accent?: string; reference: TopicReference; lesson: LessonStep[];
  forms: Record<string, BankItem[]>; training: BankExercise[];
}

const KNOWN_KINDS = new Set(["pixels", "runs", "gears", "image", "terrain"]);
const FINAL_LEVEL_LABELS: Record<string, string> = {
  "1": "Help me get started",
  "2": "Show me the method",
  "3": "Walk me through a similar example",
  "4": "Show me the solution",
};

const noLogger = { log() {}, flush: async () => {} } as unknown as EventLogger;
const VIEWS = [["lesson", "Lesson"], ["check", "Check page"], ["intro", "Tutor intro"], ["practice", "Practice"], ["checks", "Content checks"]] as const;
type View = (typeof VIEWS)[number][0];

function hintsOf(exercise: BankExercise): BankHint[] {
  const list = Array.isArray(exercise.hints)
    ? exercise.hints
    : Object.entries(exercise.hints).map(([level, hint]) => ({ ...hint, level: Number(level) }));
  return [...list].sort((a, b) => a.level - b.level);
}

function question(item: BankItem): QuizQuestion {
  const options = item.options.map((option, i) =>
    typeof option === "string" ? { id: "ABCD"[i], text: option } : { id: option.id ?? "ABCD"[i], text: option.text ?? "", visual: option.visual },
  );
  return {
    id: item.id, prompt: item.prompt, options: options.map((o) => o.text ?? ""), option_ids: options.map((o) => o.id), visual: item.visual,
    option_visuals: options.some((o) => o.visual) ? options.map((o) => o.visual ?? null) : undefined,
  };
}

function situationLeakIssues(scene: Scene | undefined, label: string): string[] {
  if (!scene) return [];
  const issues: string[] = [];
  if (scene.kind === "image" && scene.frames?.length) {
    issues.push(`${label}: situation image scene must not carry solution frames`);
  }
  if (scene.kind === "terrain" && (scene.tint || scene.shade)) {
    issues.push(`${label}: situation terrain map must not enable tint or hillshade`);
  }
  return issues;
}

/** The contract's checks that can run in the browser. The validator script stays the reference. */
function check(bank: Bank): [boolean, string][] {
  const results: [boolean, string][] = [];
  const known = (scene?: Scene) => !scene || KNOWN_KINDS.has(scene.kind);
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
  const leaks: string[] = [];
  Object.values(bank.forms).flat().forEach((item) => {
    leaks.push(...situationLeakIssues(item.visual, `Item ${item.id}`));
    item.options.forEach((o, i) => typeof o !== "string" && leaks.push(...situationLeakIssues(o.visual, `Item ${item.id} option ${"ABCD"[i]}`)));
  });
  bank.training.forEach((exercise) => {
    leaks.push(...situationLeakIssues(exercise.visual, `Exercise ${exercise.id}`));
  });
  results.push([leaks.length === 0, leaks.length ? leaks.join("; ") : "Situation scenes carry no solution frames or terrain tints"]);

  const magIssues: string[] = [];
  const checkRects = (spec: unknown, label: string) => {
    if (spec === undefined || typeof spec === "boolean") return;
    if (!Array.isArray(spec)) {
      magIssues.push(`${label}: magnify must be a boolean or list of rects`);
      return;
    }
    for (const r of spec) {
      if (!r || typeof r !== "object") {
        magIssues.push(`${label}: invalid magnify rect`);
        continue;
      }
      const { x, y, w, h } = r as Record<string, number>;
      if (
        typeof x !== "number" || typeof y !== "number" || typeof w !== "number" || typeof h !== "number" ||
        x < 0 || y < 0 || w <= 0 || h <= 0 || x + w > 1.0001 || y + h > 1.0001
      ) {
        magIssues.push(`${label}: magnify rect out of [0, 1] bounds`);
      }
    }
  };
  const checkSeqOpts = (scene: Scene | undefined, play: string | undefined, opts: Record<string, unknown> | undefined, label: string) => {
    if (scene?.kind === "image") checkRects(scene.magnify, label);
    if (!opts) return;
    const frames = scene?.kind === "image" ? scene.frames : undefined;
    if ("captions" in opts) {
      const caps = opts.captions;
      if (!Array.isArray(caps) || !caps.every((c) => typeof c === "string" && c.trim().length > 0)) {
        magIssues.push(`${label}: options.captions must be non-empty strings`);
      } else if (play === "sequence" && (!frames || caps.length !== frames.length)) {
        magIssues.push(`${label}: options.captions length must match visual.frames`);
      }
    }
    if ("magnify" in opts) {
      const per = opts.magnify;
      if (play !== "sequence" || !frames || !Array.isArray(per) || per.length !== frames.length) {
        magIssues.push(`${label}: options.magnify length must match visual.frames`);
      } else {
        per.forEach((entry, idx) => checkRects(entry, `${label} frame ${idx + 1}`));
      }
    }
  };
  bank.lesson.forEach((step) => checkSeqOpts(step.visual, step.play, step.options, `Lesson ${step.id}`));
  Object.values(bank.forms).flat().forEach((item) => item.visual?.kind === "image" && checkRects(item.visual.magnify, `Item ${item.id}`));
  bank.training.forEach((ex) => {
    if (ex.visual?.kind === "image") checkRects(ex.visual.magnify, `Exercise ${ex.id}`);
    hintsOf(ex).forEach((h) => checkSeqOpts(h.visual, h.play, h.options, `Exercise ${ex.id} hint ${h.level}`));
  });
  results.push([magIssues.length === 0, magIssues.length ? magIssues.join("; ") : "Magnifier regions and per-frame captions are valid"]);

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
  const [localAssets, setLocalAssets] = useState<Map<string, string>>(() => new Map());
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<View>("lesson");
  const [policy, setPolicy] = useState<"system" | "learner">("system");
  const [form, setForm] = useState("X");
  const [page, setPage] = useState(1);
  const [checkIdx, setCheckIdx] = useState(0);
  const [exercise, setExercise] = useState(0);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const opened = useRef(new Map<string, Set<number>>());
  const { reduced, setReduced } = useMotion();

  useEffect(() => {
    getTexts()
      .then((loaded) => setTexts({
        ...loaded,
        tutor: { ...loaded.tutor, level_labels: { ...loaded.tutor.level_labels, ...FINAL_LEVEL_LABELS } },
      }))
      .catch(() => setError("Could not load the app's texts from the server."));
  }, []);

  useEffect(() => () => {
    localAssets.forEach((url) => URL.revokeObjectURL(url));
  }, [localAssets]);

  async function load(file: File) {
    try {
      const data = JSON.parse(await file.text()) as Bank;
      if (!Array.isArray(data.lesson) || !data.forms || !Array.isArray(data.training)) throw new Error("not a topic bank");
      setBank(data);
      setError(null);
      setAnswers({});
      opened.current.clear();
      setForm(Object.keys(data.forms)[0] ?? "X");
      setPage(1);
      setCheckIdx(0);
      setExercise(0);
      setView("lesson");
    } catch (exc) {
      setError(`${file.name}: ${String(exc)}`);
    }
  }

  function loadAssets(files: FileList | null) {
    if (!files?.length) return;
    setLocalAssets((prev) => {
      const next = new Map(prev);
      for (const file of Array.from(files)) {
        const old = next.get(file.name);
        if (old) URL.revokeObjectURL(old);
        next.set(file.name, URL.createObjectURL(file));
      }
      return next;
    });
  }

  const domain = bank?.id;
  const accent = bank?.accent ?? (bank?.id === "topography" ? "amber" : bank?.id === "image-processing" ? "teal" : undefined);
  const assetResolver = useMemo(() => domainAssetResolver(bank?.id, localAssets), [bank?.id, localAssets]);
  const checks = useMemo(() => (bank ? check(bank) : []), [bank]);
  const items = bank?.forms[form] ?? [];
  const totalPages = Math.max(1, Math.ceil(items.length / 4));
  const shown = items.slice((page - 1) * 4, page * 4);
  const current = bank?.training[exercise];

  return (
    <AssetProvider value={assetResolver}>
      <div className="participant v2 kit" data-domain={domain} data-accent={accent}>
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
                {localAssets.size ? `Assets (${localAssets.size})` : "Load assets…"}
                <input type="file" accept="image/png,image/jpeg,image/webp" multiple onChange={(event) => loadAssets(event.target.files)} />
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
              <p className="lede">Open a topic bank (JSON, rendering contract schema 2 or 3) from this computer, and optionally load local image assets.
                Everything stays in this browser: nothing is sent to the server or stored, and this page is not part of any session.</p>
              <ul className="facts">
                <li>Lesson: every step with animations, shared player controls, linked highlighting and the quick reference.</li>
                <li>Check page: four questions of a form, pictures in situation mode, no tutor.</li>
                <li>Practice: exercises with the tutor in both conditions (Hints in order / Any level), using the bank's hints.</li>
                <li>Supported scene kinds: <code>image</code>, <code>terrain</code>, <code>pixels</code>, <code>runs</code>, <code>gears</code>.</li>
              </ul>
            </section>
          )}
          {bank && texts && view === "lesson" && (
            <Lesson key={bank.id} title={bank.title} domain={domain} part={1} lesson={bank.lesson} reference={bank.reference}
              stepIndex={0} logger={noLogger} transition={{ label: "Start the first check", detail: "In the preview, this button does nothing." }}
              onStart={async () => {}} />
          )}
          {bank && view === "check" && (
            <div className={`work assess${bank.schemaVersion === 3 ? " single" : ""}`}>
              <section className="work-main">
                <header className="work-head">
                  <div>
                    <p className="kicker"><span>First check</span><span>Form {form} · group {page} of {totalPages}</span><span>{shown.length} questions</span></p>
                    <h1>{bank.title}</h1>
                  </div>
                  <div className="kit-controls">
                    {Object.keys(bank.forms).map((name) => (
                      <button key={name} type="button" className={form === name ? "segment on" : "segment"} onClick={() => { setForm(name); setPage(1); setCheckIdx(0); }}>Form {name}</button>
                    ))}
                    {Array.from({ length: totalPages }, (_, i) => i + 1).map((n) => (
                      <button key={n} type="button" className={page === n ? "segment on" : "segment"} onClick={() => { setPage(n); setCheckIdx(0); }}>Group {n}</button>
                    ))}
                  </div>
                </header>
                {bank.schemaVersion === 3 ? (
                  <SingleQuestion
                    questions={shown.map(question)}
                    answers={shown.map((item) => answers[item.id] ?? "")}
                    activeIndex={checkIdx}
                    numberOffset={(page - 1) * 4}
                    totalInAssessment={(bank.forms[form] ?? []).length}
                    disabled={false}
                    onChange={(index, value) => setAnswers((old) => ({ ...old, [shown[index].id]: value }))}
                    onNavigate={(next) => setCheckIdx(next)}
                  />
                ) : (
                  <Questions questions={shown.map(question)} answers={shown.map((item) => answers[item.id] ?? "")} disabled={false}
                    numberOffset={(page - 1) * 4} onChange={(index, value) => setAnswers((old) => ({ ...old, [shown[index].id]: value }))} />
                )}
                <footer className={`work-foot${bank.schemaVersion === 3 ? " sq-foot" : ""}`}>
                  {bank.schemaVersion === 3 ? (
                    <>
                      <div className="sq-foot-left">
                        <button type="button" className="secondary" disabled={checkIdx === 0} onClick={() => setCheckIdx((i) => Math.max(0, i - 1))}>← Previous</button>
                        <span className="work-status">No timer and no saving in the preview.</span>
                      </div>
                      <div className="sq-foot-actions">
                        {checkIdx < shown.length - 1 ? (
                          <button type="button" className="primary" onClick={() => setCheckIdx((i) => Math.min(shown.length - 1, i + 1))}>Next question →</button>
                        ) : (
                          <span className="work-status">End of Group {page}</span>
                        )}
                      </div>
                    </>
                  ) : (
                    <>
                      <AnsweredMarks answers={shown.map((item) => answers[item.id] ?? "")} />
                      <span className="work-status">No timer and no saving in the preview.</span>
                    </>
                  )}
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
                <Tutor key={`${bank.id}-${policy}-${exercise}`} token="" stepIndex={0} answers={[]}
                  tutor={{ mode: policy, revealed: [], cooldown: { available_at_ms: null, remaining_ms: 0 } }}
                  exerciseScene={current.visual} onRevisit={() => {}} texts={texts.tutor} errorText="" disabled={false}
                  reveal={async (level) => {
                    const key = `${current.id}|${policy}`;
                    const levels = opened.current.get(key) ?? new Set<number>();
                    levels.add(level);
                    opened.current.set(key, levels);
                    return hintsOf(current).filter((hint) => levels.has(hint.level)).map((hint): RevealedHint => ({
                      level: hint.level,
                      text: hint.text,
                      visual: hint.visual,
                      focus: hint.focus,
                      play: hint.play,
                      options: hint.options,
                    }));
                  }} />
              </div>
            </>
          )}
          {bank && view === "checks" && (
            <section className="simple-page">
              <p className="kicker"><span>Content checks</span><span>{bank.id}</span></p>
              <h1>What this bank already meets</h1>
              <p className="lede">The checks the browser can run. <code>scripts/validate_content.py --interactive</code> stays the reference before integration.</p>
              <ul className="kit-checks">
                {checks.map(([ok, text], i) => <li key={i} className={ok ? "ok" : "fail"}><span aria-hidden="true">{ok ? "✓" : "✕"}</span> {text}</li>)}
              </ul>
            </section>
          )}
        </main>
      </div>
    </AssetProvider>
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
