//! The queue as a command line, for `tests/offline.py`, which runs the same scenarios against
//! this and against the one in Dart. Prints what the account has, as JSON.
//!
//!     commands <database> <server> <account> queue|list|drain|reconcile|cancel [command]

use std::{path::Path, time::Duration};

use renderer_experiment::{Command, CommandQueue};
use serde_json::json;

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let arguments: Vec<String> = std::env::args().skip(1).collect();
    let [database, server, account, what, rest @ ..] = arguments.as_slice() else {
        return Err("give the database, the server, the account and what to do".into());
    };
    let mut queue =
        CommandQueue::open(Path::new(database), server.parse()?, Duration::from_secs(1))?;
    let command = || -> Result<Command, Box<dyn std::error::Error>> {
        Ok(serde_json::from_str(
            rest.first().ok_or("give the command")?,
        )?)
    };
    let done = match what.as_str() {
        "queue" => queue.queue(&command()?),
        "drain" => queue.drain(account),
        "reconcile" => queue.reconcile(account),
        "cancel" => queue.cancel(account, &command()?.id),
        _ => Ok(()),
    };
    let error = done.err().map(|error| error.to_string());
    println!(
        "{}",
        json!({"error": error, "commands": queue.list(account)?})
    );
    Ok(())
}
