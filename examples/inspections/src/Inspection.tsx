// The form of one inspection. Rust owns what's stored; this owns what's being typed.
import { cleanup, effect, signal, untracked, View } from "nsh";
import { Fieldroom } from "fieldroom-nsh";
import { Action, Choices, Field, Status } from "./ui";

const RESULTS = [
  { value: "pass", label: "Pass" },
  { value: "repair", label: "Needs repair" },
];

/** What this screen needs of the store. The tests of a late answer bring their own. */
export type Drafts = Pick<typeof Fieldroom, "observeDraft" | "saveDraft">;

export function Inspection(props: { jobId: string; drafts?: Drafts }) {
  const drafts = props.drafts ?? Fieldroom;
  const result = signal<string | null>(null);
  const notes = signal("");
  const status = signal("Loading");
  // What the person can do next. Until the stored answers are here there's nothing to change: an
  // edit made before that would replace answers that nobody has seen.
  const state = signal<"loading" | "unreadable" | "ready" | "unsaved">("loading");
  const editable = () => state() === "ready" || state() === "unsaved";
  // Counts up with each edit and each job. The answer to an older save says nothing about newer text.
  let edits = 0;

  /** Reads the draft of a job and listens to it. Returns what ends that. */
  const listen = (jobId: string) => {
    const before = ++edits;
    let current = true;
    result.set(null);
    notes.set("");
    state.set("loading");
    status.set("Loading");
    const stop = drafts.observeDraft(jobId, ({ draft, error }) => {
      // An answer may have been on its way when another job was opened, or when the person typed.
      if (!current || edits !== before) return;
      if (error) {
        state.set("unreadable");
        status.set(`Can’t read the draft: ${error}`);
        return;
      }
      const answers = draft?.answers as { result?: string | null; notes?: string } | undefined;
      result.set(answers?.result ?? null);
      notes.set(answers?.notes ?? "");
      state.set("ready");
      status.set(draft ? "Saved on device" : "Not started");
    });
    return () => {
      current = false;
      stop();
    };
  };

  let stop = () => {};
  effect(() => {
    const jobId = props.jobId;
    untracked(() => {
      stop = listen(jobId);
    });
    cleanup(() => stop());
  });
  const readAgain = () => {
    stop();
    stop = listen(props.jobId);
  };

  const save = async () => {
    const edit = ++edits;
    status.set("Draft, not saved yet");
    let error: string | undefined;
    try {
      await drafts.saveDraft(props.jobId, { result: result(), notes: notes() });
    } catch (reason) {
      error = (reason as Error).message;
    }
    if (edit !== edits) return;
    state.set(error ? "unsaved" : "ready");
    status.set(error ? `Not saved: ${error}` : "Saved on device");
  };

  // A key pressed just before the controls were disabled can still arrive.
  const change = (edit: () => void) => {
    if (!editable()) return;
    edit();
    save();
  };

  return (
    <View class="gap-5">
      <Choices
        label="Result"
        options={RESULTS}
        value={result()}
        disabled={!editable()}
        onChange={(value) => change(() => result.set(value))}
      />
      <Field
        label="Notes"
        value={notes()}
        maxLength={1000}
        disabled={!editable()}
        onChange={(value) => change(() => notes.set(value))}
      />
      <Status>{status()}</Status>
      <If when={state() === "unreadable"}>
        <Action label="Try again" onPress={readAgain} />
      </If>
      <If when={state() === "unsaved"}>
        <Action label="Save again" onPress={save} />
      </If>
    </View>
  );
}
