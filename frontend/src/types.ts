// Shapes of the JSON exchanged with the backend (see backend/sessions.py build_state).

export type StepType =
  | "consent"
  | "background"
  | "guide"
  | "tutorial"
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
}

/** A problem as the browser sees it: no reference solution, tests or hints. */
export interface PublicProblem {
  id: string;
  title: string;
  statement: string;
  skeleton: string; // code with {{0}}..{{3}} where the blanks go
  example_call: string;
  example_result: string;
}

export interface RevealedHint {
  level: number; // 1 small hint, 2 hint, 3 detailed hint, 4 full solution
  text: string;
}

/**
 * system mode only: after a hint, the next one is locked until the participant tries it (changes a blank
 * and clicks Run) or the timer runs out (SPEC §6.1.1). null = the button is not locked.
 */
export interface HintLock {
  level: number; // the hint to try first
  remaining_ms: number; // until the timer opens the lock (counted from when the server answered)
  total_ms: number; // the whole delay, for the progress ring
  requires_run: boolean; // false: changing a blank is enough (HINT_UNLOCK_REQUIRES_RUN)
  answers: string[] | null; // the blanks when that hint was shown
}

/** system/learner training steps only. Hints that were not asked for are never sent. */
export interface TutorState {
  mode: Version;
  revealed: RevealedHint[]; // in level order
  lock: HintLock | null; // restored after a refresh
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

export interface SessionState {
  status: "created" | "in_progress" | "completed";
  participant_code: string; // e.g. "P07": the watermark on problem screens (SPEC §4.1)
  step: Step;
  total_steps: number;
  ask_manip_check: boolean; // questionnaire steps: show the manipulation check question (ASK_MANIP_CHECK)
  remaining_ms: number | null; // time left on the current step (null = untimed)
  problem: PublicProblem | null;
  draft_answers: string[] | null; // what was typed before a refresh
  tutor: TutorState | null;
  chat: ChatState | null;
}

export interface RunResult {
  output: string;
  error: string | null;
  hint_lock?: HintLock | null; // the system tutor's lock after this Run (a Run can open it)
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
  no_help: string; // post-test label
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

export interface ConsentTexts {
  title: string;
  paragraphs: string[];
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
  manip_check: { question: string; scale_min_label: string; scale_max_label: string };
}

export interface BreakTexts {
  title: string;
  text: string;
  over: string;
}

export interface DebriefTexts {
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
  all_shown: string; // system: after the full solution
  illustration: string; // the version intro's picture of the panel
  empty: Record<Version, string>; // the panel before any help, one sentence per version
  level_labels: Record<string, string>; // "1".."4"
  locked_button: string; // system tutor's lock (SPEC §6.1.1)
  locked_help: string; // contains {time}
  locked_help_no_run: string; // contains {time}
  unlocked: string; // announced to screen readers when the lock opens
  chat: {
    placeholder: string;
    send_button: string;
    you: string;
    typing: string;
    unavailable: string;
    limit_reached: string;
  };
}

/** The "How this session works" page and the "?" button that shows it again (texts.json "guide"). */
export interface GuideTexts {
  title: string;
  intro: string;
  parts_title: string;
  parts: string[];
  paragraphs: string[];
  next: string;
  button: string;
  help_button: string;
  close_button: string;
}

export interface Texts {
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
  debrief: DebriefTexts;
  done: string;
}
