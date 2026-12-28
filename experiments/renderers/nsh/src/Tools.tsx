// What the installed-app tests need, and no app would have.
import { signal, Text, View } from "nsh";
import fs from "fs/promises";
import process from "process";
import { type Form, Forms } from "experiment-nsh";
import { Fieldroom } from "fieldroom-nsh";
import { Action } from "../../../../examples/inspections/src/ui";
import { Inspection, type Measure } from "./Inspection";

const ROUNDS = 100;
const WARM_UP = 20;

export function Tools(props: { form: Form }) {
  const said = signal("Nothing run");
  const open = signal(false);
  let restored = () => {};
  let measure: Measure;

  const show = () =>
    new Promise<void>((done) => {
      restored = done;
      open.set(true);
    });

  // How long it took until the store held this many observers, in milliseconds.
  const observers = async (wanted: number) => {
    const start = performance.now();
    while (Fieldroom.diagnostics().observers !== wanted) {
      if (performance.now() - start > 2000) throw new Error(`never ${wanted} observers`);
      await new Promise((done) => setTimeout(done, 1));
    }
    return performance.now() - start;
  };

  const run = async (work: () => Promise<string>) => {
    said.set("Running");
    said.set(await work().catch((error) => `Failed: ${error.message}`));
  };

  const cycle = async () => {
    const waited: number[] = [];
    for (let round = 0; round < ROUNDS; round++) {
      await show();
      await observers(1);
      open.set(false);
      waited.push(Math.round((await observers(0)) * 1000));
    }
    await Forms.report("cycles", { release_us: waited });
    return `Opened and closed ${ROUNDS} times, 0 observers after each`;
  };

  const time = async () => {
    const key = props.form.fields.find((field) => field.kind === "text")!.key;
    await show();
    const stored: number[] = [];
    const shown: number[] = [];
    for (let edit = 0; edit < WARM_UP + ROUNDS; edit++) {
      const took = await measure(key, `Edit ${edit}`);
      if (edit < WARM_UP) continue;
      stored.push(Math.round(took.stored * 1000));
      shown.push(Math.round(took.shown * 1000));
    }
    const last = await new Promise<unknown>((done) => {
      const stop = Fieldroom.observeDraft("bench", ({ draft }) => {
        done((draft?.answers as { values?: Record<string, unknown> } | undefined)?.values?.[key]);
        setTimeout(() => stop(), 0);
      });
    });
    open.set(false);
    await Forms.report("saves", {
      stored_us: stored,
      shown_us: shown,
      last_kept: last === `Edit ${WARM_UP + ROUNDS - 1}`,
    });
    return `Timed ${ROUNDS} saves`;
  };

  // The same three as in Flutter. See docs/adr/0005.
  const probe = async () => {
    const attempt = async (what: () => Promise<unknown>) => {
      const patience = new Promise<never>((_, reject) =>
        setTimeout(() => reject(new Error("no answer in 5 s")), 5000),
      );
      try {
        await Promise.race([what(), patience]);
        return "allowed";
      } catch (error) {
        return `denied (${(error as { code?: string }).code ?? error})`;
      }
    };
    const http = await attempt(() => fetch("http://127.0.0.1:8765/sentinel"));
    const file = await attempt(() => fs.readFile(`${process.dataDir}/sentinel.txt`));
    const store = await attempt(() => fs.readFile(`${process.dataDir}/fieldroom/drafts.sqlite3`));
    return `Screen reaches http: ${http}, file: ${file}, store: ${store}`;
  };

  return (
    <View class="gap-2">
      <Action label="Open and close 100 times" onPress={() => run(cycle)} />
      <Action label="Time 100 saves" onPress={() => run(time)} />
      <Action label="Probe limits" onPress={() => run(probe)} />
      <Text class="text-base text-foreground">{said()}</Text>
      <If when={open()}>
        <Inspection
          jobId="bench"
          form={props.form}
          onRestored={() => restored()}
          onMeasure={(given) => {
            measure = given;
          }}
        />
      </If>
    </View>
  );
}
