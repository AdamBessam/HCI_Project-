// One session: assignment, current step (with the "Skip current step" pilot tool), the protection counters, every
// attempt with its answers and per-step results, the score override, and the computed block metrics.

import { useCallback, useEffect, useState } from "react";
import {
  deleteSession,
  getSession,
  setOverride,
  skipStep,
  type AttemptInfo,
  type SessionDetail,
} from "./adminApi";
import { formatCost } from "./LlmStatusBox";
import { AwayWarning, BlocksTable, StatusPill, currentStepText, formatTime, integrityText } from "./SessionList";

const REFRESH_MS = 5000;
const OVERRIDE_CHOICES = [0, 25, 50, 75, 100];
const METRIC_COLUMNS = [
  "block_index", "version", "subtopic", "train_score", "post_score", "post_solved", "full_solution_share",
  "help_requests", "highest_level_max", "predicted", "gap", "perceived_control", "manip_check", "llm_messages",
  "llm_cost_usd", "needs_review",
];

interface Props {
  code: string;
  onChanged: () => void; // refresh the sessions list
  onDeleted: () => void;
}

export default function SessionDetailView({ code, onChanged, onDeleted }: Props) {
  const [detail, setDetail] = useState<SessionDetail | null>(null);

  const load = useCallback(() => {
    getSession(code)
      .then(setDetail)
      .catch(() => {});
  }, [code]);

  useEffect(() => {
    load();
    const interval = window.setInterval(load, REFRESH_MS);
    return () => window.clearInterval(interval);
  }, [load]);

  if (!detail) return null;
  const session = detail;

  async function skip() {
    const message = `Skip step ${currentStepText(session)} for ${code}? Nothing is stored for this step. Then refresh the participant's page.`;
    if (!window.confirm(message)) return;
    await skipStep(code, session.current_step).catch(() => {});
    load();
    onChanged();
  }

  async function remove() {
    if (!window.confirm(`Delete session ${code}? It has not started, so no data is lost.`)) return;
    await deleteSession(code);
    onDeleted();
  }

  async function override(attempt: AttemptInfo, value: string) {
    await setOverride(attempt.id, value === "" ? null : Number(value));
    load();
    onChanged();
  }

  return (
    <section className="card">
      <header className="admin-header">
        <h2>
          Session {code} <StatusPill status={session.status} />
        </h2>
        {session.status === "created" && (
          <button type="button" onClick={remove}>
            Delete (not started)
          </button>
        )}
      </header>
      <p>
        Order {session.order_letter}, rotation {session.rotation}, TIME_SCALE {session.time_scale}. Created{" "}
        {formatTime(session.created_at_ms)}
        {session.started_at_ms && <>, started {formatTime(session.started_at_ms)}</>}
        {session.completed_at_ms && <>, completed {formatTime(session.completed_at_ms)}</>}. Participant URL:{" "}
        <a href={session.participant_url} target="_blank" rel="noreferrer">
          {session.participant_url}
        </a>
      </p>
      {(session.llm_messages > 0 || session.llm_errors > 0) && (
        <p>
          Chat with the version 1 chatbot: {session.llm_messages} message(s), estimated cost{" "}
          {formatCost(session.llm_cost_usd)}.
          {session.llm_errors > 0 && (
            <span className="llm-down"> {session.llm_errors} failed LLM call(s): see llm_error in events.csv.</span>
          )}
        </p>
      )}
      <p>
        Protection (training and post-test problems): {integrityText(session.integrity) || "nothing logged"}.{" "}
        <AwayWarning integrity={session.integrity} />
      </p>
      <BlocksTable blocks={session.blocks} />
      <div className="admin-row">
        <span>
          Current step: <strong>{currentStepText(session)}</strong>
        </span>
        <button type="button" onClick={skip} disabled={session.status === "completed"}>
          Skip current step
        </button>
      </div>

      <h3>Attempts</h3>
      {session.attempts.length === 0 ? (
        <p className="muted">No problem submitted yet.</p>
      ) : (
        <table className="admin-table">
          <thead>
            <tr>
              <th>Step</th>
              <th>Block</th>
              <th>Problem</th>
              <th>Answers (blank by blank)</th>
              <th>Score</th>
              <th>Full program</th>
              <th>Override</th>
              <th>Reason</th>
              <th>Time</th>
            </tr>
          </thead>
          <tbody>
            {session.attempts.map((attempt) => (
              <tr key={attempt.id} className={attempt.needs_review && attempt.override_score === null ? "to-review" : undefined}>
                <td>{attempt.step_index}</td>
                <td>{attempt.block_index ?? ""}</td>
                <td>
                  {attempt.problem_id}
                  <div className="muted">{attempt.role}</div>
                </td>
                <td>
                  {attempt.answers.map((answer, i) => (
                    <div key={i} className="answer">
                      <span className={attempt.step_results[i] ? "ok" : "ko"}>{attempt.step_results[i] ? "✓" : "✗"}</span>{" "}
                      <code>{answer || "(empty)"}</code>
                    </div>
                  ))}
                </td>
                <td>
                  <strong>{attempt.final_score}</strong>
                  {attempt.override_score !== null && <div className="muted">auto {attempt.score}</div>}
                </td>
                <td>
                  {attempt.full_program_passed ? "passes" : "fails"}
                  {attempt.needs_review && <div className="pill review">needs review</div>}
                </td>
                <td>
                  <select value={attempt.override_score ?? ""} onChange={(e) => override(attempt, e.target.value)}>
                    <option value="">none</option>
                    {OVERRIDE_CHOICES.map((score) => (
                      <option key={score} value={score}>
                        {score}
                      </option>
                    ))}
                  </select>
                </td>
                <td>{attempt.submit_reason}</td>
                <td>{Math.round(attempt.duration_s)} s</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <h3>Block metrics (as in blocks.csv)</h3>
      <div className="table-scroll">
        <table className="admin-table compact">
          <thead>
            <tr>
              {METRIC_COLUMNS.map((column) => (
                <th key={column}>{column}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {session.block_metrics.map((row) => (
              <tr key={String(row.block_index)}>
                {METRIC_COLUMNS.map((column) => (
                  <td key={column}>{row[column] === null ? "" : String(row[column])}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <details>
        <summary>Questionnaire answers</summary>
        <table className="admin-table compact">
          <tbody>
            {session.responses.map((response) => (
              <tr key={response.step_index}>
                <td>{response.step_type}</td>
                <td>{response.block_index ?? ""}</td>
                <td>
                  <code>{JSON.stringify(response.data)}</code>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </section>
  );
}
