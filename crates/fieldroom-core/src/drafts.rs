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
        job_id: String,
        answers: Value,
        done: Saved,
    },
    Observe {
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
    /// That happens on the store's own thread. If it fails, everything asked of the store answers
    /// with the reason.
    pub fn open(path: impl Into<PathBuf>) -> Self {
        let (messages, inbox) = mpsc::channel();
        let observers = Arc::new(AtomicUsize::new(0));
        let path = path.into();
        let count = observers.clone();
        // Without a thread, the inbox goes, and every request answers `Closed`.
        let _ = thread::Builder::new()
            .name("fieldroom-store".into())
            .spawn(move || Worker::new(schema::open(&path), count).run(&inbox));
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
            job_id: job_id.into(),
            answers,
            done: Box::new(done),
        };
        if let Err(mpsc::SendError(Message::Save { done, .. })) = self.messages.send(message) {
            done(Err(StoreError::Closed));
        }
    }

    /// Calls `observer` with the draft of a job now, and again after each change that was
    /// committed, until the returned [`Observation`] is dropped.
    ///
    /// It runs on the store's thread, so it should only hand the update on.
    pub fn observe(
        &self,
        job_id: impl Into<String>,
        observer: impl Fn(DraftUpdate) + Send + 'static,
    ) -> Observation {
        let id = self.next_observer.fetch_add(1, Ordering::Relaxed);
        let message = Message::Observe {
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

struct Worker {
    connection: Result<Connection, StoreError>,
    observers: HashMap<u64, (String, Observer)>,
    count: Arc<AtomicUsize>,
}

impl Worker {
    fn new(connection: Result<Connection, StoreError>, count: Arc<AtomicUsize>) -> Self {
        Self {
            connection,
            observers: HashMap::new(),
            count,
        }
    }

    fn run(mut self, inbox: &mpsc::Receiver<Message>) {
        while let Ok(message) = inbox.recv() {
            match message {
                Message::Save {
                    job_id,
                    answers,
                    done,
                } => {
                    let saved = self.save(&job_id, &answers);
                    done(saved.clone());
                    if let Ok(draft) = saved {
                        self.tell(&draft);
                    }
                }
                Message::Observe {
                    id,
                    job_id,
                    observer,
                } => {
                    let now = self.read(&job_id);
                    self.observers.insert(id, (job_id, observer));
                    // Counted before it hears anything, so whoever it tells finds it counted.
                    self.recount();
                    (self.observers[&id].1)(now);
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
        let connection = self.connection.as_ref().map_err(Clone::clone)?;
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
        let connection = self.connection.as_ref().map_err(Clone::clone)?;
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
        for (job_id, observer) in self.observers.values() {
            if *job_id == draft.job_id {
                observer(Ok(Some(draft.clone())));
            }
        }
    }
}
