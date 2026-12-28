//! What the TSX of an NSH app imports from `fieldroom-nsh`.
//!
//! It translates between NSH and `fieldroom-core`, and decides nothing itself. A screen gets no
//! SQL, no paths and no HTTP from here.

use std::{
    collections::HashMap,
    path::PathBuf,
    sync::{LazyLock, Mutex, PoisonError},
};

use fieldroom_core::{Draft, DraftStore, DraftUpdate};
use nsh_core::{JsonValue, element::Stop, prelude::*};
use tokio::sync::{mpsc, oneshot};

/// What the crate exports to TSX.
#[native_module("fieldroom-nsh")]
fn native(registry: &mut Registry) {
    registry.module::<Fieldroom>();
}

/// The device's side of Fieldroom. This is the API of milestone 0, and will change.
#[module]
pub struct Fieldroom;

#[module]
impl Fieldroom {
    /// Calls `listener` with the draft of a job now, and again each time one was saved. Returns a
    /// function that stops it. It also stops when the component that called this goes.
    pub fn observe_draft(
        job_id: String,
        #[args(update)] listener: Callback<DraftChange>,
        cx: CallCx<'_>,
    ) -> Result<Stop, String> {
        let (heard, mut updates) = mpsc::unbounded_channel();
        let observation = store()?.observe(job_id, move |update| {
            // An error means that the task below is gone, and the app with it.
            let _ = heard.send(update);
        });
        cx.start(async move {
            // Ends once the store let go of the observer, which holds the other end.
            while let Some(update) = updates.recv().await {
                listener.post(update.into());
            }
        });
        Ok(Stop::new(move || drop(observation)))
    }

    /// Saves the draft of a job. Resolves once it's on the disk, so only then say that it's
    /// saved. Saves are stored in the order of the calls.
    pub async fn save_draft(job_id: String, answers: JsonValue) -> Result<JobDraft, String> {
        let (done, saved) = oneshot::channel();
        store()?.save(job_id, answers, move |result| {
            // An error means that the app went meanwhile.
            let _ = done.send(result);
        });
        match saved.await {
            Ok(Ok(draft)) => Ok(draft.into()),
            Ok(Err(error)) => Err(error.to_string()),
            Err(_) => Err("the store stopped before it answered".to_owned()),
        }
    }

    /// What shows whether screens leave anything behind, and whether this is a new process.
    pub fn diagnostics() -> Result<Diagnostics, String> {
        Ok(Diagnostics {
            observers: u32::try_from(store()?.observer_count()).unwrap_or(u32::MAX),
            process_id: std::process::id(),
        })
    }
}

/// The answers somebody is still editing.
#[derive(Debug, Clone, PartialEq, JsObject)]
pub struct JobDraft {
    /// The job's opaque id.
    pub job_id: String,
    /// The answers, as they were given to `saveDraft`.
    pub answers: JsonValue,
    /// How many times it was saved on this device.
    pub version: f64,
}

impl From<Draft> for JobDraft {
    fn from(draft: Draft) -> Self {
        Self {
            job_id: draft.job_id,
            answers: draft.answers,
            // Exact up to 2^53 saves.
            version: draft.version as f64,
        }
    }
}

/// What a listener of `observeDraft` gets.
#[derive(Debug, Clone, PartialEq, JsObject)]
pub struct DraftChange {
    /// The draft as it's stored, if there is one.
    pub draft: Option<JobDraft>,
    /// Why the draft can't be read. Then `draft` says nothing about what's stored.
    pub error: Option<String>,
}

impl From<DraftUpdate> for DraftChange {
    fn from(update: DraftUpdate) -> Self {
        match update {
            Ok(draft) => Self {
                draft: draft.map(Into::into),
                error: None,
            },
            Err(error) => Self {
                draft: None,
                error: Some(error.to_string()),
            },
        }
    }
}

/// What `diagnostics` returns.
#[derive(Debug, Clone, PartialEq, JsObject)]
pub struct Diagnostics {
    /// How many observers the store holds.
    pub observers: u32,
    /// The system's number for this process.
    pub process_id: u32,
}

/// The app's store, opened when it's first needed. NSH can run several apps and windows in one
/// process, so there's one for each data directory.
fn store() -> Result<DraftStore, String> {
    static STORES: LazyLock<Mutex<HashMap<PathBuf, DraftStore>>> = LazyLock::new(Mutex::default);
    let folder = nsh_core::data_dir().ok_or("this platform gives the app no place for data")?;
    let mut stores = STORES.lock().unwrap_or_else(PoisonError::into_inner);
    Ok(stores
        .entry(folder.join("fieldroom").join("drafts.sqlite3"))
        .or_insert_with_key(|path| DraftStore::open(path))
        .clone())
}
