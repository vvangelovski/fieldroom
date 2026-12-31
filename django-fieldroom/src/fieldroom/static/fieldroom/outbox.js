// Experimental browser transport. One database per origin, workspace, actor and resource.
// Complete each IndexedDB transaction before reporting success to the screen.
class FieldroomOutbox {
  constructor(scope, stage, send, decide = flags => ({0:2,1:1,2:2,28:3,30:3}[flags] || 0)) {
    this.decide = decide;
    // A legacy string can still open the database for recovery, never for transport.
    const name = typeof scope === "string" ? scope : scope.name;
    if (!name) throw Error("Missing outbox scope");
    this.scope = Object.freeze({...scope});
    this.stage = stage;
    this.send = send;
    this.db = new Promise((resolve, reject) => {
      const open = indexedDB.open("fieldroom/" + name, 1);
      open.onupgradeneeded = () => open.result.createObjectStore("pending", {keyPath:"id"});
      open.onsuccess = () => resolve(open.result);
      open.onerror = () => reject(open.error);
    });
  }
  async access(method, value) {
    const db = await this.db;
    return new Promise((resolve, reject) => {
      const tx = db.transaction("pending", method === "getAll" ? "readonly" : "readwrite");
      const query = tx.objectStore("pending")[method](value);
      tx.oncomplete = () => resolve(query.result);
      tx.onabort = () => reject(tx.error);
    });
  }
  list() { return this.access("getAll"); }
  async updateOriginal(row, accepted) {
    // Network callbacks can yield to another tab or to manual recovery.
    const db = await this.db;
    return new Promise((resolve, reject) => {
      const tx = db.transaction("pending", "readwrite");
      const store = tx.objectStore("pending");
      const query = store.get(row.id);
      query.onsuccess = () => {
        const current = query.result;
        if (!current || current.intent !== row.intent || current.action !== row.action ||
            current.resource !== row.resource ||
            FieldroomOutbox.canonical(current.body) !== FieldroomOutbox.canonical(row.body)) {
          tx.abort();
          return;
        }
        if (accepted) store.delete(row.id);
        else store.put({...current, staged:true});
      };
      tx.oncomplete = () => resolve();
      tx.onabort = () => reject(tx.error || Error("Submission changed during delivery"));
    });
  }
  static canonical(value) {
    if (Array.isArray(value)) return "[" + value.map(v => this.canonical(v)).join(",") + "]";
    if (value && typeof value === "object" && Object.getPrototypeOf(value) === Object.prototype) {
      const keys = Object.keys(value).sort((a, b) => {
        const left = Array.from(a), right = Array.from(b);
        for (let i = 0; i < Math.min(left.length, right.length); i++) {
          const diff = left[i].codePointAt(0) - right[i].codePointAt(0);
          if (diff) return diff;
        }
        return left.length - right.length;
      });
      return "{" + keys.map(k => JSON.stringify(k) + ":" + this.canonical(value[k])).join(",") + "}";
    }
    if (value === null || ["boolean","string"].includes(typeof value) || Number.isSafeInteger(value))
      return JSON.stringify(value);
    throw Error("Unsupported command value");
  }
  static async digest(bytes) {
    const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
    return Array.from(hash, b => b.toString(16).padStart(2, "0")).join("");
  }
  static intent(row) {
    const text = this.canonical(["fieldroom.v1", row.resource, row.id, row.action, row.body]);
    return this.digest(new TextEncoder().encode(text));
  }
  checkTarget(row) {
    const {id, record, body} = row;
    const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
    if (![row.resource, body.workspace, body.account_id, id, row.action].every(s => typeof s === "string" && s) ||
        body.workspace !== this.scope.workspace || body.account_id !== this.scope.account_id ||
        row.resource !== this.scope.resource || !uuid.test(body.command_id) ||
        typeof body.incarnation !== "string" || !uuid.test(body.incarnation) ||
        body.incarnation !== record.incarnation || record.id !== id ||
        typeof body.base_revision !== "string" || !body.base_revision ||
        body.base_revision !== record.revision)
      throw Error("Unverified original record. Keep this submission for review.");
  }
  async save(record, action, answers, photo = null, version = 1) {
    const {workspace, account_id, resource} = this.scope;
    const item = structuredClone({id:String(record.id), record, action, photo, resource, body:{
      workspace, account_id,
      command_id:crypto.randomUUID(), action_version:version,
      incarnation:record.incarnation, base_revision:record.revision, answers
    }});
    this.checkTarget(item);
    if (photo) {
      const digest = await FieldroomOutbox.digest(await photo.arrayBuffer());
      if ("photos" in item.body.answers) throw Error("Photo answer already supplied");
      item.body.answers.photos = [digest];
    }
    item.intent = await FieldroomOutbox.intent(item);
    await this.access("add", item);
    return item;
  }
  async upload(row) {
    const digest = await FieldroomOutbox.digest(await row.photo.arrayBuffer());
    if (row.body.answers.photos?.[0] !== digest) throw Error("Photo changed");
    const patch = await this.stage(structuredClone(row));
    if (FieldroomOutbox.canonical({...row.body.answers, ...patch}) !== FieldroomOutbox.canonical(row.body.answers))
      throw Error("Upload answers changed. Keep this submission for review.");
  }
  async flush(item) {
    // Serialize retries across tabs. Never resurrect an old submission.
    return navigator.locks.request("fieldroom/" + item.body.command_id, async () => {
      const matches = (await this.list()).filter(x => x.body.command_id === item.body.command_id);
      if (matches.length > 1) throw Error("Ambiguous command id");
      const [row] = matches;
      if (!row) return;
      // Never fill legacy rows from a new snapshot, even after restart.
      this.checkTarget(row);
      if (row.intent !== item.intent || row.intent !== await FieldroomOutbox.intent(row))
        throw Error("Unverified command intent");
      let flags = row.staged ? 2 : row.photo ? 1 : 0;
      if (this.decide(flags) === 1) {
        await this.upload(row);
        row.staged = true;
        flags = 2;
        await this.updateOriginal(row, false);
      }
      if (this.decide(flags) !== 2) throw Error("Not ready");
      // Send only the prepared envelope. Keep the original file on disk until acceptance.
      const submit = () => this.send(structuredClone({...row, photo:null}));
      let receipt;
      try {
        receipt = await submit();
      } catch (error) {
        const code = error?.error?.code ?? error?.code;
        if (code !== "attachments_missing" || !row.staged || !row.photo) throw error;
        // One recovery attempt per flush. A changed answer requires human review.
        await this.upload(row);
        receipt = await submit();
      }
      flags |= 4;
      if (receipt.outcome === "accepted") flags |= 8;
      if (receipt.command_id === row.body.command_id && receipt.intent === row.intent) flags |= 16;
      if (this.decide(flags) !== 3 || ![28, 30].includes(flags))
        throw Error("Receipt mismatch");
      await this.updateOriginal(row, true);
    });
  }
}
