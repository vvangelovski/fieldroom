// The screen with the real crate behind it: SQLite included, nothing is a stand-in.
import { expect, open, test } from "nsh/test";

test("a draft is kept when the inspection closes and opens again", async () => {
  const app = await open("../App.tsx");
  await app.waitFor("Not started");
  await app.press("role:radio[Needs repair]");
  await app.type("label:Notes", "Replace belt");
  await app.waitFor("Saved on device");

  await app.press("role:button[Close inspection]");
  await app.waitFor("label:Notes", { state: "gone" });
  await app.press("role:button[Open inspection]");
  await app.waitFor("Saved on device");
  expect(app.value("label:Notes")).toBe("Replace belt");
  const chosen = app.accessibility("role:radio[Needs repair]");
  expect(chosen?.checked).toBe("true");
});

test("a closed inspection leaves no observer behind", async () => {
  const app = await open("../App.tsx");
  await app.waitFor("Not started");
  const observers = async (count: number) => {
    await app.press("role:button[Check observers]");
    await app.waitFor(`text:/observers: ${count}$/`);
  };
  await observers(1);
  for (let round = 0; round < 5; round++) {
    await app.press("role:button[Close inspection]");
    await observers(0);
    await app.press("role:button[Open inspection]");
    await observers(1);
  }
});

test("every control has a role and a name", async () => {
  const app = await open("../App.tsx");
  await app.waitFor("Not started");
  for (const selector of [
    "role:header[Conveyor 4, east hall]",
    "role:radiogroup[Result]",
    "role:radio[Pass]",
    "role:radio[Needs repair]",
    "label:Notes",
    "role:status[Not started]",
    "role:button[Close inspection]",
    "role:button[Check observers]",
  ]) {
    expect(app.count(selector)).toBe(1);
  }
});
