// The jobs of one technician from Django, with the form of examples/inspections, kept in the browser.
import { cleanup, mount, network, Picker, Scroll, signal, Text, View } from "nsh";
import { Inspection } from "../../../examples/inspections/src/Inspection";
import { Action, Heading, Status } from "../../../examples/inspections/src/ui";
import { addPhoto, onOverview, type Overview, overview, removePhotos, send, sync } from "./src/store";

function App() {
  const seen = signal<Overview>({ account: null, takenAt: null, jobs: [], waiting: 0 });
  const problem = signal("");
  const open = signal<string | null>(null);
  const attempt = async (work: () => Promise<unknown>) => {
    try {
      problem.set("");
      await work();
    } catch (reason) {
      problem.set((reason as Error).message);
    }
  };
  const read = () => attempt(async () => seen.set(await overview()));
  cleanup(onOverview(read));
  read();

  const job = () => seen().jobs.find((one) => one.id === open());
  const photo = (jobId: string) =>
    attempt(async () => {
      const [picked] = await Picker.pickImages({ maxDimension: 2048, quality: 0.85 });
      if (!picked) return;
      const bytes = Buffer.from(await picked.file.arrayBuffer());
      await addPhoto(jobId, picked.file.type, bytes.toString("base64"));
    });

  return (
    <Scroll class="flex-1 bg-background pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)]">
      <View class="gap-5 p-5">
        <Heading>My jobs</Heading>
        <Status>
          {`${network().online ? "Online" : "Offline"}. ${
            seen().waiting ? `${seen().waiting} not sent yet` : "Nothing waits to be sent"
          }`}
        </Status>
        <Text class="text-sm text-muted-foreground">
          {seen().takenAt
            ? `Development sign-in as ${seen().account}. Jobs as of ${seen().takenAt}`
            : "No jobs on this device yet"}
        </Text>
        <Action label="Sync now" onPress={() => attempt(sync)} />
        <If when={problem()}>
          <Status>{problem()}</Status>
        </If>
        <Each of={seen().jobs} key={(one) => one.id}>
          {(one) => (
            <Action
              label={`${one().asset}${
                one().command ? (one().command!.state === "waiting" ? " (not sent yet)" : " (refused)") : ""
              }`}
              onPress={() => open.set(open() === one().id ? null : one().id)}
            />
          )}
        </Each>
        <If when={job()}>
          <View class="gap-5">
            <Heading>{job()!.asset}</Heading>
            <If when={job()!.command?.state === "refused"}>
              <Status>{`The server refused it: ${job()!.command!.reason}. Your answers are kept.`}</Status>
            </If>
            <If when={job()!.command?.state !== "waiting"}>
              <View class="gap-5">
                <Inspection jobId={job()!.id} />
                <Action label="Add photo" onPress={() => photo(job()!.id)} />
                <If when={job()!.photos}>
                  <Action label="Remove photos" onPress={() => attempt(() => removePhotos(open()!))} />
                </If>
                <Action label="Send inspection" onPress={() => attempt(() => send(open()!))} />
              </View>
            </If>
            <Text class="text-sm text-muted-foreground">
              {`Photos on this device: ${job()!.photos}`}
            </Text>
          </View>
        </If>
      </View>
    </Scroll>
  );
}

mount(() => <App />);
