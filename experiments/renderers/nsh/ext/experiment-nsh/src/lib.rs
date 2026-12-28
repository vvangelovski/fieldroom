//! What candidate A's screens import from `experiment-nsh`: forms and the offline commands.

use std::{
    collections::HashMap,
    path::PathBuf,
    sync::{Arc, LazyLock, Mutex, PoisonError},
};

use nsh_core::{JsonValue, prelude::*};
use renderer_experiment::{Definition, Experiment};

/// What the crate exports to TSX.
#[native_module("experiment-nsh")]
fn native(registry: &mut Registry) {
    registry.module::<Forms>();
    registry.module::<Commands>();
}

/// Where forms come from, and what the test server hears.
#[module]
pub struct Forms;

#[module]
impl Forms {
    /// The cached form of this version of the operation, or the current one.
    pub async fn cached(version: Option<u32>) -> Result<Option<Form>, String> {
        let form = work(move |app| app.forms.cached(version)).await?;
        Ok(form.map(Into::into))
    }

    /// Asks the server. The form is on the disk before this resolves.
    pub async fn refresh() -> Result<Form, String> {
        Ok(work(|app| app.forms.refresh()).await?.into())
    }

    /// Tells the test server something. Never what somebody typed.
    pub async fn report(name: String, data: JsonValue) -> Result<(), String> {
        work(move |app| app.forms.report(&name, data)).await
    }

    /// Which build this is, from the variable BUILD_ID when it was compiled.
    pub fn build_id() -> String {
        option_env!("BUILD_ID").unwrap_or("unnamed").to_owned()
    }
}

/// The offline command experiment, with one command for each job.
#[module]
pub struct Commands;

#[module]
impl Commands {
    /// Resolves with what's known about the command, once it's stored.
    pub async fn queue(job_id: String, answers: JsonValue) -> Result<String, String> {
        work(move |app| app.queue(&job_id, answers)).await
    }

    /// Sends what's queued. Resolves with what's known about the job's command afterwards.
    pub async fn send(job_id: String) -> Result<Option<String>, String> {
        work(move |app| app.send(&job_id)).await
    }

    /// What's known about the job's command.
    pub async fn outcome(job_id: String) -> Result<Option<String>, String> {
        work(move |app| app.outcome(&job_id)).await
    }
}

/// A form as the server describes it.
#[derive(Debug, Clone, PartialEq, JsObject)]
pub struct Form {
    /// Changes with everything a person could see.
    pub revision: String,
    /// Changes when the answers mean something else.
    pub operation_version: u32,
    /// The heading.
    pub title: String,
    /// The controls, in their order.
    pub fields: Vec<FormField>,
}

/// One control.
#[derive(Debug, Clone, PartialEq, JsObject)]
pub struct FormField {
    /// Names the answer.
    pub key: String,
    /// `choice`, `text`, or something that this app can't show.
    pub kind: String,
    /// What people read.
    pub label: String,
    /// Whether the form is incomplete without it.
    pub required: bool,
    /// What can be chosen.
    pub options: Vec<FormOption>,
    /// How many code points fit.
    pub max_length: Option<u32>,
}

/// One option of a choice.
#[derive(Debug, Clone, PartialEq, JsObject)]
pub struct FormOption {
    /// What's stored.
    pub value: String,
    /// What people read.
    pub label: String,
}

impl From<Definition> for Form {
    fn from(form: Definition) -> Self {
        let field = |field: renderer_experiment::Field| FormField {
            key: field.key,
            kind: field.kind,
            label: field.label,
            required: field.required,
            options: field
                .options
                .into_iter()
                .map(|one| FormOption {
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

/// Runs something that waits for the disk or the network away from the screen's thread.
async fn work<T: Send + 'static, E: ToString + Send + 'static>(
    job: impl FnOnce(&Experiment) -> Result<T, E> + Send + 'static,
) -> Result<T, String> {
    static APPS: LazyLock<Mutex<HashMap<PathBuf, Arc<Experiment>>>> = LazyLock::new(Mutex::default);
    let folder = nsh_core::data_dir().ok_or("this platform gives the app no place for data")?;
    blocking(move || {
        let app = APPS
            .lock()
            .unwrap_or_else(PoisonError::into_inner)
            .entry(folder.join("experiment"))
            .or_insert_with_key(|folder| Arc::new(Experiment::open(folder)))
            .clone();
        job(&app).map_err(|error| error.to_string())
    })
    .await
    .map_err(|_| "the app stopped before it was done")?
}
