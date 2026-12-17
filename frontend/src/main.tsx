import { createRoot } from "react-dom/client";
import AdminApp from "./admin/AdminApp";
import KitApp from "./learn/KitApp";
import { EventLogger } from "./events";
import ParticipantApp from "./ParticipantApp";
import { Message } from "./steps/SimpleSteps";
import "@fontsource-variable/figtree"; // bundled fonts: the study laptops are offline
import "@fontsource-variable/jetbrains-mono";
import "./tokens.css"; // design tokens first: styles.css uses them
import "./styles.css";
import "./participant.css";
import "./learn/learn.css";

// No router library: the app has only two kinds of pages.
//   /s/<token>  the participant's session
//   /admin      the experimenter page
//   /kit        the content preview for topic authors (local only, loads a bank file in the browser)

function tokenFromPath(pathname: string): string | null {
  const match = pathname.match(/^\/s\/([^/]+)\/?$/);
  return match ? decodeURIComponent(match[1]) : null;
}

const root = createRoot(document.getElementById("root")!);
const token = tokenFromPath(window.location.pathname);

if (token) {
  root.render(<ParticipantApp token={token} logger={new EventLogger(token)} />);
} else if (window.location.pathname.startsWith("/admin")) {
  root.render(<AdminApp />);
} else if (/^\/kit\/?$/.test(window.location.pathname)) {
  root.render(<KitApp />);
} else {
  root.render(<Message text="No session open. Please call the experimenter." />);
}
