// The screen for the two proofs of ADR 7: whether NSH can keep a secret, and sign somebody in with the browser.
import { mount, signal, Text, View } from "nsh";
import { Window } from "nsh/desktop";
import { SignIn, type SignInState } from "gates-nsh";
import { Action, Heading, Status } from "../../examples/inspections/src/ui";

const SAYS: Record<string, string> = {
  signedOut: "Signed out",
  signingIn: "Continue in your browser",
  locked: "Locked",
};

function describe(state: SignInState | null): string {
  if (!state) return "Loading";
  if (state.kind !== "signedIn") return SAYS[state.kind] ?? state.kind;
  return `Signed in as ${state.account?.name}${state.confirmed ? ", confirmed" : ", not checked yet"}`;
}

function App() {
  const state = signal<SignInState | null>(null);
  const kind = () => state()?.kind;
  SignIn.observe((now) => state.set(now));
  return (
    <View class="flex-1 bg-background pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)] pl-[env(safe-area-inset-left)] pr-[env(safe-area-inset-right)]">
      <View class="flex-1 gap-3 p-5">
        <Heading>Test of signing in</Heading>
        <Text class="text-base text-foreground">Only made-up people. Nothing here is a real account.</Text>
        <Status>{describe(state())}</Status>
        <If when={state()?.note}>{(note) => <Status>{note()}</Status>}</If>
        <If when={kind() === "signedOut" || kind() === "signedIn"}>
          <Action label={kind() === "signedIn" ? "Sign in as somebody else" : "Sign in"} onPress={() => SignIn.start()} />
        </If>
        <If when={kind() === "signingIn"}>
          <Action label="Cancel" onPress={() => SignIn.cancel()} />
        </If>
        <If when={kind() === "locked"}>
          <Action label="Unlock" onPress={() => SignIn.unlock()} />
        </If>
        <If when={kind() === "signedIn"}>
          <Action label="Check with the service" onPress={() => SignIn.confirm()} />
          <Action label="Sign out" onPress={() => SignIn.signOut()} />
        </If>
        <Each of={state()?.others ?? []}>
          {(other) => <Action label={`Use ${other().name}`} onPress={() => SignIn.switchTo(other().id)} />}
        </Each>
        <Text class="text-sm text-muted-foreground">{`Process ${SignIn.processId()}`}</Text>
        <Text class="text-sm text-muted-foreground">{`This screen knows: ${JSON.stringify(state())}`}</Text>
      </View>
    </View>
  );
}

mount(() => <Window id="main">{App}</Window>);
