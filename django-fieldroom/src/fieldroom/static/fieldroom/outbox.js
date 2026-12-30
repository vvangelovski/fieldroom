// Experimental browser transport. One database per origin, workspace, actor and resource.
// Complete each IndexedDB transaction before reporting success to the screen.
class FieldroomOutbox {
  constructor(scope, stage, send, decide = flags => ({0:2,1:1,2:2,28:3,30:3}[flags] || 0)) {
    this.decide = decide;
    if (!scope) throw Error("Missing outbox scope");
    this.stage = stage;
    this.send = send;
    this.db = new Promise((resolve, reject) => {
      const open = indexedDB.open("fieldroom/" + scope, 1);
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
  checkTarget(row) {
    const {id, record, body} = row;
    const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
    if (typeof body.incarnation !== "string" || !uuid.test(body.incarnation) ||
        body.incarnation !== record.incarnation || record.id !== id ||
        typeof body.base_revision !== "string" || !body.base_revision ||
        body.base_revision !== record.revision)
      throw Error("Unverified original record. Keep this submission for review.");
  }
  async save(record, action, answers, photo = null, version = 1) {
    const item = {id:String(record.id), record, action, photo, body:{
      command_id:crypto.randomUUID(), action_version:version,
      incarnation:record.incarnation, base_revision:record.revision, answers
    }};
    this.checkTarget(item);
    await this.access("add", item);
    return item;
  }
  async flush(item) {
    // Serialize retries across tabs. Never resurrect an old submission.
    return navigator.locks.request("fieldroom/" + item.body.command_id, async () => {
      const row = (await this.list()).find(x => x.body.command_id === item.body.command_id);
      if (!row) return;
      // Never fill legacy rows from a new snapshot, even after restart.
      this.checkTarget(row);
      let flags = row.staged ? 2 : row.photo ? 1 : 0;
      if (this.decide(flags) === 1) {
        const patch = await this.stage(structuredClone(row));
        Object.assign(row.body.answers, patch);
        row.staged = true;
        flags = 2;
        await this.access("put", row);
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
        const patch = await this.stage(structuredClone(row));
        if (JSON.stringify({...row.body.answers, ...patch}) !== JSON.stringify(row.body.answers))
          throw Error("Upload answers changed. Keep this submission for review.");
        receipt = await submit();
      }
      flags |= 4;
      if (receipt.outcome === "accepted") flags |= 8;
      if (receipt.command_id === row.body.command_id) flags |= 16;
      if (this.decide(flags) !== 3 || ![28, 30].includes(flags))
        throw Error("Receipt mismatch");
      await this.access("delete", row.id);
    });
  }
}
