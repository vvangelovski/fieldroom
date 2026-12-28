// Not a part of the app: the real form over a store whose answers the test sends when it wants.
import { mount, signal, Text, View } from "nsh";
import { Window } from "nsh/desktop";
import type { DraftChange, JobDraft } from "fieldroom-nsh";
import { type Drafts, Inspection } from "../src/Inspection";
import { Action } from "../src/ui";

const JOBS = ["job-1", "job-2"];

function LateDraft() {
  const job = signal(JOBS[0]);
  const open = signal(true);
  const stored = signal<Record<string, JobDraft>>({
    "job-1": { jobId: "job-1", answers: { result: "repair", notes: "Belt is worn" }, version: 1 },
    "job-2": { jobId: "job-2", answers: { result: "pass", notes: "Second job" }, version: 1 },
  });
  // Every listener that ever asked, also after it stopped: an answer may be on its way by then.
  const asked: { jobId: string; listener: (change: DraftChange) => void }[] = [];

  const drafts: Drafts = {
    observeDraft: (jobId, listener) => {
      asked.push({ jobId, listener });
      return () => {};
    },
    saveDraft: async (jobId, answers) => {
      const draft = { jobId, answers, version: stored()[jobId].version + 1 };
      stored.set({ ...stored(), [jobId]: draft });
      return draft;
    },
  };
  const answer = (jobId: string, error?: string) => {
    for (const one of asked) {
      if (one.jobId === jobId) one.listener(error ? { error } : { draft: stored()[jobId] });
    }
  };

  return (
    <View>
      <If when={open()}>
        <Inspection jobId={job()} drafts={drafts} />
      </If>
      <Action label="Other job" onPress={() => job.set(job() === JOBS[0] ? JOBS[1] : JOBS[0])} />
      <Action label="Close or open" onPress={() => open.update((now) => !now)} />
      <Each of={JOBS}>{(id) => <Action label={`Answer ${id()}`} onPress={() => answer(id())} />}</Each>
      <Action label="Fail job-1" onPress={() => answer("job-1", "database is locked")} />
      <Each of={JOBS}>
        {(id) => <Text>{`${id()} holds ${JSON.stringify(stored()[id()].answers)}`}</Text>}
      </Each>
    </View>
  );
}

mount(() => <Window id="main">{LateDraft}</Window>);
