//! A form as the server describes it, and what makes a description unusable.

use std::{collections::HashSet, fmt};

use serde::{Deserialize, Serialize};
use serde_json::Value;

/// The largest definition that's read, in bytes.
pub const MAX_BYTES: usize = 64 * 1024;
const MAX_FIELDS: usize = 50;
const MAX_OPTIONS: usize = 50;

/// One form.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Definition {
    /// How the definition is written. This app reads 1.
    pub format: u32,
    /// Changes with everything a person could see.
    pub revision: String,
    /// What the form is about.
    pub resource: String,
    /// What it does.
    pub operation: String,
    /// Changes when the answers mean something else.
    pub operation_version: u32,
    /// The form's heading.
    pub title: String,
    /// The controls, in their order on the screen.
    pub fields: Vec<Field>,
}

/// One control.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Field {
    /// Names the answer. It stays when the label changes.
    pub key: String,
    /// `choice` and `text` can be drawn. Any other is kept, so the screen can say what's missing.
    pub kind: String,
    /// What people read.
    pub label: String,
    /// Whether the form is incomplete without it.
    pub required: bool,
    /// What can be chosen, for a `choice`.
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub options: Vec<Choice>,
    /// How many code points fit, as Django counts them, for a `text`.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub max_length: Option<u32>,
}

/// One option of a `choice`.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Choice {
    /// What's stored.
    pub value: String,
    /// What people read.
    pub label: String,
}

/// Why a definition was refused. The one before it stays in use.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum DefinitionError {
    /// More than [`MAX_BYTES`].
    TooLarge,
    /// It isn't JSON, or was cut off.
    NotJson,
    /// It's written for a newer app.
    UnknownFormat,
    /// Two fields have this key.
    DuplicateKey(String),
    /// Something is missing or of the wrong type.
    Invalid(String),
}

impl DefinitionError {
    /// The name that the shared fixtures use.
    pub fn code(&self) -> &'static str {
        match self {
            Self::TooLarge => "too_large",
            Self::NotJson => "not_json",
            Self::UnknownFormat => "unknown_format",
            Self::DuplicateKey(_) => "duplicate_key",
            Self::Invalid(_) => "invalid",
        }
    }
}

impl fmt::Display for DefinitionError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::TooLarge => write!(f, "it's larger than {MAX_BYTES} bytes"),
            Self::NotJson => f.write_str("it isn't complete JSON"),
            Self::UnknownFormat => f.write_str("it's written for a newer app"),
            Self::DuplicateKey(key) => write!(f, "two fields are called {key}"),
            Self::Invalid(reason) => f.write_str(reason),
        }
    }
}

impl Definition {
    /// Reads and checks a definition. Either all of it can be used, or none.
    pub fn parse(bytes: &[u8]) -> Result<Self, DefinitionError> {
        if bytes.len() > MAX_BYTES {
            return Err(DefinitionError::TooLarge);
        }
        let value: Value = serde_json::from_slice(bytes).map_err(|_| DefinitionError::NotJson)?;
        if value.get("format").and_then(Value::as_u64) != Some(1) {
            return Err(DefinitionError::UnknownFormat);
        }
        let definition: Self = serde_json::from_value(value)
            .map_err(|error| DefinitionError::Invalid(error.to_string()))?;
        definition.check()?;
        Ok(definition)
    }

    fn check(&self) -> Result<(), DefinitionError> {
        let invalid = |reason: String| Err(DefinitionError::Invalid(reason));
        if self.fields.is_empty() || self.fields.len() > MAX_FIELDS {
            return invalid(format!("a form has 1 to {MAX_FIELDS} fields"));
        }
        let mut keys = HashSet::new();
        for field in &self.fields {
            if !keys.insert(&field.key) {
                return Err(DefinitionError::DuplicateKey(field.key.clone()));
            }
            if field.kind == "text" && field.max_length.is_none() {
                return invalid(format!("{} has no max_length", field.key));
            }
            if field.kind == "choice" {
                let values: HashSet<_> = field.options.iter().map(|one| &one.value).collect();
                if field.options.is_empty() || field.options.len() > MAX_OPTIONS {
                    return invalid(format!("{} needs 1 to {MAX_OPTIONS} options", field.key));
                }
                if values.len() != field.options.len() {
                    return invalid(format!("{} has an option twice", field.key));
                }
            }
        }
        Ok(())
    }
}
