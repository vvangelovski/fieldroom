// Uses the packaged web app in Chromium against the real Django example: without a network and without a server, with a
// killed browser, a lost answer and a job that changed meanwhile. README.md says how to run it.
import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";

const { chromium } = createRequire(import.meta.url)("playwright");
const here = import.meta.dirname;
const [site, python = "python3", pictures] = process.argv.slice(2);
const folder = mkdtempSync(join(tmpdir(), "fieldroom-web-"));
const PORT = 8765;
const project = resolve(here, "../../examples/inspections-server");
const env = {
  ...process.env,
  PYTHONPATH: `${join(here, "server")}:${project}`,
  DJANGO_SETTINGS_MODULE: "web_settings",
  FIELDROOM_WEB_SITE: resolve(site),
  FIELDROOM_WEB_DB: join(folder, "db.sqlite3"),
};
const django = (...args) => execFileSync(python, ["-m", "django", ...args], { env, encoding: "utf8" });
const shell = (code) => {
  const lines = django("shell", "-c", `import json\nfrom jobs.models import *\n${code}`).trim().split("\n");
  return JSON.parse(lines.at(-1));
};
const inspections = () =>
  shell(
    "rows = Inspection.objects.order_by('pk').values_list('work_order__asset_label', 'result', 'notes')\nprint(json.dumps(list(rows)))",
  );

let server;
async function startServer() {
  server = spawn(python, ["-m", "django", "runserver", "--noreload", String(PORT)], { env, stdio: "ignore" });
  for (let tries = 0; tries < 100; tries++) {
    try {
      await fetch(`http://localhost:${PORT}/`);
      return;
    } catch {
      await sleep(100);
    }
  }
  throw new Error("Django didn't start");
}
async function stopServer() {
  const ended = new Promise((done) => server.once("exit", done));
  server.kill();
  await ended;
}

let context;
let page;
const errors = [];
async function openApp() {
  context = await chromium.launchPersistentContext(join(folder, "profile"), {
    viewport: { width: 390, height: 844 },
    deviceScaleFactor: 2,
    isMobile: true,
    hasTouch: true,
  });
  page = context.pages()[0] ?? (await context.newPage());
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto(`http://localhost:${PORT}/`);
}
async function killBrowser() {
  // SIGKILL for every process of this profile, so nothing gets a chance to write.
  const closed = new Promise((done) => context.once("close", done));
  execFileSync("pkill", ["-9", "-f", join(folder, "profile")]);
  await closed;
}
const sees = (text) => page.getByText(text).first().waitFor({ timeout: 15_000 });
const press = (name) => page.getByRole("button", { name }).first().tap();
const picture = async (name) => pictures && (await page.screenshot({ path: join(pictures, `${name}.png`) }));
const step = (text) => console.log(`ok  ${text}`);

async function fillIn(asset, notes) {
  await press(asset);
  await sees("Not started");
  await page.getByRole("radio", { name: "Needs repair" }).tap();
  await page.getByRole("textbox", { name: "Notes" }).fill(notes);
  await sees("Saved on device");
}

/** A picture as large as a phone's, with enough in it that it doesn't compress to nothing. */
async function makePhoto() {
  const base64 = await page.evaluate(async () => {
    const canvas = new OffscreenCanvas(4032, 3024);
    const drawing = canvas.getContext("2d");
    const pixels = drawing.createImageData(4032, 3024);
    const words = new Uint32Array(pixels.data.buffer);
    for (let i = 0; i < words.length; i++) words[i] = 0xff000000 | (Math.imul(i, 2654435761) & 0x3f3f3f);
    drawing.putImageData(pixels, 0, 0);
    const blob = await canvas.convertToBlob({ type: "image/jpeg", quality: 0.9 });
    return new Uint8Array(await blob.arrayBuffer()).toBase64();
  });
  return Buffer.from(base64, "base64");
}

try {
  if (pictures) mkdirSync(pictures, { recursive: true });
  django("migrate", "-v0");
  django("demo");
  await startServer();

  await openApp();
  await sees("Pump 3");
  await page.evaluate(() => navigator.serviceWorker.ready.then(() => {}));
  step("the jobs of ana came from Django");
  await context.close();
  await stopServer();

  const began = performance.now();
  await openApp();
  await sees("Pump 3");
  const took = ((performance.now() - began) / 1000).toFixed(1);
  await context.setOffline(true);
  await sees("Offline. Nothing waits to be sent");
  step(`the app starts again with the server gone (${took} s, with the start of the browser)`);

  await fillIn("Pump 3", "Replace belt");
  const photo = await makePhoto();
  const chooser = page.waitForEvent("filechooser");
  await press("Add photo");
  await (await chooser).setFiles({ name: "belt.jpg", mimeType: "image/jpeg", buffer: photo });
  await sees("Photos on this device: 1");
  const kept = await page.evaluate(async () => {
    const db = await new Promise((done) => (indexedDB.open("fieldroom").onsuccess = (event) => done(event.target.result)));
    const [one] = await new Promise(
      (done) => (db.transaction("photos").objectStore("photos").getAll().onsuccess = (event) => done(event.target.result)),
    );
    db.close();
    const image = await createImageBitmap(new Blob([one.bytes], { type: one.type }));
    return { width: image.width, height: image.height, size: one.bytes.length };
  });
  assert.deepEqual([kept.width, kept.height], [2048, 1536]);
  const mb = (size) => `${(size / 1e6).toFixed(1)} MB`;
  step(`a photo of 12 megapixels (${mb(photo.length)}) is kept, scaled to 2048 pixels (${mb(kept.size)})`);
  await picture("offline-draft");
  await press("Send inspection");
  await sees("1 not sent yet");
  await press("Pump 3");
  await fillIn("Boiler 1", "Valve leaks");
  await press("Send inspection");
  await sees("2 not sent yet");
  await press("Boiler 1");
  await fillIn("Lift, north side", "Only a draft");
  await picture("offline-waiting");

  await killBrowser();
  await openApp();
  await sees("2 not sent yet");
  await press("Lift, north side");
  await sees("Saved on device");
  assert.equal(await page.getByRole("textbox", { name: "Notes" }).inputValue(), "Only a draft");
  await press("Lift, north side");
  await press("Pump 3");
  await sees("Photos on this device: 1");
  await press("Pump 3");
  step("two inspections, a draft and the photo are there after the browser was killed, still without a server");

  // The dispatcher changes a job meanwhile, and the answer to the other one gets lost on its way back.
  shell(
    "from jobs.services import reassign\nj = WorkOrder.objects.get(asset_label='Boiler 1')\nreassign(job=j, technician=j.technician)\nprint(1)",
  );
  let lost = 0;
  await context.route("**/actions/inspect", async (route) => {
    if (route.request().postData().includes("Replace belt") && !lost++) {
      await route.fetch();
      await route.abort("connectionreset");
    } else await route.continue();
  });
  await startServer();
  await press("Sync now");
  await sees("Failed to fetch");
  assert.equal(lost, 1);
  assert.equal(inspections().length, 1);
  await sees("2 not sent yet");
  step("an answer got lost: Django did it, and the app still says that it isn't sent");

  await press("Sync now");
  await sees("Nothing waits to be sent");
  await sees("Boiler 1 (refused)");
  await page.getByRole("button", { name: "Pump 3" }).waitFor({ state: "detached", timeout: 15_000 });
  assert.deepEqual(inspections(), [["Pump 3", "repair", "Replace belt"]]);
  step("sent again, Django did it once, and the job left the list");

  await press("Boiler 1");
  await sees("The server refused it: stale_revision");
  assert.equal(await page.getByRole("textbox", { name: "Notes" }).inputValue(), "Valve leaks");
  await picture("conflict");
  step("the job that changed meanwhile was refused, and the answers are still there");
  await press("Send inspection");
  await page.getByRole("button", { name: "Boiler 1" }).waitFor({ state: "detached", timeout: 15_000 });
  assert.deepEqual(inspections()[1], ["Boiler 1", "repair", "Valve leaks"]);
  step("sent again by the person, it was accepted");
  assert.deepEqual(errors, []);
  await context.close();
} catch (error) {
  await page?.screenshot({ path: join(tmpdir(), "fieldroom-web-failed.png") }).catch(() => {});
  console.error("page errors:", errors);
  throw error;
} finally {
  server?.kill();
  await context?.close().catch(() => {});
  rmSync(folder, { recursive: true, force: true, maxRetries: 5 });
}
