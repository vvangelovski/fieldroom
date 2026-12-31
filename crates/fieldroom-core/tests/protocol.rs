//! The shared examples of the wire format, as far as the core has anything to do with them.
//!
//! It keeps answers below an opaque id, and nothing else of the protocol yet: no request, manifest, snapshot, error or
//! receipt is read here. Whatever reads them first gets its tests with these same files.

use std::{path::Path, sync::mpsc, time::Duration};

use fieldroom_core::{Draft, DraftStore};
use serde_json::{Value, json};

const SOON: Duration = Duration::from_secs(10);

fn example(name: &str) -> Value {
    let path = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../../protocol/v1")
        .join(name);
    serde_json::from_str(&std::fs::read_to_string(path).unwrap()).unwrap()
}

fn save(store: &DraftStore, id: &str, answers: &Value) {
    let (done, wait) = mpsc::channel();
    store.save(id, answers.clone(), move |saved| done.send(saved).unwrap());
    wait.recv_timeout(SOON).unwrap().unwrap();
}

fn read(store: &DraftStore, id: &str) -> Option<Draft> {
    let (heard, updates) = mpsc::channel();
    let _observation = store.observe(id, move |update| {
        let _ = heard.send(update);
    });
    updates.recv_timeout(SOON).unwrap().unwrap()
}

/// What a form of the manifest asks for and a command sends is what the device gives back after a restart, for each
/// record of the snapshot.
#[test]
fn the_answers_of_a_command_survive_a_restart() {
    let folder = tempfile::tempdir().unwrap();
    let path = folder.path().join("drafts.sqlite3");
    let answers = &example("command.json")["command"]["answers"];
    let snapshot = example("snapshot.json");
    let ids: Vec<_> = snapshot["records"]
        .as_array()
        .unwrap()
        .iter()
        .map(|record| record["id"].as_str().expect("an id is text"))
        .collect();
    assert!(ids.len() > 1, "one record can't be mixed up with another");

    let store = DraftStore::open(&path);
    for id in &ids {
        save(&store, id, &json!({"for": id, "answers": answers}));
    }
    store.close();

    let store = DraftStore::open(&path);
    for id in &ids {
        let draft = read(&store, id).unwrap();
        assert_eq!(draft.job_id, **id);
        assert_eq!(draft.answers, json!({"for": id, "answers": answers}));
    }
}

/// An id is compared for equality and nothing else. SQLite would call some of these the same number.
#[test]
fn ids_that_only_look_alike_are_different_records() {
    let folder = tempfile::tempdir().unwrap();
    let path = folder.path().join("drafts.sqlite3");
    let ids = [
        "17", "017", "17.0", " 17", "17 ", "+17", "a", "A", "é", "e\u{301}", "",
    ];
    let store = DraftStore::open(&path);
    for id in ids {
        save(&store, id, &json!(id));
    }
    store.close();

    let store = DraftStore::open(&path);
    for id in ids {
        let draft = read(&store, id).unwrap();
        assert_eq!((draft.answers, draft.version), (json!(id), 1), "{id:?}");
    }
}

/// Both wire examples refer to the same original record, even when a photo is retried.
#[test]
fn commands_bind_the_snapshot_incarnation() {
    let snapshot = example("snapshot.json");
    let records = &snapshot["records"];
    let identity = records[0]["incarnation"].as_str().unwrap();
    assert!(!identity.is_empty());
    assert_ne!(records[1]["incarnation"], identity);
    for name in ["command.json", "photos.json"] {
        let wire = example(name);
        assert_eq!(wire["command"]["incarnation"], identity);
        assert_eq!(wire["command"]["base_revision"], records[0]["revision"]);
    }
}
