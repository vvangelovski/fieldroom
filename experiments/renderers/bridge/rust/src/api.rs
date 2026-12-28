//! What Dart can call. It translates between Dart and the two crates below, and decides nothing.
//!
//! `#[frb(sync)]` runs a function on Dart's own thread, at the moment of the call. Without it the
//! generated code hands each call to a pool of threads, where two saves can overtake each other
//! before the store's one thread ever sees them. None of the functions marked like that waits.

use std::path::Path;

use fieldroom_core::{Draft, DraftStore, DraftUpdate, Observation, StoreError};
use flutter_rust_bridge::frb;
use futures_channel::oneshot;
use renderer_experiment::{Definition, Experiment};

use crate::frb_generated::StreamSink;

/// Why something didn't work: `open`, `too_new`, `database` or `closed`, and words for a person.
pub struct BridgeError {
    pub kind: String,
    pub message: String,
}

impl From<StoreError> for BridgeError {
    fn from(error: StoreError) -> Self {
        let kind = match error {
            StoreError::Open(_) => "open",
            StoreError::TooNew { .. } => "too_new",
            StoreError::Database(_) => "database",
            StoreError::Closed => "closed",
        };
        Self {
            kind: kind.into(),
            message: error.to_string(),
        }
    }
}

fn failed(reason: impl ToString) -> BridgeError {
    BridgeError {
        kind: "database".into(),
        message: reason.to_string(),
    }
}

/// A stored draft. The answers are JSON text, which Dart's own reader takes apart.
pub struct BridgeDraft {
    pub job_id: String,
    pub answers: String,
    pub version: i64,
}

impl From<Draft> for BridgeDraft {
    fn from(draft: Draft) -> Self {
        Self {
            job_id: draft.job_id,
            answers: draft.answers.to_string(),
            version: draft.version,
        }
    }
}

/// What an observer hears: the draft if there is one, or why it can't be read.
pub struct BridgeChange {
    pub draft: Option<BridgeDraft>,
    pub error: Option<BridgeError>,
}

impl From<DraftUpdate> for BridgeChange {
    fn from(update: DraftUpdate) -> Self {
        match update {
            Ok(draft) => Self {
                draft: draft.map(Into::into),
                error: None,
            },
            Err(error) => Self {
                draft: None,
                error: Some(error.into()),
            },
        }
    }
}

/// The app's one store.
#[frb(opaque)]
pub struct BridgeStore {
    store: DraftStore,
}

impl BridgeStore {
    #[frb(sync)]
    pub fn open(path: String) -> Self {
        Self {
            store: DraftStore::open(path),
        }
    }

    /// Puts the save in the store's queue before it returns, so saves keep the order of the calls.
    #[frb(sync)]
    pub fn save(&self, job_id: String, answers: String) -> Result<PendingSave, BridgeError> {
        let answers = serde_json::from_str(&answers).map_err(failed)?;
        let (done, saved) = oneshot::channel();
        self.store.save(job_id, answers, move |result| {
            // An error means that nobody waits for it any more.
            let _ = done.send(result);
        });
        Ok(PendingSave { saved })
    }

    /// An observer of a job's draft, which hears nothing before `listen`.
    #[frb(sync)]
    pub fn observe(&self, job_id: String) -> BridgeObservation {
        BridgeObservation {
            store: self.store.clone(),
            job_id,
            observation: None,
        }
    }

    #[frb(sync)]
    pub fn observer_count(&self) -> u32 {
        u32::try_from(self.store.observer_count()).unwrap_or(u32::MAX)
    }

    /// Finishes what was asked before, then closes the database. On a thread of the pool, because
    /// it waits.
    pub fn close(&self) {
        self.store.close();
    }
}

/// A save on its way to the disk.
#[frb(opaque)]
pub struct PendingSave {
    saved: oneshot::Receiver<Result<Draft, StoreError>>,
}

impl PendingSave {
    /// The draft, once it's on the disk.
    pub async fn finished(self) -> Result<BridgeDraft, BridgeError> {
        match self.saved.await {
            Ok(result) => result.map(Into::into).map_err(Into::into),
            Err(_) => Err(StoreError::Closed.into()),
        }
    }
}

/// An observer.
///
/// Listening is a call of its own, because a function with a `StreamSink` returns the stream in
/// Dart, and what it returns in Rust is dropped without a warning. An `Observation` returned from
/// there stopped the observer before it heard anything.
#[frb(opaque)]
pub struct BridgeObservation {
    store: DraftStore,
    job_id: String,
    observation: Option<Observation>,
}

impl BridgeObservation {
    /// Tells `sink` the draft now and after each change, until this is cancelled.
    #[frb(sync)]
    pub fn listen(&mut self, sink: StreamSink<BridgeChange>) {
        let observation = self.store.observe(self.job_id.clone(), move |update| {
            // An error means that Dart closed its end.
            let _ = sink.add(update.into());
        });
        self.observation = Some(observation);
    }

    /// Lets the observer go now. Dart's garbage collector would do it at some time, or never.
    #[frb(sync)]
    pub fn cancel(&mut self) {
        self.observation = None;
    }
}

/// A form as the server describes it.
pub struct BridgeForm {
    pub revision: String,
    pub operation_version: u32,
    pub title: String,
    pub fields: Vec<BridgeField>,
}

/// One control.
pub struct BridgeField {
    pub key: String,
    pub kind: String,
    pub label: String,
    pub required: bool,
    pub options: Vec<BridgeOption>,
    pub max_length: Option<u32>,
}

/// One option of a choice.
pub struct BridgeOption {
    pub value: String,
    pub label: String,
}

impl From<Definition> for BridgeForm {
    fn from(form: Definition) -> Self {
        let field = |field: renderer_experiment::Field| BridgeField {
            key: field.key,
            kind: field.kind,
            label: field.label,
            required: field.required,
            options: field
                .options
                .into_iter()
                .map(|one| BridgeOption {
                    value: one.value,
                    label: one.label,
                })
                .collect(),
            max_length: field.max_length,
        };
        Self {
            revision: form.revision,
            operation_version: form.operation_version,
            title: form.title,
            fields: form.fields.into_iter().map(field).collect(),
        }
    }
}

/// The forms and the offline commands. Its functions wait for the disk or the network, so they
/// run on the pool.
#[frb(opaque)]
pub struct BridgeExperiment {
    experiment: Experiment,
}

impl BridgeExperiment {
    pub fn open(folder: String) -> Self {
        Self {
            experiment: Experiment::open(Path::new(&folder)),
        }
    }

    pub fn cached_form(&self, version: Option<u32>) -> Result<Option<BridgeForm>, BridgeError> {
        let form = self.experiment.forms.cached(version).map_err(failed)?;
        Ok(form.map(Into::into))
    }

    pub fn refresh_form(&self) -> Result<BridgeForm, BridgeError> {
        let form = self.experiment.forms.refresh().map_err(failed)?;
        Ok(form.into())
    }

    /// `data` is a JSON object.
    pub fn report(&self, name: String, data: String) -> Result<(), BridgeError> {
        let data = serde_json::from_str(&data).map_err(failed)?;
        self.experiment.forms.report(&name, data).map_err(failed)
    }

    pub fn queue(&self, job_id: String, answers: String) -> Result<String, BridgeError> {
        let answers = serde_json::from_str(&answers).map_err(failed)?;
        self.experiment.queue(&job_id, answers).map_err(failed)
    }

    pub fn send(&self, job_id: String) -> Result<Option<String>, BridgeError> {
        self.experiment.send(&job_id).map_err(failed)
    }

    pub fn outcome(&self, job_id: String) -> Result<Option<String>, BridgeError> {
        self.experiment.outcome(&job_id).map_err(failed)
    }
}
