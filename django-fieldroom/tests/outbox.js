// Load after outbox.js on an isolated secure test origin. Await testOutbox().
async function testOutbox() {
  const scope = "test/" + crypto.randomUUID();
  const record = {id:"17", revision:"17", incarnation:crypto.randomUUID()};
  const original = record.incarnation;
  let stages = 0;
  const sent = [];
  const open = () => new FieldroomOutbox(scope, async row => {
    stages++;
    row.body.incarnation = crypto.randomUUID();
    return {photos:["synthetic"]};
  }, async row => {
    sent.push(JSON.stringify(row.body));
    if (sent.length === 1) throw Error("lost reply");
    return {outcome:"accepted", command_id:row.body.command_id};
  });
  function check(value) {
    if (!value) throw Error("Outbox regression");
  }
  async function rejects(work, reason) {
    try { await work; } catch (error) {
      check(error.message.includes(reason));
      return;
    }
    throw Error("Expected refusal");
  }
  let box = open();
  try {
    const item = await box.save(record, "inspect", {notes:"keep"}, new Blob(["x"]));
    record.incarnation = crypto.randomUUID();
    await rejects(box.flush(item), "lost reply");
    (await box.db).close();
    box = open();
    await box.flush((await box.list())[0]);
    check(stages === 1 && sent.length === 2 && sent[0] === sent[1]);
    check(JSON.parse(sent[0]).incarnation === original && !(await box.list()).length);
    delete item.body.incarnation;
    delete item.record.incarnation;
    await rejects(box.save(item.record, "inspect", {}), "Unverified");
    await box.access("add", item);
    (await box.db).close();
    box = open();
    await rejects(box.flush(item), "Unverified");
    const [held] = await box.list();
    check(held.body.answers.notes === "keep" && held.photo.size === 1);
    check(stages === 1 && sent.length === 2);
    held.body.incarnation = original;
    held.record.incarnation = crypto.randomUUID();
    await box.access("put", held);
    await rejects(box.flush(held), "Unverified");
    check(stages === 1 && sent.length === 2);
  } finally {
    (await box.db).close();
    indexedDB.deleteDatabase("fieldroom/" + scope);
  }
}
