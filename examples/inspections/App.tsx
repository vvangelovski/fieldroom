// The screen of milestone 0: one inspection, whose draft is kept by Rust in SQLite.
import { mount, signal, View } from "nsh";
import { Window } from "nsh/desktop";
import { Diagnostics } from "./src/Diagnostics";
import { Inspection } from "./src/Inspection";
import { Action, Heading } from "./src/ui";

// Made up. The jobs come from a server in milestone 1.
const JOB = { id: "demo-17", asset: "Conveyor 4, east hall" };

function App() {
  const open = signal(true);
  return (
    <View class="flex-1 bg-background pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)] pl-[env(safe-area-inset-left)] pr-[env(safe-area-inset-right)]">
      <View class="flex-1 gap-5 p-5">
        <Heading>{JOB.asset}</Heading>
        <If when={open()}>
          <Inspection jobId={JOB.id} />
        </If>
        <Action
          label={open() ? "Close inspection" : "Open inspection"}
          onPress={() => open.update((now) => !now)}
        />
        <Diagnostics />
      </View>
    </View>
  );
}

mount(() => <Window id="main">{App}</Window>);
