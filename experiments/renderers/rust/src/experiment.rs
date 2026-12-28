//! What an app of the comparison needs besides its drafts, below one folder. A and B both use it.

use std::{
    net::SocketAddr,
    path::Path,
    sync::{Mutex, PoisonError},
    time::Duration,
};

use serde_json::Value;

use crate::{Command, CommandQueue, Forms, Outcome, QueueError};

/// The local test server, seen from the app. An Android device reaches it with `adb reverse`.
const SERVER: &str = "127.0.0.1:8765";
/// Everybody in the experiment is this made-up person.
const ACCOUNT: &str = "ana";

/// The forms, and the offline command experiment with one command for each job.
pub struct Experiment {
    /// Where the screens get their forms.
    pub forms: Forms,
    queue: Mutex<Result<CommandQueue, String>>,
}

impl Experiment {
    /// Keeps everything in `folder`. Opens a database, so it doesn't belong on a drawing thread.
    pub fn open(folder: &Path) -> Self {
        let server: SocketAddr = SERVER.parse().expect("a constant address");
        let queue = CommandQueue::open(
            &folder.join("commands.sqlite3"),
            server,
            Duration::from_secs(2),
        );
        Self {
            forms: Forms::new(folder, server),
            queue: Mutex::new(queue.map_err(|error| error.to_string())),
        }
    }

    /// Queues the command of a job. What's known about it once it's stored.
    pub fn queue(&self, job_id: &str, answers: Value) -> Result<String, String> {
        let command = Command {
            id: id(job_id),
            account: ACCOUNT.into(),
            workspace: "main".into(),
            job: job_id.into(),
            expected_revision: 1,
            answers,
        };
        self.with(|queue| {
            queue.queue(&command)?;
            Ok(outcome(queue, job_id)?
                .unwrap_or(Outcome::Queued)
                .name()
                .into())
        })
    }

    /// Sends what's queued. What's known about the job's command afterwards.
    pub fn send(&self, job_id: &str) -> Result<Option<String>, String> {
        self.with(|queue| {
            queue.drain(ACCOUNT)?;
            Ok(outcome(queue, job_id)?.map(|outcome| outcome.name().into()))
        })
    }

    /// What's known about the job's command, `None` without one.
    pub fn outcome(&self, job_id: &str) -> Result<Option<String>, String> {
        self.with(|queue| Ok(outcome(queue, job_id)?.map(|outcome| outcome.name().into())))
    }

    fn with<T>(
        &self,
        work: impl FnOnce(&mut CommandQueue) -> Result<T, QueueError>,
    ) -> Result<T, String> {
        let mut queue = self.queue.lock().unwrap_or_else(PoisonError::into_inner);
        let queue = queue.as_mut().map_err(|reason| reason.clone())?;
        work(queue).map_err(|error| error.to_string())
    }
}

fn id(job_id: &str) -> String {
    format!("c-{job_id}")
}

fn outcome(queue: &CommandQueue, job_id: &str) -> Result<Option<Outcome>, QueueError> {
    let id = id(job_id);
    let all = queue.list(ACCOUNT)?;
    Ok(all
        .into_iter()
        .find(|one| one.command.id == id)
        .map(|one| one.outcome))
}
