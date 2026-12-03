// Building blocks for the questionnaire screens (plain radio buttons, no library).

type Value = string | number;

interface RadioGroupProps<V extends Value> {
  name: string;
  label: string; // the question, for screen readers
  options: [V, string][]; // [value sent to the server, label shown]
  value: V | null;
  onChange: (value: V) => void;
}

/** One question with its answers side by side. */
export function RadioGroup<V extends Value>({ name, label, options, value, onChange }: RadioGroupProps<V>) {
  return (
    <div className="radio-group" role="radiogroup" aria-label={label}>
      {options.map(([optionValue, optionLabel]) => (
        <label key={String(optionValue)} className="radio-option">
          <input type="radio" name={name} checked={value === optionValue} onChange={() => onChange(optionValue)} />
          <span>{optionLabel}</span>
        </label>
      ))}
    </div>
  );
}

interface ChoiceTableProps<V extends Value> {
  rows: [string, string][]; // [answer key, statement]
  options: [V, string][]; // [value sent to the server, column header]
  answers: Partial<Record<string, V>>;
  onChange: (key: string, value: V) => void;
  missingKeys: string[]; // rows to highlight as unanswered
}

/** Several questions with the same answers: one row per question, one column per answer (e.g. a 1-7 scale). */
export function ChoiceTable<V extends Value>({ rows, options, answers, onChange, missingKeys }: ChoiceTableProps<V>) {
  return (
    <table className="choice-table">
      <thead>
        <tr>
          <th />
          {options.map(([value, label]) => (
            <th key={String(value)} scope="col">
              {label}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map(([key, statement]) => (
          <tr key={key} className={missingKeys.includes(key) ? "missing" : undefined}>
            <th scope="row">{statement}</th>
            {options.map(([value, label]) => (
              <td key={String(value)}>
                <label className="choice-cell">
                  <input
                    type="radio"
                    name={key}
                    aria-label={`${statement}: ${label}`}
                    checked={answers[key] === value}
                    onChange={() => onChange(key, value)}
                  />
                </label>
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

interface FormActionsProps {
  buttonLabel: string;
  busy: boolean; // true after the click, until the next screen appears
  warning: string | null; // e.g. "Please answer every question"
  disabled?: boolean;
  onClick: () => void;
}

/** The warning (if any) and the button at the bottom of a screen. */
export function FormActions({ buttonLabel, busy, warning, disabled = false, onClick }: FormActionsProps) {
  return (
    <>
      {warning && <p className="missing-note">{warning}</p>}
      <div className="actions">
        <button type="button" className="primary" disabled={busy || disabled} onClick={onClick}>
          {buttonLabel}
        </button>
      </div>
    </>
  );
}
