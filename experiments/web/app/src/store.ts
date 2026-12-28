// What the screens call, answered by host.js on the page. It has the same names as the Rust crate's
// `fieldroom-nsh`, so examples/inspections/src/Inspection.tsx is used here without a change.
import { host } from "nsh";

export type JobDraft = { jobId: string; answers: any; version: number };
export type DraftChange = { draft?: JobDraft | null; error?: string | null };
export type Job = {
  id: string;
  asset: string;
  photos: number;
  /** What was sent or waits to be: `null` while it's only a draft. */
  command: null | { state: "waiting" | "refused"; reason?: string };
};
export type Overview = { account: string | null; takenAt: string | null; jobs: Job[]; waiting: number };

const listeners = new Set<(jobId: string) => void>();
host.on("store.changed", (payload) => {
  for (const listener of listeners) listener((payload as { jobId: string }).jobId);
});

export const Fieldroom = {
  observeDraft(jobId: string, listener: (change: DraftChange) => void): () => void {
    let current = true;
    const tell = async () => {
      let change: DraftChange;
      try {
        change = { draft: (await host.call("store.readDraft", { jobId })) as JobDraft | null };
      } catch (reason) {
        change = { error: (reason as Error).message };
      }
      if (current) listener(change);
    };
    const changed = (id: string) => {
      if (id === jobId) tell();
    };
    listeners.add(changed);
    tell();
    return () => {
      current = false;
      listeners.delete(changed);
    };
  },
  saveDraft: (jobId: string, answers: unknown) =>
    host.call("store.saveDraft", { jobId, answers }) as Promise<JobDraft>,
};

export const overview = () => host.call("store.overview") as Promise<Overview>;
export const send = (jobId: string) => host.call("store.send", { jobId });
export const sync = () => host.call("store.sync", null, { timeout: 0 });
export const addPhoto = (jobId: string, type: string, base64: string) =>
  host.call("store.addPhoto", { jobId, type, base64 });
export const removePhotos = (jobId: string) => host.call("store.removePhotos", { jobId });
export const onOverview = (listener: () => void) => host.on("store.overviewChanged", listener);
