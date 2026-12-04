// Small inline icons (no icon library, no network). They are decorative: the text next to them always says the
// same thing, so they are hidden from screen readers (aria-hidden) and never carry meaning alone.

const PATHS = {
  clock: "M12 7v5l3 2M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z",
  output: "M4 17l6-5-6-5M12 19h8",
  alert: "M12 9v4M12 17h.01M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z",
  check: "M5 13l4 4L19 7",
  info: "M12 16v-4M12 8h.01M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z",
  lock: "M7 11V7a5 5 0 0 1 10 0v4M5 11h14v10H5z",
};

export type IconName = keyof typeof PATHS;

export function Icon({ name, size = 18 }: { name: IconName; size?: number }) {
  return (
    <svg
      className="icon"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={PATHS[name]} />
    </svg>
  );
}

/** A small turning circle for buttons and screens that wait for the server (still with reduced motion). */
export function Spinner() {
  return <span className="spinner" aria-hidden="true" />;
}
