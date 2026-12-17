// Shapes of the JSON exchanged with the backend (see backend/sessions.py build_state).
import type { FocusTarget, LessonStep, Play, Scene } from "./visuals/types";

export type StepType =
  | "consent"
  | "background"
  | "reference_intro"
  | "explanations"
  | "tutorial"
  | "pre_test"
  | "version_intro"
  | "training"
  | "prediction"
  | "post_test"
  | "questionnaire"
  | "break"
  | "debrief"
  | "done";

export type Version = "answer_first" | "system" | "learner";

export interface Step {
  index: number;
  type: StepType;
  block_index: number | null;
  version: Version | null;
  time_limit_s: number | null;
  page?: number;
}

/** One multiple-choice question of a quiz problem (no answer key). */
export interface QuizQuestion {
  id?: string;
  option_ids?: string[];
  prompt: string;
  options: string[];
  visual?: Scene; // interactive-mcq-v2: the situation this question is about
  option_visuals?: (Scene | null)[]; // rendering contract 3: options that are pictures (a profile to match, say)
}

/** A problem as the browser sees it: no reference solution, tests, hints or answer key. */
export interface PublicProblem {
  id: string;
  kind: "code" | "quiz";
  questions?: QuizQuestion[]; // quiz problems only
  title: string;
  statement: string;
  skeleton: string; // code with {{0}}..{{3}} where the blanks go
  example_call: string;
  example_result: string;
  example_note: string | null; // how the example's result is obtained, shown under it
  visual?: Scene; // interactive-mcq-v2 practice: the exercise's situation, shared by its questions
}

export interface RevealedHint {
  level: number; // 1 get started, 2 method, 3 similar example, 4 solution
  text: string;
  focus?: FocusTarget[]; // parts of the exercise scene this hint points at
  visual?: Scene; // a separate example, general method diagram, or L4 solution strip
  play?: Play;
  options?: Record<string, unknown>;
}

/** Training steps only. The server sends only revealed hints. */
export interface TutorState {
  mode: Version;
  revealed: RevealedHint[]; // in level order
  cooldown: { available_at_ms: number | null; remaining_ms: number };
}

export interface ChatMessage {
  role: "user" | "assistant";
  text: string;
}

/** answer_first training steps only: the version 1 chatbot (SPEC §6.2). */
export interface ChatState {
  messages: ChatMessage[]; // this problem's chat so far (restored after a refresh)
  limit_reached: boolean; // the participant has used all their questions
}

/** One server-sent event of POST .../chat (see backend/chat.py). */
export type ChatEvent =
  | { type: "delta"; text: string }
  | { type: "done"; limit_reached: boolean }
  | { type: "error" }
  | { type: "limit" };

export interface TopicReference {
  title: string;
  sections: { title: string; body: string }[];
}

export interface HintUse {
  part: number;
  domain: string;
  title: string;
  tutor: Version;
  opened: boolean | null; // null: the help log is not usable, so the reason is not asked
}

export interface SessionState {
  block_count?: number;
  domain?: string; // "compression" | "transmissions" | "genetics"
  domain_title?: string;
  domain_titles?: string[];
  reference?: TopicReference;
  lesson?: LessonStep[]; // interactive-mcq-v2
  hint_use?: HintUse[]; // interactive-mcq-v2, explanations step only
  post_items?: number; // interactive-mcq-v2, prediction step only: questions in the coming final check
  status: "created" | "in_progress" | "completed";
  session_key: string;
  participant_code: string; // e.g. "P07": the watermark on problem screens (SPEC §4.1)
  step: Step;
  total_steps: number;
  remaining_ms: number | null; // time left on the current step (null = untimed)
  extension: { used: boolean; available: boolean; seconds: number } | null; // practice problems: optional extra minute
  problem: PublicProblem | null;
  draft_answers: string[] | null; // what was typed before a refresh
  tutor: TutorState | null;
  protocol_version: string;
  is_pilot: boolean;
  submit_reason?: "submit" | "timeout" | null;
}

export interface RunResult {
  output: string;
  error: string | null;
}

export interface ClientEvent {
  type: string;
  step_index: number | null;
  ts_client: number;
  payload: Record<string, unknown>;
}

/** content/texts.json (only the parts the frontend uses so far). */
export interface UiTexts {
  problem_headings: Record<string, string>;
  tutorial_note: string;
  no_help: string;
  example_label: string;
  time_left: string;
  timer_warning: string; // the timer's label below 30 s (the state is never shown by colour only)
  timer_danger: string; // below 10 s
  timer_one_minute: string; // announced to screen readers
  timer_ten_seconds: string;
  blank_placeholder: string;
  run_button: string;
  running: string;
  run_shortcut: string;
  run_output_title: string;
  run_error_title: string;
  fill_all_blanks: string;
  submit_button: string;
  submitting: string;
  confirm_one: string; // Submit with 1 empty blank
  confirm_many: string; // Submit with several empty blanks: contains {n}
  extension_button: string; // practice problems: the optional extra minute (16 Dec 2026)
  extension_note: string;
  extension_used: string;
  quiz_heading: string; // quiz problems (16 Dec 2026): the heading above the questions
  quiz_hint: string;
  quiz_confirm_one: string; // Submit with 1 unanswered question
  quiz_confirm_many: string; // Submit with several unanswered questions: contains {n}
  confirm_submit: string;
  confirm_cancel: string;
  submitted: string; // toasts after a problem
  timeout_submitted: string;
  start_button: string;
  continue_button: string;
  answer_all: string;
  required_note: string;
  missing_answer: string;
  connection_problem: string;
}

/** The header on every screen (SPEC §3.2). */
export interface HeaderTexts {
  part: string; // "Part {n} of {total}"
  start: string; // the part label before part 1
  end: string; // the part label after part 3
  progress: string; // the progress bar's name, for screen readers
  progress_value: string; // "Step {n} of {total}"
  steps: Record<StepType, string>; // the step name shown in the header
}

/** Screenshot and copy protection on the problem screens (SPEC §4.1). */
export interface ProtectionTexts {
  paste_blocked: string;
  window_inactive: string;
  screenshot: string;
  fullscreen_banner: string;
  fullscreen_button: string;
}

export interface StudyContact {
  name: string;
  email: string;
}

export interface ConsentTexts {
  title: string;
  paragraphs: string[];
  /** The study team, also shown on the debrief: each name reveals its email address when selected. */
  contacts_heading: string;
  contacts_hint: string;
  contacts: StudyContact[];
  button: string;
}

/** The "How this session works" guide, shown after the background questions (one section = a heading and its
 * paragraphs, numbered steps or bullet items). */
export interface GuideSection {
  heading: string;
  paragraphs?: string[];
  steps?: string[];
  items?: string[];
}

export interface GuideTexts {
  title: string;
  intro: string;
  timeline?: { id: string; title: string; time: string; text: string }[]; // interactive-mcq-v2
  sections: GuideSection[];
  next: string;
  button: string;
}

export interface BackgroundTexts {
  title: string;
  intro: string;
  years_label: string;
  python_level_label: string;
  python_level_min: string;
  python_level_max: string;
  techniques_label: string;
  techniques: Record<string, string>; // technique key -> name
  familiarity_options: Record<string, string>; // stored value -> label
  ai_use_label: string;
  ai_use_options: Record<string, string>; // stored value -> label
}

export interface PredictionTexts {
  question: string;
  unit_instruction: string;
  input_label: string;
}

/** One perceived-control statement. The answer is sent under its `id`; `reversed` is used by the scoring only. */
export interface ControlItem {
  id: string;
  text: string;
  reversed: boolean;
}

export interface QuestionnaireTexts {
  title: string;
  intro: string;
  scale_min_label: string;
  scale_max_label: string;
  items: ControlItem[];
  explanatory?: { id: string; text: string }[];
  manip_check: { question: string; scale_min_label: string; scale_max_label: string };
}

export interface BreakTexts {
  title: string;
  text: string;
  next: string;
  over: string;
}

/** The pause screen after the Part 1 questionnaire, before the Part 2 pre-test timer starts. */
export interface PartTransitionTexts {
  eyebrow: string;
  title: string;
  paragraphs: string[];
  timer_note: string;
  button: string;
}

export interface DebriefTexts {
  explanatory?: { id: string; text: string }[];
  title: string;
  paragraphs: string[];
  comment_label: string;
  button: string;
}

/** What a screen calls to submit its answers (see backend/questionnaires.py for the expected fields). */
export type SubmitAnswers = (data: Record<string, unknown>) => Promise<void>;

export interface TutorTexts {
  title: string;
  ask_button: string;
  level: string; // "Level {n}", on the hint cards
  shown: string; // learner: an opened level
  all_shown: string;
  solution_shown: string;
  illustration: string; // the version intro's picture of the panel
  empty: Record<Version, string>; // the panel before any help, one sentence per version
  level_labels: Record<string, string>; // "1".."4"
  level_details?: Record<string, string>; // what each level reveals, the same in both conditions
  availability?: Partial<Record<Version, string>>;
  locked?: string; // "Opens after level {n}"
  reassurance?: string;
  chat: {
    placeholder: string;
    send_button: string;
    you: string;
    typing: string;
    unavailable: string;
    limit_reached: string;
  };
}

export interface ChoicePrompt {
  text: string;
  options: { code: string; label: string }[];
}

/** interactive-mcq-v2 explanations: stable codes from the analysis contract. */
export interface ChoiceExplanations {
  title: string;
  intro: string;
  hint_reason: ChoicePrompt;
  no_hint_reason: ChoicePrompt;
  interface_preference: ChoicePrompt;
  comment: { text: string; hint: string; max_length: number };
}

export interface Texts {
  explanations: {
    per_part: { id: string; text: string }[];
    overall: { id: string; text: string }[];
  } & Partial<ChoiceExplanations>;
  ui: UiTexts;
  header: HeaderTexts;
  protection: ProtectionTexts;
  consent: ConsentTexts;
  background: BackgroundTexts;
  guide: GuideTexts;
  version_intro: Record<Version, string>;
  tutor: TutorTexts;
  prediction: PredictionTexts;
  questionnaire: QuestionnaireTexts;
  break: BreakTexts;
  part_transition: PartTransitionTexts;
  debrief: DebriefTexts;
  done: string;
}
