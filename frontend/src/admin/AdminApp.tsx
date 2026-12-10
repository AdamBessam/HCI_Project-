// The experimenter page (/admin, SPEC §12). Texts here are for the experimenter, so they are
// written in the code (only participant-facing texts live in content/texts.json).

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Message } from "../steps/SimpleSteps";
import {
  EXPORT_FILES,
  deleteAllSessions,
  deleteSession,
  exportUrl,
  getLlmStatus,
  getMe,
  listSessions,
  login,
  logout,
  testLlm,
  type LlmStatus,
  type SessionSummary,
} from "./adminApi";
import LlmStatusBox from "./LlmStatusBox";
import NewSession from "./NewSession";
import SessionDetailView from "./SessionDetail";
import SessionList from "./SessionList";

const REFRESH_MS = 5000;

export default function AdminApp() {
  const [timeScale, setTimeScale] = useState<number | null>(null);
  const [needsLogin, setNeedsLogin] = useState(false);

  const checkLogin = useCallback(() => {
    getMe()
      .then((me) => {
        setTimeScale(me.time_scale);
        setNeedsLogin(false);
      })
      .catch(() => setNeedsLogin(true));
  }, []);

  useEffect(checkLogin, [checkLogin]);

  if (needsLogin) return <LoginForm onLoggedIn={checkLogin} />;
  if (timeScale === null) return <Message text="Loading..." />;
  return <Dashboard timeScale={timeScale} />;
}

function LoginForm({ onLoggedIn }: { onLoggedIn: () => void }) {
  const [pin, setPin] = useState("");
  const [wrong, setWrong] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    try {
      await login(pin);
      onLoggedIn();
    } catch {
      setWrong(true);
    }
  }

  return (
    <form className="card narrow" onSubmit={submit}>
      <h1>Experimenter page</h1>
      <label className="question-label" htmlFor="pin">
        PIN
      </label>
      <input id="pin" className="number-input" type="password" autoFocus value={pin} onChange={(e) => setPin(e.target.value)} />
      {wrong && <p className="missing-note">Wrong PIN.</p>}
      <div className="actions">
        <button type="submit" className="primary">
          Log in
        </button>
      </div>
    </form>
  );
}

function Dashboard({ timeScale }: { timeScale: number }) {
  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [sessionsVersion, setSessionsVersion] = useState(0);
  // The selected session is kept in the URL (/admin?session=P07), so a page refresh keeps it open.
  const [selected, setSelectedState] = useState<string | null>(() =>
    new URLSearchParams(window.location.search).get("session"),
  );

  function setSelected(code: string | null) {
    setSelectedState(code);
    window.history.replaceState(null, "", code ? `/admin?session=${encodeURIComponent(code)}` : "/admin");
  }

  const refresh = useCallback(() => {
    listSessions()
      .then(setSessions)
      .catch(() => {}); // try again at the next refresh
  }, []);

  useEffect(() => {
    refresh();
    const interval = window.setInterval(refresh, REFRESH_MS);
    return () => window.clearInterval(interval);
  }, [refresh]);

  // LLM status: tested once when the page opens, then with the "Test LLM" button.
  const [llmStatus, setLlmStatus] = useState<LlmStatus | null>(null);
  const [testingLlm, setTestingLlm] = useState(false);
  const runLlmTest = useCallback(() => {
    setTestingLlm(true);
    testLlm()
      .catch(() => {})
      .then(getLlmStatus)
      .then(setLlmStatus)
      .catch(() => {})
      .finally(() => setTestingLlm(false));
  }, []);
  useEffect(runLlmTest, [runLlmTest]);
  const llmDown = llmStatus?.last_test ? !llmStatus.last_test.reachable : false;
  const totalCostUsd = sessions.reduce((total, session) => total + session.llm_cost_usd, 0);

  async function handleDeleteSession(session: SessionSummary) {
    const message =
      session.status === "created"
        ? `Delete session ${session.code}? It has not started, so no data is lost.`
        : `Delete session ${session.code} (${session.status.replace("_", " ")})? All attempts, questionnaire answers, and events for this session will be permanently deleted.`;
    if (!window.confirm(message)) return;
    await deleteSession(session.code);
    if (selected === session.code) setSelected(null);
    setSessionsVersion((v) => v + 1);
    refresh();
  }

  async function handleDeleteAll() {
    const message = `Delete all ${sessions.length} session(s)? All participant data, attempts, questionnaire answers, and events will be permanently deleted.`;
    if (!window.confirm(message)) return;
    await deleteAllSessions();
    setSelected(null);
    setSessionsVersion((v) => v + 1);
    refresh();
  }

  return (
    <div className="app admin">
      {timeScale !== 1 && (
        <div className="banner pilot">
          Pilot mode: TIME_SCALE = {timeScale} (every timer is multiplied by {timeScale}). Do not run real participants
          with this setting.
        </div>
      )}
      <header className="admin-header">
        <h1>Experimenter page</h1>
        <button type="button" onClick={() => logout().then(() => window.location.reload())}>
          Log out
        </button>
      </header>

      <LlmStatusBox status={llmStatus} testing={testingLlm} totalCostUsd={totalCostUsd} onTest={runLlmTest} />
      <NewSession
        llmDown={llmDown}
        refreshKey={sessionsVersion}
        onCreated={(code) => {
          refresh();
          setSelected(code);
        }}
      />
      <SessionList
        sessions={sessions}
        selected={selected}
        onSelect={setSelected}
        onDelete={handleDeleteSession}
        onDeleteAll={handleDeleteAll}
      />
      {selected && (
        <SessionDetailView
          key={selected}
          code={selected}
          onChanged={refresh}
          onDeleted={() => {
            setSelected(null);
            setSessionsVersion((v) => v + 1);
            refresh();
          }}
        />
      )}

      <section className="card">
        <h2>Export</h2>
        <p className="muted">Downloads the data of every session (see README, "Exports").</p>
        <div className="export-links">
          {EXPORT_FILES.map((fileName) => (
            <a key={fileName} className="button" href={exportUrl(fileName)} download>
              {fileName}
            </a>
          ))}
        </div>
      </section>
    </div>
  );
}
