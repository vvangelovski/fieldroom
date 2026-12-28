// What somebody does before the stored draft has arrived. The test decides when it does, so nothing here depends on time.
import { expect, open, test } from "nsh/test";

const FIRST = 'job-1 holds {"result":"repair","notes":"Belt is worn"}';
const SECOND = 'job-2 holds {"result":"pass","notes":"Second job"}';

test("nothing can be typed or chosen before the draft is there, and nothing is lost", async () => {
  const app = await open("./LateDraft.tsx");
  await app.waitFor("Loading");
  // A person who doesn't wait. The form refuses, whether the test's own step says so or not.
  await app.type("label:Notes", "Hurry").catch(() => {});
  await app.press("role:radio[Pass]").catch(() => {});
  await app.waitFor(`text:${FIRST}`);
  expect(app.enabled("label:Notes")).toBe(false);
  expect(app.value("label:Notes")).toBe("");

  await app.press("role:button[Answer job-1]");
  await app.waitFor("Saved on device");
  expect(app.value("label:Notes")).toBe("Belt is worn");
  expect(app.accessibility("role:radio[Needs repair]")?.checked).toBe("true");

  // The newest edit stays, also if it only takes something away.
  await app.type("label:Notes", "!");
  await app.waitFor('text:job-1 holds {"result":"repair","notes":"Belt is worn!"}');
  await app.clear("label:Notes");
  await app.waitFor('text:job-1 holds {"result":"repair","notes":""}');
  // An answer that was on its way says nothing about what was typed since.
  await app.type("label:Notes", "New");
  await app.press("role:button[Answer job-1]");
  expect(app.value("label:Notes")).toBe("New");

  await app.press("role:button[Close or open]");
  await app.press("role:button[Close or open]");
  await app.waitFor("Loading");
  await app.press("role:button[Answer job-1]");
  await app.waitFor("Saved on device");
  expect(app.value("label:Notes")).toBe("New");
});

test("a late answer for the job before changes nothing in this one", async () => {
  const app = await open("./LateDraft.tsx");
  await app.waitFor("Loading");
  await app.press("role:button[Other job]");
  await app.press("role:button[Answer job-1]");
  await app.waitFor("Loading");
  expect(app.value("label:Notes")).toBe("");

  await app.press("role:button[Answer job-2]");
  await app.waitFor("Saved on device");
  expect(app.value("label:Notes")).toBe("Second job");
  await app.press("role:button[Answer job-1]");
  expect(app.value("label:Notes")).toBe("Second job");

  await app.type("label:Notes", ".");
  await app.waitFor('text:job-2 holds {"result":"pass","notes":"Second job."}');
  await app.waitFor(`text:${FIRST}`);

  // Back again: the first job's own answers, and not what the second one had.
  await app.press("role:button[Other job]");
  await app.waitFor("Loading");
  expect(app.value("label:Notes")).toBe("");
  await app.press("role:button[Answer job-1]");
  await app.waitFor("Saved on device");
  expect(app.value("label:Notes")).toBe("Belt is worn");
});

test("a draft that can't be read can be asked for again, and isn't replaced meanwhile", async () => {
  const app = await open("./LateDraft.tsx");
  await app.press("role:button[Fail job-1]");
  await app.waitFor("text:/Can’t read the draft: database is locked/");
  await app.type("label:Notes", "Hurry").catch(() => {});
  await app.waitFor(`text:${FIRST}`);
  await app.waitFor(`text:${SECOND}`);
  expect(app.value("label:Notes")).toBe("");

  await app.press("role:button[Try again]");
  await app.press("role:button[Answer job-1]");
  await app.waitFor("Saved on device");
  expect(app.value("label:Notes")).toBe("Belt is worn");
});
