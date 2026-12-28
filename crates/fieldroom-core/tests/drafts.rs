//! What a screen can rely on: the order of saves, what observers hear, and what's still there
//! after the app was killed.

use std::{
    io::{BufRead, BufReader},
    path::Path,
    process::{Command, Stdio},
    sync::mpsc::{self, Receiver},
    time::Duration,
};

use fieldroom_core::{Draft, DraftStore, DraftUpdate, Observation, StoreError};
use serde_json::{Value, json};

const SOON: Duration = Duration::from_secs(10);

fn save(store: &DraftStore, job_id: &str, answers: Value) -> Result<Draft, StoreError> {
    let (done, wait) = mpsc::channel();
    store.save(job_id, answers, move |saved| done.send(saved).unwrap());
    wait.recv_timeout(SOON).expect("an answer to the save")
}

fn observe(store: &DraftStore, job_id: &str) -> (Observation, Receiver<DraftUpdate>) {
    let (heard, updates) = mpsc::channel();
    let observation = store.observe(job_id, move |update| {
        let _ = heard.send(update);
    });
    (observation, updates)
}

fn next(updates: &Receiver<DraftUpdate>) -> Option<Draft> {
    updates.recv_timeout(SOON).expect("an update").unwrap()
}

/// What's stored now, as a new observer hears it.
fn read(store: &DraftStore, job_id: &str) -> Option<Draft> {
    next(&observe(store, job_id).1)
}

#[test]
fn a_draft_is_there_after_opening_the_store_again() {
    let folder = tempfile::tempdir().unwrap();
    let path = folder.path().join("made/on/demand/drafts.sqlite3");
    let answers = json!({"result": "repair", "notes": "Каиш 皮带 \"loose\"\n"});

    let store = DraftStore::open(&path);
    assert_eq!(read(&store, "17"), None);
    save(&store, "17", answers.clone()).unwrap();
    store.close();

    let draft = read(&DraftStore::open(&path), "17").unwrap();
    assert_eq!(draft.answers, answers);
    assert_eq!(draft.version, 1);
}

#[test]
fn the_last_of_many_quick_saves_stays() {
    let folder = tempfile::tempdir().unwrap();
    let store = DraftStore::open(folder.path().join("drafts.sqlite3"));
    for typed in 1..=200 {
        store.save("17", json!(typed), |saved| {
            saved.unwrap();
        });
    }
    // The observer comes after them in the queue.
    let draft = read(&store, "17").unwrap();
    assert_eq!((draft.answers, draft.version), (json!(200), 200));
}

#[test]
fn an_observer_hears_only_its_job_and_nothing_once_dropped() {
    let folder = tempfile::tempdir().unwrap();
    let store = DraftStore::open(folder.path().join("drafts.sqlite3"));
    let (observation, updates) = observe(&store, "17");
    assert_eq!(next(&updates), None);
    assert_eq!(store.observer_count(), 1);

    save(&store, "18", json!("another job")).unwrap();
    save(&store, "17", json!("mine")).unwrap();
    assert_eq!(next(&updates).unwrap().answers, json!("mine"));

    drop(observation);
    save(&store, "17", json!("unheard")).unwrap();
    assert_eq!(store.observer_count(), 0);
    // Disconnected and not just empty: the store let go of the closure and all it held.
    assert_eq!(updates.try_recv(), Err(mpsc::TryRecvError::Disconnected));
}

#[test]
fn a_closed_store_says_so() {
    let folder = tempfile::tempdir().unwrap();
    let store = DraftStore::open(folder.path().join("drafts.sqlite3"));
    let (_observation, _updates) = observe(&store, "17");
    store.close();
    store.close();
    assert_eq!(store.observer_count(), 0);
    assert_eq!(save(&store, "17", json!(1)), Err(StoreError::Closed));
    let (_observation, updates) = observe(&store, "17");
    assert_eq!(updates.recv().unwrap(), Err(StoreError::Closed));
}

#[test]
fn a_store_that_cannot_be_opened_answers_with_the_reason() {
    let folder = tempfile::tempdir().unwrap();
    let file = folder.path().join("a-file");
    std::fs::write(&file, "").unwrap();
    let store = DraftStore::open(file.join("drafts.sqlite3"));
    let Err(StoreError::Open(reason)) = save(&store, "17", json!(1)) else {
        panic!("saved below a file");
    };
    assert!(reason.contains("a-file"), "{reason}");
}

#[test]
fn a_store_of_a_newer_app_is_left_alone() {
    let folder = tempfile::tempdir().unwrap();
    let path = folder.path().join("drafts.sqlite3");
    let store = DraftStore::open(&path);
    save(&store, "17", json!("kept")).unwrap();
    store.close();
    let version = |to: Option<u32>| -> u32 {
        let file = rusqlite::Connection::open(&path).unwrap();
        if let Some(to) = to {
            file.pragma_update(None, "user_version", to).unwrap();
        }
        file.pragma_query_value(None, "user_version", |row| row.get(0))
            .unwrap()
    };
    let supported = version(None);
    version(Some(99));

    let store = DraftStore::open(&path);
    let expected = StoreError::TooNew {
        found: 99,
        supported,
    };
    assert_eq!(save(&store, "17", json!("lost")), Err(expected));
    store.close();

    version(Some(supported));
    let draft = read(&DraftStore::open(&path), "17").unwrap();
    assert_eq!(draft.answers, json!("kept"));
}

#[test]
fn a_damaged_draft_is_an_error_until_it_is_saved_again_and_the_others_stay() {
    let folder = tempfile::tempdir().unwrap();
    let path = folder.path().join("drafts.sqlite3");
    let store = DraftStore::open(&path);
    for job_id in ["17", "18"] {
        save(&store, job_id, json!({"notes": job_id})).unwrap();
    }
    rusqlite::Connection::open(&path)
        .unwrap()
        .execute("UPDATE draft SET answers = '{' WHERE job_id = '17'", [])
        .unwrap();

    let Err(StoreError::Database(reason)) = observe(&store, "17")
        .1
        .recv_timeout(SOON)
        .expect("an update")
    else {
        panic!("a damaged draft was read");
    };
    assert!(
        reason.starts_with("the draft of 17 is damaged: "),
        "{reason}"
    );
    assert_eq!(read(&store, "18").unwrap().answers, json!({"notes": "18"}));

    save(&store, "17", json!("again")).unwrap();
    let draft = read(&store, "17").unwrap();
    assert_eq!((draft.answers, draft.version), (json!("again"), 2));
}

/// Another process that writes: SQLite's own lock, held until it's dropped.
fn write_lock(path: &Path) -> rusqlite::Connection {
    let other = rusqlite::Connection::open(path).unwrap();
    other.execute_batch("BEGIN IMMEDIATE").unwrap();
    other
}

/// Takes as long as the store waits for the lock, which is the time that people get.
#[test]
fn a_store_locked_while_it_opens_works_once_the_lock_is_gone() {
    let folder = tempfile::tempdir().unwrap();
    let path = folder.path().join("drafts.sqlite3");
    let store = DraftStore::open(&path);
    save(&store, "17", json!("before")).unwrap();
    store.close();

    let lock = write_lock(&path);
    let store = DraftStore::open(&path);
    let (_observation, updates) = observe(&store, "17");
    let Err(StoreError::Database(reason)) = updates.recv_timeout(SOON).unwrap() else {
        panic!("read below the lock");
    };
    assert!(reason.contains("locked"), "{reason}");
    drop(lock);

    // The same store in the same process, asked again.
    assert_eq!(read(&store, "17").unwrap().answers, json!("before"));
    // Who heard the failure hears what is stored too, without asking.
    assert_eq!(next(&updates).unwrap().answers, json!("before"));
    assert_eq!(save(&store, "17", json!("after")).unwrap().version, 2);
    store.close();
    assert_eq!(
        read(&DraftStore::open(&path), "17").unwrap().answers,
        json!("after")
    );
}

const CHILD: &str = "FIELDROOM_TEST_STORE";

/// Not a test by itself: `killing_the_app_loses_nothing_it_called_saved` runs it as a process.
#[test]
fn save_until_killed() {
    let Ok(path) = std::env::var(CHILD) else {
        return;
    };
    let store = DraftStore::open(path);
    for number in 1..=u64::MAX {
        save(&store, "17", json!(number)).unwrap();
        println!("saved {number}");
    }
}

#[test]
fn killing_the_app_loses_nothing_it_called_saved() {
    let folder = tempfile::tempdir().unwrap();
    let path = folder.path().join("drafts.sqlite3");
    let mut last = 0;
    // Each round goes on with the files that the killed one left.
    for wait_for in [1, 7, 40] {
        last = kill_after(&path, wait_for);
        let draft = read(&DraftStore::open(&path), "17").unwrap();
        let stored = draft.answers.as_i64().unwrap();
        // One more than it said is possible: killed between the commit and saying so.
        assert!(
            stored == last || stored == last + 1,
            "said {last}, stored {stored}"
        );
    }
    assert!(last >= 40);
}

/// Runs `save_until_killed`, kills it once it said `wait_for`, and returns the last it said.
fn kill_after(path: &Path, wait_for: i64) -> i64 {
    let mut app = Command::new(std::env::current_exe().unwrap())
        .args(["--exact", "save_until_killed", "--nocapture"])
        .env(CHILD, path)
        .stdout(Stdio::piped())
        .spawn()
        .unwrap();
    let mut said = BufReader::new(app.stdout.take().unwrap())
        .lines()
        .map_while(Result::ok)
        // The test harness writes on the same line as the first one.
        .filter_map(|line| line.split_once("saved ")?.1.parse::<i64>().ok());
    said.find(|number| *number == wait_for).unwrap();
    app.kill().unwrap(); // SIGKILL: nothing of the app runs any more.
    app.wait().unwrap();
    // What it had written to the pipe before it was killed counts too.
    said.last().unwrap_or(wait_for)
}
