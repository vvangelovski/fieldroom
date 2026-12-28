// The form of one inspection. Rust owns what's stored; this owns what's being typed. It has the
// rules of ../../flutter/ui/lib/src/inspection.dart.
import { computed, effect, signal, Text, untracked, View } from "nsh";
import { Commands, type Form, type FormField, Forms } from "experiment-nsh";
import { Fieldroom } from "fieldroom-nsh";
import { Action, Choices, Field, Status } from "../../../../examples/inspections/src/ui";

type Values = Record<string, unknown>;
type Stored = { values?: Values; operation_version?: number; previous?: unknown };

const OUTCOMES: Record<string, string> = {
  queued: "Queued on device",
  uncertain: "Sent, without an answer yet",
  accepted: "Accepted by the server",
  stale: "The job changed meanwhile. Needs a review",
  revoked: "Not accepted: access was removed",
};

const isSupported = (field: FormField) => field.kind === "choice" || field.kind === "text";

/** Types like a person does, through the same code. Resolves with milliseconds. */
export type Measure = (key: string, text: string) => Promise<{ stored: number; shown: number }>;

export function Inspection(props: {
  jobId: string;
  form: Form;
  onRestored?: () => void;
  onMeasure?: (measure: Measure) => void;
}) {
  const values = signal<Values>({});
  const status = signal("Loading");
  const failed = signal(false);
  const check = signal<string | null>(null);
  const command = signal<string | null>(null);
  // Which version of the operation the answers are for. Null while there are none.
  const version = signal<number | null>(null);
  // The form that answers of an older version were given in.
  const older = signal<Form | null>(null);
  const needsReview = computed(() => version() !== null && version() !== props.form.operationVersion);
  const shown = computed(() => (needsReview() ? (older() ?? props.form) : props.form));
  const blocked = computed(() => needsReview() || shown().fields.some((field) => field.required && !isSupported(field)));

  // The answers that a new version of the form replaced.
  let previous: unknown;
  // Until what's stored has arrived nothing is saved: a draft with only what was typed meanwhile
  // would replace the other answers.
  let restored = false;
  // Counts what the person changed here. The answer to an older save says nothing about newer text.
  let edits = 0;
  let stop = () => {};

  // Keeps the form that's shown now, for when the server's next one is for another version.
  let last = props.form;
  effect(() => {
    const next = props.form;
    if (next.operationVersion !== last.operationVersion && untracked(version) === last.operationVersion) older.set(last);
    last = next;
    check.set(null);
  });

  const text = (key: string) => {
    const value = values()[key];
    return typeof value === "string" ? value : "";
  };

  const save = async () => {
    const edit = ++edits;
    version.set(shown().operationVersion);
    status.set("Draft, not saved yet");
    if (!restored) return; // restore() saves it. If reading failed, the way to try again stays.
    check.set(null);
    failed.set(false);
    let outcome = "Saved on device";
    let ok = true;
    try {
      await Fieldroom.saveDraft(props.jobId, {
        revision: shown().revision,
        operation_version: version(),
        values: values(),
        ...(previous ? { previous } : {}),
      });
    } catch (error) {
      ok = false;
      outcome = `Not saved: ${(error as Error).message}`;
    }
    if (edit !== edits) return;
    failed.set(!ok);
    status.set(outcome);
  };

  const change = (key: string, value: string) => {
    values.set({ ...values(), [key]: value });
    return save();
  };

  const restore = async (answers: Stored | undefined) => {
    // What the person typed since is newer than anything stored.
    if (restored && edits > 0) return;
    // Without an envelope it's from the app of milestone 0, whose form was version 1.
    const enveloped = answers?.values && typeof answers.operation_version === "number";
    const stored = (enveloped ? answers.values : answers) as Values | undefined;
    const storedVersion = enveloped ? answers!.operation_version! : 1;
    let old: Form | null | undefined;
    if (stored && storedVersion !== props.form.operationVersion) old = await Forms.cached(storedVersion).catch(() => null);
    if (restored && edits > 0) return;
    const typed = values();
    const early = !restored && edits > 0;
    if (!early) {
      values.set({ ...stored });
      version.set(stored ? storedVersion : null);
      previous = enveloped ? answers!.previous : undefined;
      older.set(old ?? null);
      status.set(
        !stored
          ? "Not started"
          : needsReview()
            ? `These answers are for version ${storedVersion} of the form. The server uses version ${props.form.operationVersion} now. Please review them.`
            : "Saved on device",
      );
    } else if (!old) {
      values.set({ ...stored, ...typed });
      previous = enveloped ? answers!.previous : undefined;
    } else {
      // Answers to two versions of the form are never mixed. The older ones stay in the draft.
      previous = { operation_version: storedVersion, values: stored };
    }
    failed.set(false);
    const first = !restored;
    restored = true;
    if (!first) return;
    if (early) save();
    props.onRestored?.();
  };

  const listen = () => {
    stop();
    // It stops by itself when this component goes.
    stop = Fieldroom.observeDraft(props.jobId, ({ draft, error }) => {
      if (!error) {
        restore(draft?.answers as Stored | undefined);
      } else if (!restored) {
        failed.set(true);
        status.set(`Can’t read the draft: ${error}`);
      }
    });
  };
  listen();

  // The person decided. The old answers stay in the draft, but nowhere among the new ones.
  const startAgain = () => {
    previous = { operation_version: version(), values: values() };
    values.set({});
    version.set(props.form.operationVersion);
    save();
  };

  // Only what the device can tell. Django decides.
  const review = () => {
    const missing = shown().fields.filter((field) => {
      if (!field.required) return false;
      const value = values()[field.key];
      return field.kind === "choice" ? !field.options.some((option) => option.value === value) : !value;
    });
    check.set(
      missing.length
        ? `Missing: ${missing.map((field) => field.label).join(", ")}`
        : "Complete on this device. The server hasn’t checked it.",
    );
    return !missing.length;
  };

  const tell = async (asked: Promise<string | null | undefined>) => {
    try {
      const outcome = await asked;
      command.set(outcome ? (OUTCOMES[outcome] ?? `Not accepted: ${outcome}`) : null);
    } catch (error) {
      command.set(`Not queued: ${(error as Error).message}`);
    }
  };
  tell(Commands.outcome(props.jobId));

  props.onMeasure?.(async (key, text) => {
    const start = performance.now();
    await change(key, text);
    const stored = performance.now() - start;
    await new Promise((done) => requestAnimationFrame(done));
    return { stored, shown: performance.now() - start };
  });

  return (
    <View class="gap-3">
      <Text class="text-lg font-medium text-foreground">{shown().title}</Text>
      <Each of={shown().fields} key={(field) => field.key}>
        {(field) => (
          <View class="gap-1">
            <If when={needsReview()}>
              <Text class="text-base text-foreground">
                {`${field().label}: ${field().options.find((option) => option.value === text(field().key))?.label ?? text(field().key)}`}
              </Text>
            </If>
            <If when={!needsReview() && field().kind === "choice"}>
              <If when={text(field().key) && !field().options.some((option) => option.value === text(field().key))}>
                <Text class="text-base text-foreground">
                  {`Your earlier answer “${text(field().key)}” is no longer offered. It’s kept until you choose again.`}
                </Text>
              </If>
              <Choices
                label={field().label}
                options={field().options}
                value={text(field().key)}
                onChange={(value) => change(field().key, value)}
              />
            </If>
            <If when={!needsReview() && field().kind === "text"}>
              <Field
                label={field().label}
                value={text(field().key)}
                maxLength={field().maxLength ?? 1000}
                onChange={(value) => change(field().key, value)}
              />
            </If>
            <If when={!isSupported(field())}>
              <Text class="text-base text-foreground">
                {`This app can’t show “${field().label}” (${field().kind}). Your other answers are kept.`}
              </Text>
            </If>
          </View>
        )}
      </Each>
      <Status>{status()}</Status>
      <If when={failed()}>
        <Action label="Save again" onPress={() => (restored ? save() : listen())} />
      </If>
      <If when={needsReview()}>
        <Action label="Start again with the new form" onPress={startAgain} />
      </If>
      <View class="flex-row flex-wrap gap-2">
        <If when={!blocked()}>
          <Action label="Check answers" onPress={review} />
          <Action label="Queue" onPress={() => review() && tell(Commands.queue(props.jobId, values()))} />
        </If>
        <Action label="Send queued" onPress={() => tell(Commands.send(props.jobId))} />
      </View>
      <If when={check()}>{(check) => <Status>{check()}</Status>}</If>
      <If when={command()}>{(command) => <Status>{command()}</Status>}</If>
    </View>
  );
}
