// The form of one inspection. Rust owns what's stored; this owns what's being typed.
import { signal, View } from "nsh";
import { Fieldroom } from "fieldroom-nsh";
import { Choices, Field, Status } from "./ui";

const RESULTS = [
  { value: "pass", label: "Pass" },
  { value: "repair", label: "Needs repair" },
];

export function Inspection(props: { jobId: string }) {
  const result = signal<string | null>(null);
  const notes = signal("");
  const status = signal("Loading");
  // Counts what the person changed here. The answer to an older save says nothing about newer text.
  let edits = 0;

  // It stops by itself when this component goes.
  Fieldroom.observeDraft(props.jobId, ({ draft, error }) => {
    // What the person typed since is newer than anything stored.
    if (edits > 0) return;
    if (error) {
      status.set(`Can’t read the draft: ${error}`);
      return;
    }
    const answers = draft?.answers as { result?: string | null; notes?: string } | undefined;
    result.set(answers?.result ?? null);
    notes.set(answers?.notes ?? "");
    status.set(draft ? "Saved on device" : "Not started");
  });

  const save = async () => {
    const edit = ++edits;
    status.set("Draft, not saved yet");
    let outcome = "Saved on device";
    try {
      await Fieldroom.saveDraft(props.jobId, { result: result(), notes: notes() });
    } catch (error) {
      outcome = `Not saved: ${(error as Error).message}`;
    }
    if (edit === edits) status.set(outcome);
  };

  return (
    <View class="gap-5">
      <Choices
        label="Result"
        options={RESULTS}
        value={result()}
        onChange={(value) => {
          result.set(value);
          save();
        }}
      />
      <Field
        label="Notes"
        value={notes()}
        maxLength={1000}
        onChange={(value) => {
          notes.set(value);
          save();
        }}
      />
      <Status>{status()}</Status>
    </View>
  );
}
