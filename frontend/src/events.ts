// Event logging (SPEC §10). Logging must never block the UI: events are queued and sent
// in batches every 2 seconds; a failed batch stays in the queue and is sent again later.

import { postEvents, sessionUrl } from "./api";
import type { ClientEvent } from "./types";

const FLUSH_EVERY_MS = 2000;
const MAX_BATCH = 200;

export class EventLogger {
  private queue: ClientEvent[] = [];
  private sending = false;
  private beforeLeaveHooks = new Set<() => void>();

  constructor(private token: string) {
    window.setInterval(() => void this.flush(), FLUSH_EVERY_MS);
    window.addEventListener("pagehide", () => this.sendBeforeLeaving());
  }

  log(type: string, stepIndex: number | null, payload: Record<string, unknown> = {}): void {
    this.queue.push({ type, step_index: stepIndex, ts_client: Date.now(), payload });
  }

  /** Run `hook` just before the page is closed or refreshed. Returns a function that removes the hook. */
  onBeforeLeave(hook: () => void): () => void {
    this.beforeLeaveHooks.add(hook);
    return () => {
      this.beforeLeaveHooks.delete(hook);
    };
  }

  async flush(): Promise<void> {
    if (this.sending || this.queue.length === 0) return;
    this.sending = true;
    const batch = this.queue.slice(0, MAX_BATCH);
    try {
      await postEvents(this.token, batch);
      this.queue.splice(0, batch.length);
    } catch {
      // Keep the events: they are sent again at the next tick.
    } finally {
      this.sending = false;
    }
  }

  /** On refresh/close there is no time for fetch(): sendBeacon delivers the last events. */
  private sendBeforeLeaving(): void {
    this.beforeLeaveHooks.forEach((hook) => hook());
    if (this.queue.length === 0) return;
    const batch = this.queue.slice(0, MAX_BATCH);
    const blob = new Blob([JSON.stringify({ events: batch })], { type: "application/json" });
    if (navigator.sendBeacon(sessionUrl(this.token, "events"), blob)) {
      this.queue.splice(0, batch.length);
    }
  }
}
