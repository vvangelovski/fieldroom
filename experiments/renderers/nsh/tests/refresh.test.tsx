// What a widget test shows for the Flutter screens, in ../../flutter/ui/test.
import { expect, open, test } from "nsh/test";

test("a new form keeps the focus and the answers", async () => {
  const app = await open("./Refresh.tsx");
  await app.waitFor("Not started");
  await app.press("role:radio[Needs repair]");
  await app.type("label:Notes", "Replace belt");
  await app.waitFor("role:radio[Unable to access]");
  await app.waitFor("Saved on device");
  expect(app.value("label:Technician notes")).toBe("Replace belt");
  expect(app.accessibility("role:radio[Needs repair]")?.checked).toBe("true");
  // To what has the focus, and not to a control that's named.
  for (const key of ["n", "o", "w"]) await app.keyboard.press(key);
  await app.waitFor("Saved on device");
  expect(app.value("label:Technician notes")).toBe("Replace beltnow");
});
