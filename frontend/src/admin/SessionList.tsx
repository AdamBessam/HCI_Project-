// The list of sessions with their status, current step, chatbot use and protection counters (refreshed every 5 s
// by AdminApp).

import type { Block, Integrity, SessionSummary } from "./adminApi";
import { formatCost } from "./LlmStatusBox";

export function formatTime(ms: number | null): string {
  return ms === null ? "" : new Date(ms).toLocaleString([], { dateStyle: "short", timeStyle: "short" });
}

export function currentStepText(session: SessionSummary): string {
  const block = session.block_index ? `, block ${session.block_index}` : "";
  return `${session.current_step + 1}/${session.total_steps}: ${session.step_type}${block}`;
}

export function StatusPill({ status }: { status: string }) {
  return <span className={`pill ${status}`}>{status.replace("_", " ")}</span>;
}

/** The protection counters (SPEC §4.1) in a few words; empty when nothing was logged. */
export function integrityText(integrity: Integrity | null): string {
  if (!integrity) return "";
  const parts = [];
  if (integrity.focus_lost_count > 0) {
    parts.push(`left the window ${integrity.focus_lost_count}× (${integrity.time_away_s} s)`);
  }
  if (integrity.screenshot_key_count > 0) parts.push(`PrintScreen ${integrity.screenshot_key_count}×`);
  if (integrity.paste_blocked_count > 0) parts.push(`paste blocked ${integrity.paste_blocked_count}×`);
  if (integrity.fullscreen_exit_count > 0) parts.push(`left full screen ${integrity.fullscreen_exit_count}×`);
  return parts.join(", ");
}

/** Flag: away from the window for longer than INTEGRITY_AWAY_LIMIT_S during one post-test problem. */
export function AwayWarning({ integrity }: { integrity: Integrity | null }) {
  if (!integrity?.away_warning) return null;
  return (
    <span className="pill review" title={`Limit: ${integrity.away_limit_s} s (INTEGRITY_AWAY_LIMIT_S × TIME_SCALE)`}>
      away {integrity.longest_post_away_s} s in a post-test
    </span>
  );
}

export function BlocksTable({ blocks }: { blocks: Block[] }) {
  return (
    <table className="admin-table compact">
      <thead>
        <tr>
          <th>Block</th>
          <th>Version</th>
          <th>Subtopic</th>
        </tr>
      </thead>
      <tbody>
        {blocks.map(([version, subtopic], i) => (
          <tr key={i}>
            <td>{i + 1}</td>
            <td>{version}</td>
            <td>{subtopic}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

interface Props {
  sessions: SessionSummary[];
  selected: string | null;
  onSelect: (code: string) => void;
  onDelete: (session: SessionSummary) => void;
  onDeleteAll: () => void;
}

export default function SessionList({ sessions, selected, onSelect, onDelete, onDeleteAll }: Props) {
  return (
    <section className="card">
      <header className="admin-header">
        <h2>Sessions</h2>
        {sessions.length > 0 && (
          <button type="button" className="danger" onClick={onDeleteAll}>
            Delete all sessions
          </button>
        )}
      </header>
      {sessions.length === 0 ? (
        <p className="muted">No session yet.</p>
      ) : (
        <table className="admin-table clickable">
          <thead>
            <tr>
              <th>Code</th>
              <th>Status</th>
              <th>Current step</th>
              <th>Order / rotation</th>
              <th>Started</th>
              <th>To review</th>
              <th>Chat (cost)</th>
              <th>Protection</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {sessions.map((session) => (
              <tr
                key={session.code}
                className={session.code === selected ? "selected" : undefined}
                onClick={() => onSelect(session.code)}
              >
                <td>
                  <strong>{session.code}</strong>
                  {session.is_pilot === true && <span className="pill pilot">pilot</span>}
                </td>
                <td>
                  <StatusPill status={session.status} />
                </td>
                <td>{currentStepText(session)}</td>
                <td>
                  {session.order_letter} / {session.rotation}
                </td>
                <td>{formatTime(session.started_at_ms)}</td>
                <td>{session.needs_review_count > 0 && <span className="pill review">{session.needs_review_count}</span>}</td>
                <td>
                  {session.llm_messages > 0 && `${session.llm_messages} (${formatCost(session.llm_cost_usd)})`}
                  {session.llm_errors > 0 && <span className="pill review">LLM error × {session.llm_errors}</span>}
                </td>
                <td>
                  <span className="muted">{integrityText(session.integrity)}</span> <AwayWarning integrity={session.integrity} />
                </td>
                <td>
                  <button
                    type="button"
                    className="danger small"
                    aria-label={`Delete session ${session.code}`}
                    onClick={(event) => {
                      event.stopPropagation();
                      onDelete(session);
                    }}
                  >
                    Delete
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
