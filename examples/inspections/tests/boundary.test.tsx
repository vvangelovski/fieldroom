// "capabilities": {} in nsh.json is what keeps screens away from the network and the store's file.
import { open, test } from "nsh/test";

test("a screen reaches neither the network nor the store's file", async () => {
  const app = await open("./Boundary.tsx");
  await app.waitFor("http: ERR_ACCESS_DENIED");
  await app.waitFor("file: ERR_ACCESS_DENIED");
});
