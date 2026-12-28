// The store and the sync of the web check. It runs on the page, and the app reaches it through `host`.
// It stands where fieldroom-core stands in the native app, and is only as complete as the check needs.
const API = "/fieldroom/v1/";
// Only works against the example's development site, with made-up data.
const HEADERS = { Authorization: "Bearer development-ana" };

const wait = (request) =>
  new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });

let opened;
function database() {
  opened ??= new Promise((resolve, reject) => {
    const request = indexedDB.open("fieldroom", 1);
    request.onupgradeneeded = () => {
      const db = request.result;
      db.createObjectStore("meta");
      db.createObjectStore("drafts", { keyPath: "jobId" });
      db.createObjectStore("commands", { keyPath: "jobId" });
      db.createObjectStore("photos", { autoIncrement: true }).createIndex("jobId", "jobId");
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  }).catch((error) => {
    opened = undefined;
    throw error;
  });
  return opened;
}

/** Runs `work` in one transaction, and resolves once it's committed. "strict" asks for the disk. */
async function transact(stores, work) {
  const db = await database();
  const transaction = db.transaction(stores, "readwrite", { durability: "strict" });
  const done = new Promise((resolve, reject) => {
    transaction.oncomplete = resolve;
    transaction.onabort = () => reject(transaction.error ?? new Error("the browser stopped the change"));
  });
  done.catch(() => {});
  let result;
  try {
    result = await work((name) => transaction.objectStore(name));
  } catch (error) {
    try {
      transaction.abort();
    } catch {
      // It ended already.
    }
    throw error;
  }
  await done;
  return result;
}

const get = async (store, key) => wait((await database()).transaction(store).objectStore(store).get(key));

async function request(path, options = {}) {
  const response = await fetch(API + path, {
    ...options,
    headers: { ...HEADERS, ...options.headers },
    signal: AbortSignal.timeout(20_000),
  });
  let body;
  try {
    body = await response.json();
  } catch {
    // Something between the app and Django answered.
  }
  return { ok: response.ok && body !== undefined, status: response.status, body };
}

export async function createHost(player) {
  // Without it, the browser may delete everything when the disk gets full. It may say no.
  navigator.storage?.persist?.().catch(() => false);
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("./sw.js").catch((error) => console.error("no offline start:", error));
  }
  const changed = () => player.hostEvent("store.overviewChanged", null);

  /** Sends what waits, then fetches the jobs. One tab at a time. */
  const sync = () => navigator.locks.request("fieldroom-sync", send);
  async function send() {
    const commands = await wait((await database()).transaction("commands").objectStore("commands").getAll());
    for (const { jobId, state, command } of commands) {
      if (state !== "waiting") continue;
      const answer = await request(`resources/jobs/${encodeURIComponent(jobId)}/actions/inspect`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(command),
      });
      if (answer.ok) {
        await transact(["commands", "drafts"], (store) => {
          store("commands").delete(jobId);
          store("drafts").delete(jobId);
        });
      } else if (answer.status === 429 || answer.status >= 500 || answer.status === 401) {
        // It's uncertain if it was done, so the same command goes again later.
        throw new Error(`the server answered ${answer.status}`);
      } else {
        const reason = answer.body?.error?.code ?? `status ${answer.status}`;
        await transact(["commands"], (store) =>
          store("commands").put({ jobId, state: "refused", reason, command }),
        );
      }
      changed();
    }
    const [manifest, snapshot] = [await request("manifest"), await request("resources/jobs")];
    if (!manifest.ok || !snapshot.ok) throw new Error("the server didn't send the jobs");
    await transact(["meta"], (store) => {
      store("meta").put(manifest.body, "manifest");
      store("meta").put(snapshot.body, "jobs");
    });
    changed();
  }
  const quietly = () => sync().catch((error) => console.warn("sync:", error.message));
  addEventListener("online", quietly);
  document.addEventListener("visibilitychange", () => document.visibilityState === "visible" && quietly());
  quietly();

  const functions = {
    "store.readDraft": async ({ jobId }) => (await get("drafts", jobId)) ?? null,
    "store.saveDraft": async ({ jobId, answers }) =>
      transact(["drafts"], async (store) => {
        const before = await wait(store("drafts").get(jobId));
        const draft = { jobId, answers, version: (before?.version ?? 0) + 1 };
        store("drafts").put(draft);
        return draft;
      }),
    "store.addPhoto": async ({ jobId, type, base64 }) => {
      const bytes = Uint8Array.from(atob(base64), (character) => character.charCodeAt(0));
      await transact(["photos"], (store) => void store("photos").add({ jobId, type, bytes }));
      changed();
    },
    "store.send": async ({ jobId }) => {
      await transact(["meta", "drafts", "commands"], async (store) => {
        const jobs = await wait(store("meta").get("jobs"));
        const manifest = await wait(store("meta").get("manifest"));
        const job = jobs.records.find((one) => one.id === jobId);
        const action = manifest.resources[0].actions.find((one) => one.key === "inspect");
        const draft = await wait(store("drafts").get(jobId));
        if (!job) throw new Error("this job isn't yours any more");
        if (!draft?.answers.result) throw new Error("Choose a result first");
        // The draft stays until the server accepted the command.
        store("commands").put({
          jobId,
          state: "waiting",
          command: {
            command_id: crypto.randomUUID(),
            base_revision: job.revision,
            action_version: action.version,
            answers: draft.answers,
          },
        });
      });
      changed();
      quietly();
    },
    "store.sync": sync,
    "store.overview": async () => {
      const all = (await database()).transaction(["meta", "commands", "photos"]);
      const [snapshot, commands] = await Promise.all([
        wait(all.objectStore("meta").get("jobs")),
        wait(all.objectStore("commands").getAll()),
      ]);
      const photos = all.objectStore("photos").index("jobId");
      const records = snapshot?.records ?? [];
      const counts = await Promise.all(records.map((record) => wait(photos.count(record.id))));
      return {
        account: snapshot?.account.label ?? null,
        takenAt: snapshot?.taken_at ?? null,
        waiting: commands.filter((one) => one.state === "waiting").length,
        jobs: records.map((record, index) => {
          const command = commands.find((one) => one.jobId === record.id);
          return {
            id: record.id,
            asset: record.values.asset_label,
            photos: counts[index],
            command: command ? { state: command.state, reason: command.reason } : null,
          };
        }),
      };
    },
  };
  return {
    call(name, args) {
      if (!Object.hasOwn(functions, name)) throw new Error(`no host function ${name}`);
      return functions[name](args);
    },
  };
}
