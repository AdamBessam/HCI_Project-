// The code skeleton in a monospace block, with an inline text input for each {{n}} placeholder.
// The inputs are in reading order, so Tab moves to the next blank.

interface Props {
  skeleton: string;
  answers: string[];
  disabled: boolean;
  onChange: (index: number, value: string) => void;
}

export default function CodeWithBlanks({ skeleton, answers, disabled, onChange }: Props) {
  // "a {{0}} b {{1}}".split(...) gives ["a ", "0", " b ", "1", ""]: odd positions are blank numbers.
  const parts = skeleton.split(/\{\{(\d+)\}\}/);

  return (
    <pre className="code">
      <code>
        {parts.map((part, position) => {
          if (position % 2 === 0) return <span key={position}>{part}</span>;
          const index = Number(part);
          const value = answers[index] ?? "";
          return (
            <input
              key={position}
              className="blank"
              aria-label={`Blank ${index + 1}`}
              value={value}
              disabled={disabled}
              autoFocus={index === 0}
              autoComplete="off"
              autoCorrect="off"
              autoCapitalize="off"
              spellCheck={false}
              style={{ width: `${Math.max(8, value.length + 2)}ch` }}
              onChange={(event) => onChange(index, event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") event.preventDefault();
              }}
            />
          );
        })}
      </code>
    </pre>
  );
}
