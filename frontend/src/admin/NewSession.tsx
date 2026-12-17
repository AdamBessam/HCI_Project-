// "New session": shows the next participant code and its default assignment, lets the experimenter
// override the order/rotation BEFORE creating the session, then shows the participant URL (with this
// laptop's address on the local network, to type on the participant's laptop).

import { useEffect, useState } from "react";
import { createSession, previewNextSession, type NextSession, type SessionSummary } from "./adminApi";
import { BlocksTable } from "./SessionList";
import { HttpError } from "../api";

interface Props {
  scaledTimers: boolean;
  refreshKey: number; // incremented when sessions are deleted so the next code and preview update
  onCreated: (code: string) => void;
}

export default function NewSession({ scaledTimers, refreshKey, onCreated }: Props) {
  const [orderLetter, setOrderLetter] = useState<string | null>(null); // null = default for the number
  const [rotation, setRotation] = useState<number | null>(null);
  const [preview, setPreview] = useState<NextSession | null>(null);
  const [created, setCreated] = useState<SessionSummary | null>(null);
  const [isPilot, setIsPilot] = useState(true);
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    setCreated(null);
  }, [refreshKey]);

  useEffect(() => {
    let current = true;
    previewNextSession(orderLetter, rotation)
      .then((response) => { if (current) setPreview(response); })
      .catch(() => { if (current) setPreview(null); });
    return () => { current = false; };
  }, [orderLetter, rotation, created, refreshKey]);

  async function create() {
    setBusy(true);
    setError("");
    try {
      const pilot = scaledTimers || isPilot || !!preview?.synthetic;
      const scheduled = !!preview?.forms && !pilot;
      const session = await createSession(scheduled ? null : orderLetter, scheduled ? null : rotation, pilot);
      setCreated(session);
      setCopied(false);
      setOrderLetter(null);
      setRotation(null);
      onCreated(session.code);
    } catch (error) {
      setError(error instanceof HttpError ? error.message : "Could not create session.");
    } finally {
      setBusy(false);
    }
  }

  const participantUrl = created ? (created.participant_url ?? window.location.origin + created.url) : "";

  return (
    <section className="card">
      <h2>New session</h2>
      {error && <p role="alert">{error}</p>}
      {preview && (
        <>
          {preview.forms && !isPilot && !scaledTimers && !preview.synthetic ? (
            <p>Study session {preview.code} will use the next concealed assignment.</p>
          ) : <>
          <p>
            Next participant: <strong>{preview.code}</strong>. Default assignment for number {preview.number}: order{" "}
            {preview.default_order_letter}, rotation {preview.default_rotation}.
          </p>
          <div className="admin-row">
            <label>
              Order{" "}
              <select aria-label="Order" value={orderLetter ?? ""} onChange={(e) => setOrderLetter(e.target.value || null)}>
                <option value="">default ({preview.default_order_letter})</option>
                {preview.order_choices.map((letter) => (
                  <option key={letter} value={letter}>
                    {letter}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Rotation{" "}
              <select
                aria-label="Rotation"
                value={rotation ?? ""}
                onChange={(e) => setRotation(e.target.value === "" ? null : Number(e.target.value))}
              >
                <option value="">default ({preview.default_rotation})</option>
                {preview.rotation_choices.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <BlocksTable blocks={preview.blocks} forms={preview.forms} />
          </>}
          <label>
            <input type="checkbox" checked={preview.synthetic || scaledTimers || isPilot} disabled={preview.synthetic || scaledTimers}
                   onChange={(event) => setIsPilot(event.target.checked)} />
            Pilot session
          </label>
          <div className="actions">
            <button type="button" className="primary" disabled={busy} onClick={create}>
              Create session {preview.code}
            </button>
          </div>
        </>
      )}
      {created && (
        <div className="created-session">
          Session <strong>{created.code}</strong> created ({created.protocol_version}, {created.is_pilot ? "pilot" : "study"},
          order {created.order_letter}, rotation {created.rotation}).
          Participant URL (type it on the participant's laptop):{" "}
          <a href={participantUrl} target="_blank" rel="noreferrer">
            {participantUrl}
          </a>{" "}
          <button
            type="button"
            onClick={() => navigator.clipboard.writeText(participantUrl).then(() => setCopied(true))}
          >
            {copied ? "Copied" : "Copy"}
          </button>
        </div>
      )}
    </section>
  );
}
