//! Drafts: answers somebody is still editing, one per job.

use std::{
    collections::HashMap,
    fmt,
    path::PathBuf,
    sync::{
        Arc,
        atomic::{AtomicU64, AtomicUsize, Ordering},
        mpsc,
    },
    thread,
    time::Instant,
};

use rusqlite::{Connection, OptionalExtension, params};
use serde_json::Value;

use crate::schema;

/// Answers as they were last saved for a job.
#[derive(Debug, Clone, PartialEq)]
pub struct Draft {
    /// The job's opaque id.
    pub job_id: String,
    /// The answers, as the form gave them.
    pub answers: Value,
    /// How many times this draft was saved. It only counts saves on this device, and has nothing
    /// to do with the revision of a record on the server.
    pub version: i64,
}

/// What an observer hears: the draft as stored, `None` without one, or why it can't be read.
pub type DraftUpdate = Result<Option<Draft>, StoreError>;

/// Why the store couldn't do something.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum StoreError {
    /// The database's folder or file can't be used.
    Open(String),
    /// A newer version of the app wrote this database.
    TooNew {
        /// The version of the schema in the file.
        found: u32,
        /// The newest version this app knows.
        supported: u32,
    },
    /// SQLite reported an error.
    Database(String),
    /// The store was closed.
    Closed,
}

impl fmt::Display for StoreError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Open(reason) => write!(f, "the store can't be opened: {reason}"),
            Self::TooNew { found, supported } => write!(
                f,
                "a newer app wrote this store (schema {found}, this app knows {supported})"
            ),
            Self::Database(reason) => write!(f, "the store failed: {reason}"),
            Self::Closed => f.write_str("the store is closed"),
        }
    }
}

impl std::error::Error for StoreError {}

impl From<rusqlite::Error> for StoreError {
    fn from(error: rusqlite::Error) -> Self {
        Self::Database(error.to_string())
    }
}

type Saved = Box<dyn FnOnce(Result<Draft, StoreError>) + Send>;
type Observer = Box<dyn Fn(DraftUpdate) + Send>;

enum Message {
    Save {
        asked: Instant,
        job_id: String,
        answers: Value,
        done: Saved,
    },
    Observe {
        asked: Instant,
        id: u64,
        job_id: String,
        observer: Observer,
    },
    Unobserve(u64),
    Close(mpsc::Sender<()>),
}

/// The drafts in one database.
///
/// One thread owns the connection and takes requests in the order they were made. So the last
/// thing somebody typed is what stays, and an observer misses nothing between its first update
/// and the next. No call here waits for the disk, which makes them safe on a thread that also
/// draws the screen.
///
/// Clones share the same thread. It ends when the last clone and the last [`Observation`] go, or
/// with [`close`](Self::close).
#[derive(Clone)]
pub struct DraftStore {
    messages: mpsc::Sender<Message>,
    observers: Arc<AtomicUsize>,
    next_observer: Arc<AtomicU64>,
}

impl DraftStore {
    /// Opens the database at `path`, which is made if needed.
    ///
    /// That happens on the store's own thread. If it fails, what was asked until then answers with
    /// the reason. What's asked later tries once more, so a store that was locked by something else
    /// works again as soon as it isn't. Nothing is tried without being asked.
    pub fn open(path: impl Into<PathBuf>) -> Self {
        let path = path.into();
        Self::start(move || schema::open(&path))
    }

    fn start(open: impl Fn() -> Result<Connection, StoreError> + Send + 'static) -> Self {
        let (messages, inbox) = mpsc::channel();
        let observers = Arc::new(AtomicUsize::new(0));
        let count = observers.clone();
        // Without a thread, the inbox goes, and every request answers `Closed`.
        let _ = thread::Builder::new()
            .name("fieldroom-store".into())
            .spawn(move || Worker::new(Box::new(open), count).run(&inbox));
        Self {
            messages,
            observers,
            next_observer: Arc::default(),
        }
    }

    /// Saves the draft of a job, replacing the one before.
    ///
    /// `done` runs on the store's thread, after the change is on the disk. Only then may a screen
    /// say that it's saved. Observers hear about it after `done`.
    pub fn save(
        &self,
        job_id: impl Into<String>,
        answers: Value,
        done: impl FnOnce(Result<Draft, StoreError>) + Send + 'static,
    ) {
        let message = Message::Save {
            asked: Instant::now(),
            job_id: job_id.into(),
            answers,
            done: Box::new(done),
        };
        if let Err(mpsc::SendError(Message::Save { done, .. })) = self.messages.send(message) {
            done(Err(StoreError::Closed));
        }
    }

    /// Calls `observer` with the draft of a job now, and again after each change that was
    /// committed, until the returned [`Observation`] is dropped. If the store couldn't be opened, it
    /// hears the reason, and the draft once a later request opened it.
    ///
    /// It runs on the store's thread, so it should only hand the update on.
    pub fn observe(
        &self,
        job_id: impl Into<String>,
        observer: impl Fn(DraftUpdate) + Send + 'static,
    ) -> Observation {
        let id = self.next_observer.fetch_add(1, Ordering::Relaxed);
        let message = Message::Observe {
            asked: Instant::now(),
            id,
            job_id: job_id.into(),
            observer: Box::new(observer),
        };
        if let Err(mpsc::SendError(Message::Observe { observer, .. })) = self.messages.send(message)
        {
            observer(Err(StoreError::Closed));
        }
        Observation {
            id,
            messages: self.messages.clone(),
        }
    }

    /// How many observers the store holds. For tests and diagnostics: a screen that's gone
    /// should leave none behind.
    pub fn observer_count(&self) -> usize {
        self.observers.load(Ordering::Acquire)
    }

    /// Finishes what was asked before, then closes the database. Waits for that.
    pub fn close(&self) {
        let (closed, wait) = mpsc::channel();
        if self.messages.send(Message::Close(closed)).is_ok() {
            // An error means that the thread is gone already.
            let _ = wait.recv();
        }
    }
}

impl fmt::Debug for DraftStore {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("DraftStore")
            .field("observers", &self.observer_count())
            .finish_non_exhaustive()
    }
}

/// Keeps an observer listening. Dropping it lets the observer go, and what it holds.
///
/// An update that's on its way at that moment may still arrive.
#[must_use = "the observer stops when this is dropped"]
pub struct Observation {
    id: u64,
    messages: mpsc::Sender<Message>,
}

impl Drop for Observation {
    fn drop(&mut self) {
        // An error means that the store is closed, and its observers are gone.
        let _ = self.messages.send(Message::Unobserve(self.id));
    }
}

impl fmt::Debug for Observation {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("Observation").field("id", &self.id).finish()
    }
}

struct Listener {
    job_id: String,
    observer: Observer,
    /// It heard why the store can't be opened, and not yet what's stored.
    waiting: bool,
}

struct Worker {
    open: Box<dyn Fn() -> Result<Connection, StoreError>>,
    /// The connection, or why there's none and since when.
    connection: Result<Connection, (StoreError, Instant)>,
    observers: HashMap<u64, Listener>,
    count: Arc<AtomicUsize>,
}

impl Worker {
    fn new(open: Box<dyn Fn() -> Result<Connection, StoreError>>, count: Arc<AtomicUsize>) -> Self {
        let mut worker = Self {
            connection: Err((StoreError::Closed, Instant::now())),
            open,
            observers: HashMap::new(),
            count,
        };
        worker.connect();
        worker
    }

    fn connect(&mut self) {
        self.connection = (self.open)().map_err(|error| (error, Instant::now()));
    }

    /// Tries again to open a store that couldn't be, for a request that was made after that.
    ///
    /// Each attempt can wait for seconds. One that was made earlier, while the last attempt was
    /// still waiting, shares its answer. Otherwise a queue of them would wait in turn.
    fn reconnect(&mut self, asked: Instant) {
        if !matches!(&self.connection, Err((_, failed)) if asked > *failed) {
            return;
        }
        self.connect();
        if self.connection.is_err() {
            return;
        }
        let waiting: Vec<u64> = self
            .observers
            .iter()
            .filter(|(_, listener)| listener.waiting)
            .map(|(id, _)| *id)
            .collect();
        for id in waiting {
            self.tell_now(id);
        }
    }

    fn connection(&self) -> Result<&Connection, StoreError> {
        self.connection.as_ref().map_err(|(error, _)| error.clone())
    }

    /// Tells one observer what's stored.
    fn tell_now(&mut self, id: u64) {
        let waiting = self.connection.is_err();
        let Some(listener) = self.observers.get_mut(&id) else {
            return;
        };
        listener.waiting = waiting;
        let listener = &self.observers[&id];
        (listener.observer)(self.read(&listener.job_id));
    }

    fn run(mut self, inbox: &mpsc::Receiver<Message>) {
        while let Ok(message) = inbox.recv() {
            match message {
                Message::Save {
                    asked,
                    job_id,
                    answers,
                    done,
                } => {
                    self.reconnect(asked);
                    let saved = self.save(&job_id, &answers);
                    done(saved.clone());
                    if let Ok(draft) = saved {
                        self.tell(&draft);
                    }
                }
                Message::Observe {
                    asked,
                    id,
                    job_id,
                    observer,
                } => {
                    self.reconnect(asked);
                    let listener = Listener {
                        job_id,
                        observer,
                        waiting: false,
                    };
                    self.observers.insert(id, listener);
                    // Counted before it hears anything, so whoever it tells finds it counted.
                    self.recount();
                    self.tell_now(id);
                }
                Message::Unobserve(id) => {
                    self.observers.remove(&id);
                    self.recount();
                }
                Message::Close(closed) => {
                    self.observers.clear();
                    self.recount();
                    drop(self.connection);
                    // Nobody may be waiting any more.
                    let _ = closed.send(());
                    return;
                }
            }
        }
    }

    fn recount(&self) {
        self.count.store(self.observers.len(), Ordering::Release);
    }

    fn save(&self, job_id: &str, answers: &Value) -> Result<Draft, StoreError> {
        let connection = self.connection()?;
        // Committed by hand, although it's one statement. Left to itself, SQLite would commit when
        // the statement is reset, where nobody looks at the error if the disk is full.
        let transaction = connection.unchecked_transaction()?;
        let version = transaction
            .prepare_cached(
                "INSERT INTO draft (job_id, answers, version) VALUES (?1, ?2, 1)
                 ON CONFLICT (job_id) DO UPDATE
                 SET answers = excluded.answers, version = version + 1
                 RETURNING version",
            )?
            .query_row(params![job_id, answers.to_string()], |row| row.get(0))?;
        transaction.commit()?;
        Ok(Draft {
            job_id: job_id.to_owned(),
            answers: answers.clone(),
            version,
        })
    }

    fn read(&self, job_id: &str) -> DraftUpdate {
        let connection = self.connection()?;
        let found: Option<(String, i64)> = connection
            .prepare_cached("SELECT answers, version FROM draft WHERE job_id = ?1")?
            .query_row([job_id], |row| Ok((row.get(0)?, row.get(1)?)))
            .optional()?;
        found
            .map(|(answers, version)| {
                Ok(Draft {
                    job_id: job_id.to_owned(),
                    answers: serde_json::from_str(&answers).map_err(|error| {
                        StoreError::Database(format!("the draft of {job_id} is damaged: {error}"))
                    })?,
                    version,
                })
            })
            .transpose()
    }

    fn tell(&self, draft: &Draft) {
        for listener in self.observers.values() {
            if listener.job_id == draft.job_id {
                (listener.observer)(Ok(Some(draft.clone())));
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use std::time::Duration;

    use serde_json::json;

    use super::*;

    const SOON: Duration = Duration::from_secs(10);

    fn locked() -> StoreError {
        StoreError::Database("database is locked".into())
    }

    /// A store whose attempts to open are the test's to end. The first channel says that one began,
    /// and the second whether it finds the store locked.
    fn scripted(path: PathBuf) -> (DraftStore, mpsc::Receiver<()>, mpsc::Sender<bool>) {
        let (began, attempts) = mpsc::channel();
        let (end, ending) = mpsc::channel();
        let store = DraftStore::start(move || {
            began.send(()).unwrap();
            match ending.recv_timeout(SOON).unwrap() {
                true => Err(locked()),
                false => schema::open(&path),
            }
        });
        (store, attempts, end)
    }

    #[test]
    fn a_store_is_only_opened_again_when_asked_and_once_for_all_that_waited() {
        let folder = tempfile::tempdir().unwrap();
        let (store, attempts, end) = scripted(folder.path().join("drafts.sqlite3"));
        let (answer, answers) = mpsc::channel();
        let save = |text: &str| {
            let answer = answer.clone();
            store.save("17", json!(text), move |saved| {
                answer.send(saved.map(|draft| draft.answers)).unwrap();
            });
        };
        let (hear, heard) = mpsc::channel();

        attempts.recv_timeout(SOON).unwrap();
        // All of these are made while the first attempt waits.
        let _observation = store.observe("17", move |update| {
            hear.send(update.map(|draft| draft.map(|draft| draft.answers)))
                .unwrap();
        });
        for text in ["a", "ab", "abc"] {
            save(text);
        }
        end.send(true).unwrap();
        for _ in 0..3 {
            assert_eq!(answers.recv_timeout(SOON).unwrap(), Err(locked()));
        }
        assert_eq!(heard.recv_timeout(SOON).unwrap(), Err(locked()));
        assert!(attempts.try_recv().is_err(), "nobody asked for a second");

        // One more request is one more attempt, also if that fails again.
        save("abcd");
        attempts.recv_timeout(SOON).unwrap();
        end.send(true).unwrap();
        assert_eq!(answers.recv_timeout(SOON).unwrap(), Err(locked()));

        save("abcde");
        attempts.recv_timeout(SOON).unwrap();
        end.send(false).unwrap();
        assert_eq!(answers.recv_timeout(SOON).unwrap(), Ok(json!("abcde")));
        // What was stored when it opened, then the save.
        assert_eq!(heard.recv_timeout(SOON).unwrap(), Ok(None));
        assert_eq!(heard.recv_timeout(SOON).unwrap(), Ok(Some(json!("abcde"))));

        save("abcdef");
        assert_eq!(answers.recv_timeout(SOON).unwrap(), Ok(json!("abcdef")));
        assert!(attempts.try_recv().is_err(), "it's open");
    }
}
