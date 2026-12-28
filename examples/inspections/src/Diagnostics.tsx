// What the exit test of milestone 0 reads: a new process, and no observer left behind.
import { signal, Text, View } from "nsh";
import { Fieldroom } from "fieldroom-nsh";
import { Action } from "./ui";

export function Diagnostics() {
  const line = signal("Not checked");
  const check = () => {
    const { observers, processId } = Fieldroom.diagnostics();
    line.set(`Process ${processId}, observers: ${observers}`);
  };
  return (
    <View class="gap-2">
      <Action label="Check observers" onPress={check} />
      <Text testID="diagnostics" class="text-sm text-muted-foreground">
        {line()}
      </Text>
    </View>
  );
}
