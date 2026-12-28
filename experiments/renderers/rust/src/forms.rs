//! Where the screens get their forms: from the server, or from the last ones it gave.

use std::{
    collections::BTreeMap,
    fmt,
    fs::File,
    io::Write,
    net::SocketAddr,
    path::PathBuf,
    sync::{Mutex, PoisonError},
    time::Duration,
};

use serde::{Deserialize, Serialize};
use serde_json::Value;

use crate::{Definition, DefinitionError, MAX_BYTES, http};

const TIMEOUT: Duration = Duration::from_secs(5);

/// Why there's no new form. The cached ones stay as they were.
#[derive(Debug)]
pub enum FormsError {
    /// The server can't be reached, or answered with something else.
    Unreachable(String),
    /// The server's answer can't be used.
    Refused(DefinitionError),
    /// The device can't keep it.
    Cache(String),
}

impl fmt::Display for FormsError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Unreachable(reason) => write!(f, "the server can't be reached: {reason}"),
            Self::Refused(reason) => write!(f, "the new form can't be used: {reason}"),
            Self::Cache(reason) => write!(f, "the form can't be kept: {reason}"),
        }
    }
}

impl std::error::Error for FormsError {}

/// What's in the cache's file: the last usable definition for each version of the operation. A
/// draft of an older version can then still be shown with the form it was written in.
#[derive(Default, Serialize, Deserialize)]
struct Cache {
    current: u32,
    definitions: BTreeMap<u32, Definition>,
}

/// The one form of the experiment, for the resource `jobs` and the operation `inspect`.
pub struct Forms {
    folder: PathBuf,
    server: SocketAddr,
    /// One refresh at a time, so an older answer can't replace a newer one.
    refreshing: Mutex<()>,
}

impl Forms {
    /// Keeps the forms in `folder`, which is made if needed.
    pub fn new(folder: impl Into<PathBuf>, server: SocketAddr) -> Self {
        Self {
            folder: folder.into(),
            server,
            refreshing: Mutex::new(()),
        }
    }

    /// The cached form of this version of the operation, or the current one. Reads a file.
    pub fn cached(&self, operation_version: Option<u32>) -> Result<Option<Definition>, FormsError> {
        let mut cache = self.read()?;
        Ok(cache
            .definitions
            .remove(&operation_version.unwrap_or(cache.current)))
    }

    /// Asks the server for the form. It's on the disk before this returns it.
    pub fn refresh(&self) -> Result<Definition, FormsError> {
        let _alone = self
            .refreshing
            .lock()
            .unwrap_or_else(PoisonError::into_inner);
        let answer = http::request(self.server, "GET", "/definition", b"", MAX_BYTES, TIMEOUT)
            .map_err(|error| FormsError::Unreachable(error.to_string()))?;
        if answer.status != 200 {
            return Err(FormsError::Unreachable(format!("status {}", answer.status)));
        }
        let definition = Definition::parse(&answer.body).map_err(FormsError::Refused)?;
        let mut cache = self.read()?;
        cache.current = definition.operation_version;
        cache
            .definitions
            .insert(definition.operation_version, definition.clone());
        self.write(&cache)?;
        Ok(definition)
    }

    /// Tells the test server something about this app. Never what somebody typed.
    pub fn report(&self, name: &str, mut data: Value) -> Result<(), FormsError> {
        data["name"] = name.into();
        http::request(
            self.server,
            "POST",
            "/event",
            data.to_string().as_bytes(),
            1024,
            TIMEOUT,
        )
        .map(drop)
        .map_err(|error| FormsError::Unreachable(error.to_string()))
    }

    fn read(&self) -> Result<Cache, FormsError> {
        match std::fs::read(self.folder.join("forms.json")) {
            Ok(bytes) => serde_json::from_slice(&bytes)
                .map_err(|error| FormsError::Cache(format!("the cache is damaged: {error}"))),
            Err(error) if error.kind() == std::io::ErrorKind::NotFound => Ok(Cache::default()),
            Err(error) => Err(FormsError::Cache(error.to_string())),
        }
    }

    /// Replaces the file as a whole, so a crash leaves the one before.
    fn write(&self, cache: &Cache) -> Result<(), FormsError> {
        let write = || {
            std::fs::create_dir_all(&self.folder)?;
            let new = self.folder.join("forms.json.new");
            let mut file = File::create(&new)?;
            file.write_all(&serde_json::to_vec(cache)?)?;
            file.sync_all()?;
            std::fs::rename(&new, self.folder.join("forms.json"))
        };
        write().map_err(|error: std::io::Error| FormsError::Cache(error.to_string()))
    }
}
