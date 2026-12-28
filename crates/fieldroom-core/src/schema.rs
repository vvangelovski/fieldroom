//! The database's schema and its settings.

use std::{path::Path, time::Duration};

use rusqlite::Connection;

use crate::StoreError;

/// Each entry moves the schema up by one version. Never edit one that was released: add another.
const MIGRATIONS: &[&str] = &["CREATE TABLE draft (
        job_id   TEXT PRIMARY KEY NOT NULL,
        answers  TEXT NOT NULL,
        version  INTEGER NOT NULL
    ) STRICT;"];

/// Opens the database at `path`, making it and its folder if needed, and brings its schema up to
/// date.
pub(crate) fn open(path: &Path) -> Result<Connection, StoreError> {
    if let Some(folder) = path.parent() {
        std::fs::create_dir_all(folder)
            .map_err(|error| StoreError::Open(format!("{}: {error}", folder.display())))?;
    }
    let mut connection = Connection::open(path)?;
    connection.busy_timeout(Duration::from_secs(5))?;
    // A person may close the app as soon as it says "Saved on device", so a commit has to reach
    // the disk before it returns. In WAL mode, only FULL does that. On Apple's systems fsync()
    // isn't enough either, which is what fullfsync is for. It does nothing elsewhere.
    connection.pragma_update(None, "journal_mode", "WAL")?;
    connection.pragma_update(None, "synchronous", "FULL")?;
    connection.pragma_update(None, "fullfsync", true)?;
    migrate(&mut connection)?;
    Ok(connection)
}

fn migrate(connection: &mut Connection) -> Result<(), StoreError> {
    let transaction =
        connection.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
    let found: u32 = transaction.pragma_query_value(None, "user_version", |row| row.get(0))?;
    let supported = MIGRATIONS.len() as u32;
    // Nothing is left to do if it's up to date, and `None` if a newer app wrote it. Guessing at
    // what that means could lose what somebody entered.
    let Some(missing) = MIGRATIONS.get(found as usize..) else {
        return Err(StoreError::TooNew { found, supported });
    };
    for step in missing {
        transaction.execute_batch(step)?;
    }
    transaction.pragma_update(None, "user_version", supported)?;
    transaction.commit()?;
    Ok(())
}
