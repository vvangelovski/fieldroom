//! The offline command experiment: a command is stored before anybody is told that it's queued,
//! is never changed, and is only called accepted because the server said so.
//!
//! This is as much of the design's outbox as it takes to compare Rust with Dart. It isn't one.

use std::{fmt, net::SocketAddr, path::Path, time::Duration};

use rusqlite::{Connection, OptionalExtension, params};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};

use crate::http;

/// What a person submits. Everything in it is fixed once it's queued.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Command {
    /// Made on the device. The server handles each once.
    pub id: String,
    /// Who submits it. Only they can send it.
    pub account: String,
    /// Where it belongs.
    pub workspace: String,
    /// What it's about.
    pub job: String,
    /// The revision of the job that the person saw.
    pub expected_revision: i64,
    /// The answers.
    pub answers: Value,
}

/// What's known about a command. Only `Queued` and `Uncertain` are ever sent.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Outcome {
    /// Stored here, and never sent.
    Queued,
    /// Sent, without an answer. It may have taken effect.
    Uncertain,
    /// The server has done it.
    Accepted,
    /// The job changed meanwhile. A person has to look at it.
    Stale,
    /// The account may not do this any more.
    Revoked,
    /// The server knows this id with other answers.
    IdReused,
    /// The server promised never to do it, or it was never sent.
    Cancelled,
}

impl Outcome {
    /// The name that's stored, and that the shared scenarios use.
    pub fn name(self) -> &'static str {
        match self {
            Self::Queued => "queued",
            Self::Uncertain => "uncertain",
            Self::Accepted => "accepted",
            Self::Stale => "stale",
            Self::Revoked => "revoked",
            Self::IdReused => "id_reused",
            Self::Cancelled => "cancelled",
        }
    }

    /// `None` for a name this app doesn't know, which decides nothing.
    fn named(name: &str) -> Option<Self> {
        serde_json::from_value(name.into()).ok()
    }
}

/// A command and what's known about it.
#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct Queued {
    /// As it was queued.
    pub command: Command,
    /// What's known.
    pub outcome: Outcome,
}

/// Why the queue couldn't do something.
#[derive(Debug, PartialEq, Eq)]
pub enum QueueError {
    /// This id is queued already, with something else in it.
    IdReused,
    /// SQLite reported an error, or holds what we can't read.
    Database(String),
}

impl fmt::Display for QueueError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::IdReused => f.write_str("id_reused"),
            Self::Database(reason) => write!(f, "the queue failed: {reason}"),
        }
    }
}

impl std::error::Error for QueueError {}

impl From<rusqlite::Error> for QueueError {
    fn from(error: rusqlite::Error) -> Self {
        Self::Database(error.to_string())
    }
}

/// The commands in one database. Its calls wait for the disk and the network, so they don't
/// belong on a thread that draws.
pub struct CommandQueue {
    connection: Connection,
    server: SocketAddr,
    timeout: Duration,
}

impl CommandQueue {
    /// Opens the queue at `path`, with the durability that `fieldroom-core` has for drafts.
    pub fn open(path: &Path, server: SocketAddr, timeout: Duration) -> Result<Self, QueueError> {
        if let Some(folder) = path.parent() {
            std::fs::create_dir_all(folder)
                .map_err(|error| QueueError::Database(error.to_string()))?;
        }
        let connection = Connection::open(path)?;
        connection.busy_timeout(Duration::from_secs(5))?;
        connection.pragma_update(None, "journal_mode", "WAL")?;
        connection.pragma_update(None, "synchronous", "FULL")?;
        connection.pragma_update(None, "fullfsync", true)?;
        connection.execute_batch(
            "CREATE TABLE IF NOT EXISTS command (
                position INTEGER PRIMARY KEY,
                id       TEXT NOT NULL UNIQUE,
                account  TEXT NOT NULL,
                body     TEXT NOT NULL,
                outcome  TEXT NOT NULL
            ) STRICT",
        )?;
        Ok(Self {
            connection,
            server,
            timeout,
        })
    }

    /// Stores a command. Once this returns it's queued, whatever happens to the app.
    pub fn queue(&mut self, command: &Command) -> Result<(), QueueError> {
        let transaction = self.connection.transaction()?;
        let known: Option<String> = transaction
            .query_row(
                "SELECT body FROM command WHERE id = ?1",
                [&command.id],
                |row| row.get(0),
            )
            .optional()?;
        match known {
            Some(body) if parse(&body)? == *command => return Ok(()),
            Some(_) => return Err(QueueError::IdReused),
            None => transaction.execute(
                "INSERT INTO command (id, account, body, outcome) VALUES (?1, ?2, ?3, 'queued')",
                params![command.id, command.account, json!(command).to_string()],
            )?,
        };
        Ok(transaction.commit()?)
    }

    /// All commands of an account, the oldest first.
    pub fn list(&self, account: &str) -> Result<Vec<Queued>, QueueError> {
        let mut statement = self.connection.prepare_cached(
            "SELECT body, outcome FROM command WHERE account = ?1 ORDER BY position",
        )?;
        let rows = statement.query_map([account], |row| {
            Ok((row.get::<_, String>(0)?, row.get::<_, String>(1)?))
        })?;
        rows.map(|row| {
            let (body, outcome) = row?;
            Ok(Queued {
                command: parse(&body)?,
                outcome: Outcome::named(&outcome)
                    .ok_or_else(|| QueueError::Database(format!("unknown outcome {outcome}")))?,
            })
        })
        .collect()
    }

    /// Sends what this account has queued, in order, and stops at the first that gets no answer.
    pub fn drain(&self, account: &str) -> Result<(), QueueError> {
        for queued in self.list(account)? {
            if !matches!(queued.outcome, Outcome::Queued | Outcome::Uncertain) {
                continue;
            }
            // Before it's sent: if the app ends now, it must not look as if it never was.
            self.record(&queued.command.id, Outcome::Uncertain)?;
            match self.ask("POST", "/commands", &json!(queued.command)) {
                Some(outcome) => {
                    self.record(&queued.command.id, outcome)?;
                    // Without access, the account's other commands would only be refused too.
                    if outcome == Outcome::Revoked {
                        break;
                    }
                }
                None => break,
            }
        }
        Ok(())
    }

    /// Asks what became of the uncertain ones. A receipt that's missing says nothing: the request
    /// may still be on its way.
    pub fn reconcile(&self, account: &str) -> Result<(), QueueError> {
        for Queued { command, outcome } in self.list(account)? {
            if outcome == Outcome::Uncertain {
                let path = format!(
                    "/receipts/{}/{}/{}",
                    command.account, command.workspace, command.id
                );
                if let Some(outcome) = self.ask("GET", &path, &Value::Null) {
                    self.record(&command.id, outcome)?;
                }
            }
        }
        Ok(())
    }

    /// Gives up a command. If it was sent, only the server can promise that it won't happen.
    pub fn cancel(&self, account: &str, id: &str) -> Result<(), QueueError> {
        for Queued { command, outcome } in self.list(account)? {
            if command.id != id {
                continue;
            }
            let answer = match outcome {
                Outcome::Queued => Some(Outcome::Cancelled),
                Outcome::Uncertain => self.ask("POST", "/cancellations", &json!(command)),
                _ => None,
            };
            if let Some(outcome) = answer {
                self.record(id, outcome)?;
            }
        }
        Ok(())
    }

    /// `None` means that nothing is known: no answer, or one this app doesn't understand.
    fn ask(&self, method: &str, path: &str, body: &Value) -> Option<Outcome> {
        let answer = http::request(
            self.server,
            method,
            path,
            body.to_string().as_bytes(),
            1024,
            self.timeout,
        )
        .ok()?;
        let body: Value = serde_json::from_slice(&answer.body).ok()?;
        match Outcome::named(body["outcome"].as_str()?)? {
            // Nothing a server may say.
            Outcome::Queued | Outcome::Uncertain => None,
            outcome => Some(outcome),
        }
    }

    fn record(&self, id: &str, outcome: Outcome) -> Result<(), QueueError> {
        let transaction = self.connection.unchecked_transaction()?;
        transaction.execute(
            "UPDATE command SET outcome = ?2 WHERE id = ?1",
            params![id, outcome.name()],
        )?;
        Ok(transaction.commit()?)
    }
}

fn parse(body: &str) -> Result<Command, QueueError> {
    serde_json::from_str(body)
        .map_err(|error| QueueError::Database(format!("a command is damaged: {error}")))
}
