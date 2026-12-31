// Load after outbox.js on an isolated secure test origin. Await testOutbox().
async function testOutbox() {
  const scope = {name:"test/" + crypto.randomUUID(), workspace:"default", account_id:"7", resource:"jobs"};
  const record = {id:"17", revision:"17", incarnation:crypto.randomUUID()};
  const original = record.incarnation;
  let stages = 0;
  const sent = [];
  const open = () => new FieldroomOutbox(scope, async row => {
    stages++;
    row.body.incarnation = crypto.randomUUID();
    return {photos:row.body.answers.photos};
  }, async row => {
    sent.push(JSON.stringify(row.body));
    if (sent.length === 1) throw Error("lost reply");
    return {outcome:"accepted", command_id:row.body.command_id, intent:row.intent};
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
    check(await FieldroomOutbox.intent({resource:"jobs", id:"17", action:"inspect", body:{
      workspace:"default", account_id:"7", command_id:"74f54bc7-a280-4f97-9da7-63d7d51908a8",
      incarnation:"04a9efaf-917b-4c63-99cc-b9a8b7b1a142", base_revision:"17", action_version:1,
      answers:{result:"repair",notes:"Replace belt"}
    }}) === "0fc9023f9294bb39d8ee9b0a5fb92e9e346b76da58f9eb97604423b5ed5c8d3a");
    const item = await box.save(record, "inspect", {notes:"keep"}, new Blob(["x"]));
    record.incarnation = crypto.randomUUID();
    await rejects(box.flush(item), "lost reply");
    check((await box.list())[0].photo.size === 1);
    (await box.db).close();
    box = open();
    await box.flush((await box.list())[0]);
    check(stages === 1 && sent.length === 2 && sent[0] === sent[1]);
    check(JSON.parse(sent[0]).incarnation === original && !(await box.list()).length);
    // Cleanup can remove a successfully staged photo before POST succeeds.
    let digest = "first";
    let puts = 0;
    const posts = [];
    box.stage = async row => {
      check(row.photo.size === 1);
      puts++;
      return {photos:digest === "first" ? row.body.answers.photos : [digest]};
    };
    box.send = async row => {
      posts.push(JSON.stringify(row.body));
      if (posts.length <= 2) throw Object.assign(Error("expired"), {code:"attachments_missing"});
      return {outcome:"accepted", command_id:row.body.command_id, intent:row.intent};
    };
    const again = await box.save(record, "inspect", {}, new Blob(["y"]));
    await rejects(box.flush(again), "expired");
    check(puts === 2 && posts.length === 2 && (await box.list())[0].photo.size === 1);
    await box.flush(again);
    check(posts.every(body => body === posts[0]) && !(await box.list()).length);

    const mismatch = await box.save(record, "inspect", {}, new Blob(["z"]));
    box.send = async () => {
      digest = "different";
      throw Object.assign(Error("expired"), {code:"attachments_missing"});
    };
    await rejects(box.flush(mismatch), "changed");
    const [saved] = await box.list();
    check(saved.photo.size === 1 && saved.body.answers.photos[0] === mismatch.body.answers.photos[0]);
    await box.access("delete", saved.id);
    const wrong = await box.save(record, "inspect", {notes:"mine"});
    box.send = async row => ({outcome:"accepted", command_id:row.body.command_id, intent:item.intent});
    await rejects(box.flush(wrong), "Receipt mismatch");
    wrong.body.answers.notes = "changed";
    await box.access("put", wrong);
    await rejects(box.flush(wrong), "Unverified");
    await box.access("delete", wrong.id);
    const old = await box.save(record, "inspect", {notes:"before"});
    box.send = async row => {
      await box.access("delete", row.id);
      await box.save(record, "inspect", {notes:"replacement"});
      return {outcome:"accepted", command_id:row.body.command_id, intent:row.intent};
    };
    await rejects(box.flush(old), "changed");
    check((await box.list())[0].body.answers.notes === "replacement");
    await box.access("delete", old.id);
    box.stage = box.send = () => { throw Error("Unexpected transport"); };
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
    indexedDB.deleteDatabase("fieldroom/" + scope.name);
  }
}
