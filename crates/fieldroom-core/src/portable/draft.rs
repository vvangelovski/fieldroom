//! What a draft is, and how one is read from what the store has.

use alloc::{borrow::ToOwned, format, string::String};
use core::fmt;

use serde_json::Value;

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

impl Draft {
    /// The draft of a job from its stored row. Text that isn't JSON is an error and not an empty
    /// draft: a form that opens without its answers would replace them with the next key.
    pub(crate) fn from_stored(
        job_id: &str,
        answers: &str,
        version: i64,
    ) -> Result<Self, StoreError> {
        Ok(Self {
            job_id: job_id.to_owned(),
            answers: serde_json::from_str(answers).map_err(|error| {
                StoreError::Database(format!("the draft of {job_id} is damaged: {error}"))
            })?,
            version,
        })
    }
}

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

impl core::error::Error for StoreError {}

#[cfg(test)]
mod tests {
    use alloc::string::ToString;

    use serde_json::json;

    use super::*;

    fn read(answers: &str) -> Result<Value, StoreError> {
        Draft::from_stored("17", answers, 3).map(|draft| draft.answers)
    }

    #[test]
    fn a_stored_row_is_the_draft_that_was_saved() {
        let draft = Draft::from_stored("jobs/ä 17", r#"{"note":"Leak 🚰","done":false}"#, 3);
        assert_eq!(
            draft,
            Ok(Draft {
                job_id: "jobs/ä 17".to_owned(),
                answers: json!({"note": "Leak 🚰", "done": false}),
                version: 3,
            })
        );
    }

    #[test]
    fn what_was_written_is_read_again() {
        for answers in [
            json!(null),
            json!(""),
            json!({}),
            json!([1, "2", null, {"a": [true]}]),
            json!({"text": "quotes \" and \\ and \u{0} and\nlines"}),
            json!([i64::MIN, u64::MAX, 0.1, -0.0, 1e300]),
        ] {
            assert_eq!(read(&answers.to_string()), Ok(answers));
        }
    }

    #[test]
    fn a_damaged_row_is_an_error_that_names_the_job_and_never_an_empty_draft() {
        for damaged in [
            "",
            " ",
            "{",
            r#"{"note":"Leak"#,
            r#"{"note":"Leak"} x"#,
            "{'note': 1}",
            "NaN",
            "\u{0}",
        ] {
            let Err(StoreError::Database(reason)) = read(damaged) else {
                panic!("{damaged:?} was read as a draft");
            };
            assert!(
                reason.starts_with("the draft of 17 is damaged: "),
                "{reason}"
            );
        }
    }

    #[test]
    fn nesting_ends_where_it_would_exhaust_the_stack() {
        let nested = |depth| "[".repeat(depth) + &"]".repeat(depth);
        assert!(read(&nested(127)).is_ok());
        assert!(read(&nested(128)).is_err());
    }

    #[test]
    fn each_reason_reads_as_the_screens_show_it() {
        for (error, text) in [
            (
                StoreError::Open("/x: denied".to_owned()),
                "the store can't be opened: /x: denied",
            ),
            (
                StoreError::TooNew {
                    found: 9,
                    supported: 1,
                },
                "a newer app wrote this store (schema 9, this app knows 1)",
            ),
            (
                StoreError::Database("disk full".to_owned()),
                "the store failed: disk full",
            ),
            (StoreError::Closed, "the store is closed"),
        ] {
            assert_eq!(error.to_string(), text);
        }
    }
}
