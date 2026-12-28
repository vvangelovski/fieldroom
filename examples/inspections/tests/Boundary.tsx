// Not a part of the app: a screen that tries what screens may not do.
import { mount, signal, Text, View } from "nsh";
import { Window } from "nsh/desktop";
import fs from "fs/promises";
import process from "process";

async function attempt(what: () => Promise<unknown>): Promise<string> {
  try {
    await what();
    return "allowed";
  } catch (error) {
    return (error as { code?: string }).code ?? String(error);
  }
}

function Boundary() {
  const http = signal("?");
  const file = signal("?");
  attempt(() => fetch("https://example.org/")).then(http.set);
  attempt(() => fs.readFile(`${process.dataDir}/fieldroom/drafts.sqlite3`)).then(file.set);
  return (
    <View>
      <Text>{`http: ${http()}`}</Text>
      <Text>{`file: ${file()}`}</Text>
    </View>
  );
}

mount(() => <Window id="main">{Boundary}</Window>);
