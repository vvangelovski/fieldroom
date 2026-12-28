// Candidate A: a form from the server, in NSH. The controls are those of examples/inspections.
import { mount, Scroll, signal, Text, View } from "nsh";
import { Window } from "nsh/desktop";
import { type Form, Forms } from "experiment-nsh";
import { Diagnostics } from "../../../examples/inspections/src/Diagnostics";
import { Action, Heading } from "../../../examples/inspections/src/ui";
import { Inspection } from "./src/Inspection";
import { Tools } from "./src/Tools";

// Made up, as in examples/inspections.
const JOBS = [
  { id: "demo-17", asset: "Conveyor 4, east hall" },
  { id: "demo-18", asset: "Pump 2, boiler room" },
];

function App() {
  const form = signal<Form | null>(null);
  const message = signal("Looking for a form");
  const job = signal(JOBS[0]);
  const open = signal(true);
  const tools = signal(false);
  let reported = false;

  const reload = async () => {
    try {
      const next = await Forms.refresh();
      form.set(next);
      message.set(`Form ${next.revision}, from the server`);
    } catch (error) {
      const reason = (error as Error).message;
      message.set(form() ? `Form ${form()!.revision} stays: ${reason}` : `No form: ${reason}`);
    }
  };
  // The last form that worked. The server is only asked by itself if there never was one.
  Forms.cached().then(
    (cached) => {
      if (!cached) return reload();
      form.set(cached);
      message.set(`Form ${cached.revision}, from this device`);
    },
    (error) => message.set(`No form: ${error.message}`),
  );
  const restored = () => {
    if (reported) return;
    reported = true;
    requestAnimationFrame(() => Forms.report("ready", {}).catch(() => {}));
  };

  return (
    <View class="flex-1 bg-background pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)] pl-[env(safe-area-inset-left)] pr-[env(safe-area-inset-right)]">
      {/* By default the first tap after typing only puts the keyboard away. */}
      <Scroll class="flex-1" keyboardShouldPersistTaps="handled">
        <View class="gap-3 p-4">
        <Heading>{job().asset}</Heading>
        <If when={form()}>
          <If when={tools()} else={
            <If when={open()}>
              {/* A row by its key, so another job gets a form of its own. */}
              <Each of={[job().id]}>{(id) => <Inspection jobId={id()} form={form()!} onRestored={restored} />}</Each>
            </If>
          }>
            <Tools form={form()!} />
          </If>
        </If>
        <View class="flex-row flex-wrap gap-2">
          <Action label={open() ? "Close inspection" : "Open inspection"} onPress={() => open.update((now) => !now)} />
          <Action label="Other job" onPress={() => job.set(job() === JOBS[0] ? JOBS[1] : JOBS[0])} />
          <Action label="Reload form" onPress={reload} />
          <Action label={tools() ? "Close tools" : "Test tools"} onPress={() => tools.update((now) => !now)} />
        </View>
        <Diagnostics />
        <Text class="text-sm text-foreground">{message()}</Text>
        <Text class="text-sm text-foreground">{`Build ${Forms.buildId()}`}</Text>
        </View>
      </Scroll>
    </View>
  );
}

mount(() => <Window id="main">{App}</Window>);
