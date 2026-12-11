// Event logging (SPEC §10). Logging must never block the UI: events are queued and sent
// in batches every 2 seconds; a failed batch stays in the queue and is sent again later.

import { postEvents, sessionUrl } from "./api";
import type { ClientEvent } from "./types";

const FLUSH_EVERY_MS = 2000;
const MAX_BATCH = 15; // Keep an event batch within the browser’s keepalive limit.

export class EventLogger {
  private queue: { event: ClientEvent; onStored?: () => void }[] = [];
  private sending = 0;
  private beforeLeaveHooks = new Set<() => void>();

  constructor(private token: string) {
    window.setInterval(() => void this.flush(), FLUSH_EVERY_MS);
    window.addEventListener("pagehide", () => this.sendBeforeLeaving());
  }

  log(type: string, stepIndex: number | null, payload: Record<string, unknown> = {}, onStored?: () => void): void {
    this.queue.push({ event: { type, step_index: stepIndex, ts_client: Date.now(), payload }, onStored });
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
    const batch = this.queue.slice(0, MAX_BATCH);
    this.sending = batch.length;
    try {
      const { stored } = await postEvents(this.token, batch.map(({ event }) => event));
      this.queue.splice(0, batch.length);
      // The response gives a count. Only a complete batch confirms each individual edit.
      if (stored === batch.length) batch.forEach(({ onStored }) => onStored?.());
    } catch {
      // Keep the events: they are sent again at the next tick.
      return;
    } finally {
      this.sending = 0;
    }
    void this.flush();
  }

  /** On refresh/close there is no time for fetch(): sendBeacon delivers the last events. */
  private sendBeforeLeaving(): void {
    this.beforeLeaveHooks.forEach((hook) => hook());
    const batch = this.queue.slice(this.sending, this.sending + MAX_BATCH);
    if (batch.length === 0) return;
    const blob = new Blob([JSON.stringify({ events: batch.map(({ event }) => event) })], { type: "application/json" });
    if (navigator.sendBeacon(sessionUrl(this.token, "events"), blob)) {
      this.queue.splice(this.sending, batch.length);
    }
  }
}
